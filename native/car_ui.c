// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Wayne Nilsen

// Touch-friendly Wayland car shell. No on-screen keyboard.
// Fullscreen surface with a large Apps control that toggles a menu.
#define _GNU_SOURCE
#include "protocols/xdg-shell-client-protocol.h"

#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
#include <wayland-client.h>

#define BAR_H 56
#define BTN_X 16
#define BTN_Y 8
#define BTN_W 148
#define BTN_H 40
#define MENU_W 320
#define MENU_H 280

typedef struct {
    struct wl_display *dpy;
    struct wl_registry *reg;
    struct wl_compositor *comp;
    struct wl_shm *shm;
    struct xdg_wm_base *wm;
    struct wl_seat *seat;
    struct wl_pointer *pointer;
    struct wl_touch *touch;
    struct wl_surface *surface;
    struct xdg_surface *xdg_surf;
    struct xdg_toplevel *toplevel;
    struct wl_buffer *buffer;
    uint32_t *pixels;
    size_t buf_size;
    int fd;
    int width;
    int height;
    int want_w;
    int want_h;
    int configured;
    int running;
    int dirty;
    int menu_open;
    int selected;
    int ptr_x;
    int ptr_y;
    int ptr_down;
} Car;

static Car car;

static const uint32_t COL_BG = 0xFF15202B;
static const uint32_t COL_BAR = 0xFF1F3347;
static const uint32_t COL_BTN = 0xFF2F6FED;
static const uint32_t COL_BTN_ON = 0xFFFF8A3D;
static const uint32_t COL_TEXT = 0xFFF4F7FB;
static const uint32_t COL_MUTED = 0xFF9BB0C5;
static const uint32_t COL_CARD = 0xFF1C2C3C;
static const uint32_t COL_MENU = 0xFF0E1822;
static const uint32_t COL_ITEM = 0xFF243546;
static const uint32_t COL_ITEM_ON = 0xFF3D8BFD;
static const uint32_t COL_OK = 0xFF34D399;
static const uint32_t COL_WAIT = 0xFF64748B;

// 8x8 bitmap font for 32..90 (space through Z). Bit 0 is the leftmost pixel.
static const uint8_t FONT8[][8] = {
    {0,0,0,0,0,0,0,0}, // space
    {0x10,0x10,0x10,0x10,0x10,0,0x10,0},
    {0x24,0x24,0,0,0,0,0,0},
    {0x24,0x7E,0x24,0x24,0x7E,0x24,0,0},
    {0x08,0x3E,0x28,0x3E,0x0A,0x3E,0x08,0},
    {0x62,0x64,0x08,0x10,0x26,0x46,0,0},
    {0x18,0x24,0x18,0x3A,0x44,0x3A,0,0},
    {0x10,0x10,0,0,0,0,0,0},
    {0x08,0x10,0x10,0x10,0x10,0x10,0x08,0},
    {0x10,0x08,0x08,0x08,0x08,0x08,0x10,0},
    {0x00,0x24,0x18,0x7E,0x18,0x24,0,0},
    {0x00,0x10,0x10,0x7C,0x10,0x10,0,0},
    {0,0,0,0,0,0x10,0x10,0x20},
    {0,0,0,0x7C,0,0,0,0},
    {0,0,0,0,0,0,0x10,0},
    {0x04,0x08,0x08,0x10,0x20,0x20,0,0},
    {0x3C,0x46,0x4A,0x52,0x62,0x3C,0,0}, // 0
    {0x10,0x30,0x10,0x10,0x10,0x38,0,0},
    {0x3C,0x42,0x04,0x18,0x20,0x7E,0,0},
    {0x3C,0x42,0x0C,0x02,0x42,0x3C,0,0},
    {0x08,0x18,0x28,0x48,0x7E,0x08,0,0},
    {0x7E,0x40,0x7C,0x02,0x42,0x3C,0,0},
    {0x1C,0x20,0x7C,0x42,0x42,0x3C,0,0},
    {0x7E,0x02,0x04,0x08,0x10,0x10,0,0},
    {0x3C,0x42,0x3C,0x42,0x42,0x3C,0,0},
    {0x3C,0x42,0x42,0x3E,0x02,0x3C,0,0},
    {0,0x10,0,0,0x10,0,0,0},
    {0,0x10,0,0,0x10,0x10,0x20,0},
    {0x08,0x10,0x20,0x10,0x08,0,0,0},
    {0,0,0x7C,0,0x7C,0,0,0},
    {0x20,0x10,0x08,0x10,0x20,0,0,0},
    {0x3C,0x42,0x04,0x08,0,0x08,0,0},
    {0x3C,0x4A,0x56,0x5E,0x40,0x3C,0,0},
    {0x18,0x24,0x42,0x7E,0x42,0x42,0,0}, // A
    {0x7C,0x42,0x7C,0x42,0x42,0x7C,0,0},
    {0x3C,0x42,0x40,0x40,0x42,0x3C,0,0},
    {0x78,0x44,0x42,0x42,0x44,0x78,0,0},
    {0x7E,0x40,0x7C,0x40,0x40,0x7E,0,0},
    {0x7E,0x40,0x7C,0x40,0x40,0x40,0,0},
    {0x3C,0x42,0x40,0x4E,0x42,0x3C,0,0},
    {0x42,0x42,0x7E,0x42,0x42,0x42,0,0},
    {0x38,0x10,0x10,0x10,0x10,0x38,0,0},
    {0x1E,0x04,0x04,0x04,0x44,0x38,0,0},
    {0x44,0x48,0x70,0x48,0x44,0x42,0,0},
    {0x40,0x40,0x40,0x40,0x40,0x7E,0,0},
    {0x42,0x66,0x5A,0x42,0x42,0x42,0,0},
    {0x42,0x62,0x52,0x4A,0x46,0x42,0,0},
    {0x3C,0x42,0x42,0x42,0x42,0x3C,0,0},
    {0x7C,0x42,0x42,0x7C,0x40,0x40,0,0},
    {0x3C,0x42,0x42,0x52,0x4A,0x3C,0,0},
    {0x7C,0x42,0x42,0x7C,0x44,0x42,0,0},
    {0x3C,0x40,0x3C,0x02,0x42,0x3C,0,0},
    {0x7C,0x10,0x10,0x10,0x10,0x10,0,0},
    {0x42,0x42,0x42,0x42,0x42,0x3C,0,0},
    {0x42,0x42,0x42,0x24,0x24,0x18,0,0},
    {0x42,0x42,0x42,0x5A,0x66,0x42,0,0},
    {0x42,0x24,0x18,0x18,0x24,0x42,0,0},
    {0x44,0x28,0x10,0x10,0x10,0x10,0,0},
    {0x7E,0x04,0x08,0x10,0x20,0x7E,0,0},
};

static uint32_t *px_at(int x, int y) {
    if (x < 0 || y < 0 || x >= car.width || y >= car.height || !car.pixels) return NULL;
    return car.pixels + y * car.width + x;
}

static void fill_rect(int x, int y, int w, int h, uint32_t c) {
    int yy, xx;
    if (w <= 0 || h <= 0) return;
    for (yy = y; yy < y + h; yy++) {
        for (xx = x; xx < x + w; xx++) {
            uint32_t *p = px_at(xx, yy);
            if (p) *p = c;
        }
    }
}

static void fill_round(int x, int y, int w, int h, uint32_t c) {
    fill_rect(x + 2, y, w - 4, h, c);
    fill_rect(x, y + 2, w, h - 4, c);
    fill_rect(x + 1, y + 1, w - 2, h - 2, c);
}

static int glyph_index(char ch) {
    if (ch >= 'a' && ch <= 'z') ch = (char)(ch - 32);
    if (ch < 32 || ch > 90) return 0;
    return ch - 32;
}

static void draw_char(int x, int y, char ch, uint32_t c, int scale) {
    const uint8_t *g = FONT8[glyph_index(ch)];
    int row, col, sy, sx;
    for (row = 0; row < 8; row++) {
        for (col = 0; col < 8; col++) {
            if (g[row] & (1u << (7 - col))) {
                for (sy = 0; sy < scale; sy++) {
                    for (sx = 0; sx < scale; sx++) {
                        uint32_t *p = px_at(x + col * scale + sx, y + row * scale + sy);
                        if (p) *p = c;
                    }
                }
            }
        }
    }
}

static void draw_text(int x, int y, const char *s, uint32_t c, int scale) {
    int i;
    for (i = 0; s[i]; i++) {
        draw_char(x + i * 8 * scale, y, s[i], c, scale);
    }
}

static int in_apps(int x, int y) {
    return x >= BTN_X && x < BTN_X + BTN_W && y >= BTN_Y && y < BTN_Y + BTN_H;
}

static int menu_item_at(int x, int y) {
    if (!car.menu_open) return -1;
    if (x < 16 || x > 16 + MENU_W - 32) return -1;
    int top = BAR_H + 24;
    int i;
    for (i = 0; i < 4; i++) {
        int iy = top + i * 56;
        if (y >= iy && y < iy + 48) return i;
    }
    return -1;
}

static void draw_ui(void) {
    char line[64];
    if (!car.pixels || car.width <= 0 || car.height <= 0) return;
    fill_rect(0, 0, car.width, car.height, COL_BG);
    fill_rect(0, 0, car.width, BAR_H, COL_BAR);
    fill_round(BTN_X, BTN_Y, BTN_W, BTN_H, car.menu_open ? COL_BTN_ON : COL_BTN);
    draw_text(BTN_X + 28, BTN_Y + 10, "APPS", COL_TEXT, 2);
    draw_text(BTN_X + BTN_W + 24, 18, "LINUX-AUTO", COL_TEXT, 2);
    snprintf(line, sizeof(line), "%dx%d", car.want_w, car.want_h);
    draw_text(car.width - 8 * 2 * (int)strlen(line) - 24, 18, line, COL_MUTED, 2);

    int cx = car.width / 2;
    int cy = (car.height + BAR_H) / 2;
    fill_round(cx - 260, cy - 90, 520, 180, COL_CARD);
    if (car.menu_open) {
        draw_text(cx - 200, cy - 40, "APPLICATIONS OPEN", COL_BTN_ON, 2);
        draw_text(cx - 160, cy + 8, "TOUCH TARGET HIT", COL_OK, 2);
        fill_round(cx + 180, 12, 28, 28, COL_OK);
    } else {
        draw_text(cx - 188, cy - 40, "CAR DISPLAY READY", COL_TEXT, 2);
        draw_text(cx - 200, cy + 8, "TAP APPS TO OPEN", COL_MUTED, 2);
        fill_round(cx + 180, 12, 28, 28, COL_WAIT);
    }

    if (car.menu_open) {
        static const char *items[] = {"FILES", "TERMINAL", "SETTINGS", "ABOUT"};
        fill_rect(0, BAR_H, MENU_W, MENU_H, COL_MENU);
        int i;
        for (i = 0; i < 4; i++) {
            uint32_t bg = (i == car.selected) ? COL_ITEM_ON : COL_ITEM;
            fill_round(16, BAR_H + 24 + i * 56, MENU_W - 32, 48, bg);
            draw_text(36, BAR_H + 36 + i * 56, items[i], COL_TEXT, 2);
        }
    }
}

static int make_buffer(int w, int h) {
    size_t size = (size_t)w * (size_t)h * 4;
    if (car.buffer) {
        wl_buffer_destroy(car.buffer);
        car.buffer = NULL;
    }
    if (car.pixels) {
        munmap(car.pixels, car.buf_size);
        car.pixels = NULL;
    }
    if (car.fd >= 0) {
        close(car.fd);
        car.fd = -1;
    }
    car.fd = memfd_create("linux-auto-car", 0);
    if (car.fd < 0) return -1;
    if (ftruncate(car.fd, (off_t)size) != 0) return -1;
    car.pixels = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED, car.fd, 0);
    if (car.pixels == MAP_FAILED) {
        car.pixels = NULL;
        return -1;
    }
    car.buf_size = size;
    car.width = w;
    car.height = h;
    struct wl_shm_pool *pool = wl_shm_create_pool(car.shm, car.fd, (int32_t)size);
    car.buffer = wl_shm_pool_create_buffer(pool, 0, w, h, w * 4, WL_SHM_FORMAT_XRGB8888);
    wl_shm_pool_destroy(pool);
    return car.buffer ? 0 : -1;
}

static void attach_draw(void) {
    if (!car.buffer) return;
    draw_ui();
    wl_surface_attach(car.surface, car.buffer, 0, 0);
    wl_surface_damage_buffer(car.surface, 0, 0, car.width, car.height);
    wl_surface_commit(car.surface);
    car.dirty = 0;
}

static void handle_click(int x, int y) {
    if (in_apps(x, y)) {
        car.menu_open = !car.menu_open;
        car.dirty = 1;
        return;
    }
    int item = menu_item_at(x, y);
    if (item >= 0) {
        car.selected = item;
        car.dirty = 1;
    }
}

static void xdg_ping(void *data, struct xdg_wm_base *wm, uint32_t serial) {
    (void)data;
    xdg_wm_base_pong(wm, serial);
}

static const struct xdg_wm_base_listener wm_listener = {
    .ping = xdg_ping,
};

static void xdg_surf_configure(void *data, struct xdg_surface *surf, uint32_t serial) {
    (void)data;
    xdg_surface_ack_configure(surf, serial);
    int w = car.want_w;
    int h = car.want_h;
    if (w < 640) w = 640;
    if (h < 360) h = 360;
    if (make_buffer(w, h) == 0) {
        car.configured = 1;
        attach_draw();
    }
}

static const struct xdg_surface_listener xdg_surf_listener = {
    .configure = xdg_surf_configure,
};

static void toplevel_configure(void *data, struct xdg_toplevel *top,
                               int32_t w, int32_t h, struct wl_array *states) {
    (void)data;
    (void)top;
    (void)states;
    if (w > 0) car.want_w = w;
    if (h > 0) car.want_h = h;
}

static void toplevel_close(void *data, struct xdg_toplevel *top) {
    (void)data;
    (void)top;
    car.running = 0;
}

static void toplevel_bounds(void *data, struct xdg_toplevel *top, int32_t w, int32_t h) {
    (void)data;
    (void)top;
    (void)w;
    (void)h;
}

static void toplevel_wm_caps(void *data, struct xdg_toplevel *top, struct wl_array *caps) {
    (void)data;
    (void)top;
    (void)caps;
}

static const struct xdg_toplevel_listener toplevel_listener = {
    .configure = toplevel_configure,
    .close = toplevel_close,
    .configure_bounds = toplevel_bounds,
    .wm_capabilities = toplevel_wm_caps,
};

static void ptr_enter(void *data, struct wl_pointer *p, uint32_t serial,
                      struct wl_surface *s, wl_fixed_t x, wl_fixed_t y) {
    (void)data;
    (void)p;
    (void)serial;
    (void)s;
    car.ptr_x = wl_fixed_to_int(x);
    car.ptr_y = wl_fixed_to_int(y);
}

static void ptr_leave(void *data, struct wl_pointer *p, uint32_t serial, struct wl_surface *s) {
    (void)data;
    (void)p;
    (void)serial;
    (void)s;
}

static void ptr_motion(void *data, struct wl_pointer *p, uint32_t time, wl_fixed_t x, wl_fixed_t y) {
    (void)data;
    (void)p;
    (void)time;
    car.ptr_x = wl_fixed_to_int(x);
    car.ptr_y = wl_fixed_to_int(y);
}

static void ptr_button(void *data, struct wl_pointer *p, uint32_t serial, uint32_t time,
                       uint32_t button, uint32_t state) {
    (void)data;
    (void)p;
    (void)serial;
    (void)time;
    (void)button;
    if (state == WL_POINTER_BUTTON_STATE_PRESSED) {
        car.ptr_down = 1;
        handle_click(car.ptr_x, car.ptr_y);
    } else {
        car.ptr_down = 0;
    }
}

static void ptr_axis(void *data, struct wl_pointer *p, uint32_t time, uint32_t axis, wl_fixed_t value) {
    (void)data;
    (void)p;
    (void)time;
    (void)axis;
    (void)value;
}

static void ptr_frame(void *data, struct wl_pointer *p) {
    (void)data;
    (void)p;
    if (car.dirty) attach_draw();
}

static void ptr_axis_source(void *data, struct wl_pointer *p, uint32_t source) {
    (void)data;
    (void)p;
    (void)source;
}

static void ptr_axis_stop(void *data, struct wl_pointer *p, uint32_t time, uint32_t axis) {
    (void)data;
    (void)p;
    (void)time;
    (void)axis;
}

static void ptr_axis_discrete(void *data, struct wl_pointer *p, uint32_t axis, int32_t discrete) {
    (void)data;
    (void)p;
    (void)axis;
    (void)discrete;
}

static const struct wl_pointer_listener pointer_listener = {
    .enter = ptr_enter,
    .leave = ptr_leave,
    .motion = ptr_motion,
    .button = ptr_button,
    .axis = ptr_axis,
    .frame = ptr_frame,
    .axis_source = ptr_axis_source,
    .axis_stop = ptr_axis_stop,
    .axis_discrete = ptr_axis_discrete,
};

static void touch_down(void *data, struct wl_touch *t, uint32_t serial, uint32_t time,
                       struct wl_surface *s, int32_t id, wl_fixed_t x, wl_fixed_t y) {
    (void)data;
    (void)t;
    (void)serial;
    (void)time;
    (void)s;
    (void)id;
    handle_click(wl_fixed_to_int(x), wl_fixed_to_int(y));
}

static void touch_up(void *data, struct wl_touch *t, uint32_t serial, uint32_t time, int32_t id) {
    (void)data;
    (void)t;
    (void)serial;
    (void)time;
    (void)id;
    if (car.dirty) attach_draw();
}

static void touch_motion(void *data, struct wl_touch *t, uint32_t time, int32_t id,
                         wl_fixed_t x, wl_fixed_t y) {
    (void)data;
    (void)t;
    (void)time;
    (void)id;
    (void)x;
    (void)y;
}

static void touch_frame(void *data, struct wl_touch *t) {
    (void)data;
    (void)t;
    if (car.dirty) attach_draw();
}

static void touch_cancel(void *data, struct wl_touch *t) {
    (void)data;
    (void)t;
}

static void touch_shape(void *data, struct wl_touch *t, int32_t id, wl_fixed_t major, wl_fixed_t minor) {
    (void)data;
    (void)t;
    (void)id;
    (void)major;
    (void)minor;
}

static void touch_orientation(void *data, struct wl_touch *t, int32_t id, wl_fixed_t orientation) {
    (void)data;
    (void)t;
    (void)id;
    (void)orientation;
}

static const struct wl_touch_listener touch_listener = {
    .down = touch_down,
    .up = touch_up,
    .motion = touch_motion,
    .frame = touch_frame,
    .cancel = touch_cancel,
    .shape = touch_shape,
    .orientation = touch_orientation,
};

static void seat_caps(void *data, struct wl_seat *seat, uint32_t caps) {
    (void)data;
    if ((caps & WL_SEAT_CAPABILITY_POINTER) && !car.pointer) {
        car.pointer = wl_seat_get_pointer(seat);
        wl_pointer_add_listener(car.pointer, &pointer_listener, NULL);
    }
    if ((caps & WL_SEAT_CAPABILITY_TOUCH) && !car.touch) {
        car.touch = wl_seat_get_touch(seat);
        wl_touch_add_listener(car.touch, &touch_listener, NULL);
    }
}

static void seat_name(void *data, struct wl_seat *seat, const char *name) {
    (void)data;
    (void)seat;
    (void)name;
}

static const struct wl_seat_listener seat_listener = {
    .capabilities = seat_caps,
    .name = seat_name,
};

static void registry_global(void *data, struct wl_registry *reg, uint32_t name,
                            const char *iface, uint32_t version) {
    (void)data;
    if (strcmp(iface, wl_compositor_interface.name) == 0) {
        car.comp = wl_registry_bind(reg, name, &wl_compositor_interface, version < 4 ? version : 4);
    } else if (strcmp(iface, wl_shm_interface.name) == 0) {
        car.shm = wl_registry_bind(reg, name, &wl_shm_interface, 1);
    } else if (strcmp(iface, xdg_wm_base_interface.name) == 0) {
        car.wm = wl_registry_bind(reg, name, &xdg_wm_base_interface, version < 3 ? version : 3);
        xdg_wm_base_add_listener(car.wm, &wm_listener, NULL);
    } else if (strcmp(iface, wl_seat_interface.name) == 0) {
        uint32_t v = version < 7 ? version : 7;
        car.seat = wl_registry_bind(reg, name, &wl_seat_interface, v);
        wl_seat_add_listener(car.seat, &seat_listener, NULL);
    }
}

static void registry_remove(void *data, struct wl_registry *reg, uint32_t name) {
    (void)data;
    (void)reg;
    (void)name;
}

static const struct wl_registry_listener registry_listener = {
    .global = registry_global,
    .global_remove = registry_remove,
};

static pid_t car_ui_pid = -1;

static char *dup_name(const uint8_t *name, size_t name_len) {
    if (!name || name_len == 0) return NULL;
    char *buf = malloc(name_len + 1);
    if (!buf) return NULL;
    memcpy(buf, name, name_len);
    buf[name_len] = 0;
    return buf;
}

int car_ui_run(const uint8_t *name, size_t name_len, int width, int height) {
    memset(&car, 0, sizeof(car));
    car.fd = -1;
    car.want_w = width > 0 ? width : 1280;
    car.want_h = height > 0 ? height : 720;
    car.running = 1;
    char *sock = dup_name(name, name_len);
    car.dpy = wl_display_connect(sock && sock[0] ? sock : NULL);
    free(sock);
    if (!car.dpy) return 1;
    car.reg = wl_display_get_registry(car.dpy);
    wl_registry_add_listener(car.reg, &registry_listener, NULL);
    wl_display_roundtrip(car.dpy);
    if (!car.comp || !car.shm || !car.wm) {
        wl_display_disconnect(car.dpy);
        return 2;
    }
    car.surface = wl_compositor_create_surface(car.comp);
    car.xdg_surf = xdg_wm_base_get_xdg_surface(car.wm, car.surface);
    xdg_surface_add_listener(car.xdg_surf, &xdg_surf_listener, NULL);
    car.toplevel = xdg_surface_get_toplevel(car.xdg_surf);
    xdg_toplevel_add_listener(car.toplevel, &toplevel_listener, NULL);
    xdg_toplevel_set_title(car.toplevel, "linux-auto");
    xdg_toplevel_set_app_id(car.toplevel, "linux-auto-car");
    xdg_toplevel_set_maximized(car.toplevel);
    xdg_toplevel_set_fullscreen(car.toplevel, NULL);
    wl_surface_commit(car.surface);
    while (car.running && wl_display_dispatch(car.dpy) != -1) {
        if (car.dirty) attach_draw();
    }
    return 0;
}

int car_ui_spawn(const uint8_t *name, size_t name_len, int width, int height) {
    if (car_ui_pid > 0) {
        kill(car_ui_pid, SIGTERM);
        waitpid(car_ui_pid, NULL, 0);
        car_ui_pid = -1;
    }
    pid_t pid = fork();
    if (pid < 0) return -1;
    if (pid == 0) {
        // No exec follows, so the daemon's own handlers would stay in place.
        signal(SIGTERM, SIG_DFL);
        signal(SIGINT, SIG_DFL);
        setsid();
        int nfd = open("/dev/null", O_RDWR);
        if (nfd >= 0) {
            dup2(nfd, STDIN_FILENO);
            dup2(nfd, STDOUT_FILENO);
            dup2(nfd, STDERR_FILENO);
            if (nfd > 2) close(nfd);
        }
        int rc = car_ui_run(name, name_len, width, height);
        _exit(rc == 0 ? 0 : 1);
    }
    car_ui_pid = pid;
    return 0;
}

void car_ui_stop(void) {
    if (car_ui_pid <= 0) return;
    kill(car_ui_pid, SIGTERM);
    for (int i = 0; i < 20; i++) {
        if (waitpid(car_ui_pid, NULL, WNOHANG) == car_ui_pid) {
            car_ui_pid = -1;
            return;
        }
        usleep(50000);
    }
    kill(car_ui_pid, SIGKILL);
    waitpid(car_ui_pid, NULL, WNOHANG);
    car_ui_pid = -1;
}
