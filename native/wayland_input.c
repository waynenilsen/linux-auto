// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Wayne Nilsen

// Native Wayland input injection for the dedicated car display.
// Uses wlr-virtual-pointer (touch/pointer) and virtual-keyboard (HW keys).
#define _GNU_SOURCE
#include "protocols/wlr-virtual-pointer-unstable-v1-client-protocol.h"
#include "protocols/virtual-keyboard-unstable-v1-client-protocol.h"

#include <linux/input-event-codes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>
#include <xkbcommon/xkbcommon.h>

#define WL_POINTERS 8

typedef struct {
    struct wl_display *dpy;
    struct wl_registry *reg;
    struct wl_seat *seat;
    struct wl_output *output;
    struct zwlr_virtual_pointer_manager_v1 *ptr_mgr;
    struct zwp_virtual_keyboard_manager_v1 *kbd_mgr;
    struct zwlr_virtual_pointer_v1 *ptr[WL_POINTERS];
    struct zwp_virtual_keyboard_v1 *kbd;
    uint32_t extent_w;
    uint32_t extent_h;
    int32_t px;
    int32_t py;
    int32_t down;
    int ptr_down[WL_POINTERS];
    int ready;
} WlInput;

static WlInput g;

static uint32_t now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint32_t)(ts.tv_sec * 1000u + (uint32_t)(ts.tv_nsec / 1000000u));
}

static void registry_global(void *data, struct wl_registry *reg, uint32_t name,
                            const char *iface, uint32_t version) {
    WlInput *in = data;
    if (strcmp(iface, wl_seat_interface.name) == 0) {
        uint32_t v = version < 7 ? version : 7;
        in->seat = wl_registry_bind(reg, name, &wl_seat_interface, v);
    } else if (strcmp(iface, wl_output_interface.name) == 0 && !in->output) {
        uint32_t v = version < 4 ? version : 4;
        in->output = wl_registry_bind(reg, name, &wl_output_interface, v);
    } else if (strcmp(iface, zwlr_virtual_pointer_manager_v1_interface.name) == 0) {
        uint32_t v = version < 2 ? version : 2;
        in->ptr_mgr = wl_registry_bind(reg, name, &zwlr_virtual_pointer_manager_v1_interface, v);
    } else if (strcmp(iface, zwp_virtual_keyboard_manager_v1_interface.name) == 0) {
        in->kbd_mgr = wl_registry_bind(reg, name, &zwp_virtual_keyboard_manager_v1_interface, 1);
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

static struct zwlr_virtual_pointer_v1 *make_pointer(WlInput *in) {
    if (!in->ptr_mgr) return NULL;
    uint32_t ver = zwlr_virtual_pointer_manager_v1_get_version(in->ptr_mgr);
    if (ver >= 2 && in->output) {
        return zwlr_virtual_pointer_manager_v1_create_virtual_pointer_with_output(
            in->ptr_mgr, in->seat, in->output);
    }
    return zwlr_virtual_pointer_manager_v1_create_virtual_pointer(in->ptr_mgr, in->seat);
}

static int load_keymap(WlInput *in) {
    if (!in->kbd) return -1;
    struct xkb_context *ctx = xkb_context_new(XKB_CONTEXT_NO_FLAGS);
    if (!ctx) return -1;
    struct xkb_rule_names names = {0};
    names.rules = "evdev";
    names.model = "pc105";
    names.layout = "us";
    struct xkb_keymap *km = xkb_keymap_new_from_names(ctx, &names, XKB_KEYMAP_COMPILE_NO_FLAGS);
    if (!km) {
        xkb_context_unref(ctx);
        return -1;
    }
    char *map = xkb_keymap_get_as_string(km, XKB_KEYMAP_FORMAT_TEXT_V1);
    xkb_keymap_unref(km);
    xkb_context_unref(ctx);
    if (!map) return -1;
    size_t size = strlen(map) + 1;
    int fd = memfd_create("linux-auto-keymap", 0);
    if (fd < 0) {
        free(map);
        return -1;
    }
    if (ftruncate(fd, (off_t)size) != 0) {
        close(fd);
        free(map);
        return -1;
    }
    void *mem = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (mem == MAP_FAILED) {
        close(fd);
        free(map);
        return -1;
    }
    memcpy(mem, map, size);
    munmap(mem, size);
    free(map);
    zwp_virtual_keyboard_v1_keymap(in->kbd, WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1, fd, (uint32_t)size);
    close(fd);
    return 0;
}

static void wayland_reset(void) {
    int i;
    for (i = 0; i < WL_POINTERS; i++) {
        if (g.ptr[i]) {
            zwlr_virtual_pointer_v1_destroy(g.ptr[i]);
            g.ptr[i] = NULL;
        }
        g.ptr_down[i] = 0;
    }
    if (g.kbd) {
        zwp_virtual_keyboard_v1_destroy(g.kbd);
        g.kbd = NULL;
    }
    if (g.kbd_mgr) {
        // no destroy required beyond proxy
        wl_proxy_destroy((struct wl_proxy *)g.kbd_mgr);
        g.kbd_mgr = NULL;
    }
    if (g.ptr_mgr) {
        zwlr_virtual_pointer_manager_v1_destroy(g.ptr_mgr);
        g.ptr_mgr = NULL;
    }
    if (g.output) {
        wl_output_destroy(g.output);
        g.output = NULL;
    }
    if (g.seat) {
        wl_seat_destroy(g.seat);
        g.seat = NULL;
    }
    if (g.reg) {
        wl_registry_destroy(g.reg);
        g.reg = NULL;
    }
    if (g.dpy) {
        wl_display_disconnect(g.dpy);
        g.dpy = NULL;
    }
    memset(&g, 0, sizeof(g));
}

static char *dup_name(const uint8_t *name, size_t name_len) {
    char *buf = malloc(name_len + 1);
    if (!buf) return NULL;
    memcpy(buf, name, name_len);
    buf[name_len] = 0;
    return buf;
}

int wayland_open(const uint8_t *name, size_t name_len, int extent_w, int extent_h) {
    wayland_reset();
    if (name_len == 0) return -1;
    char *sock = dup_name(name, name_len);
    if (!sock) return -1;
    g.dpy = wl_display_connect(sock);
    free(sock);
    if (!g.dpy) return -1;
    g.extent_w = extent_w > 0 ? (uint32_t)extent_w : 1;
    g.extent_h = extent_h > 0 ? (uint32_t)extent_h : 1;
    g.reg = wl_display_get_registry(g.dpy);
    wl_registry_add_listener(g.reg, &registry_listener, &g);
    wl_display_roundtrip(g.dpy);
    wl_display_roundtrip(g.dpy);
    if (!g.ptr_mgr) {
        wayland_reset();
        return -1;
    }
    g.ptr[0] = make_pointer(&g);
    if (!g.ptr[0]) {
        wayland_reset();
        return -1;
    }
    if (g.kbd_mgr && g.seat) {
        g.kbd = zwp_virtual_keyboard_manager_v1_create_virtual_keyboard(g.kbd_mgr, g.seat);
        if (g.kbd && load_keymap(&g) != 0) {
            zwp_virtual_keyboard_v1_destroy(g.kbd);
            g.kbd = NULL;
        }
    }
    // Park the pointer so the compositor can emit enter before the first tap.
    zwlr_virtual_pointer_v1_motion_absolute(g.ptr[0], now_ms(), 1, 1, g.extent_w, g.extent_h);
    zwlr_virtual_pointer_v1_frame(g.ptr[0]);
    wl_display_roundtrip(g.dpy);
    g.ready = 1;
    return 0;
}

void wayland_close(void) {
    wayland_reset();
}

static struct zwlr_virtual_pointer_v1 *ptr_at(int id) {
    if (id < 0 || id >= WL_POINTERS || !g.ready) return NULL;
    if (!g.ptr[id]) g.ptr[id] = make_pointer(&g);
    return g.ptr[id];
}

int wayland_motion(int x, int y) {
    if (!g.ready || !g.ptr[0]) return -1;
    if (x < 0) x = 0;
    if (y < 0) y = 0;
    g.px = x;
    g.py = y;
    zwlr_virtual_pointer_v1_motion_absolute(g.ptr[0], now_ms(), (uint32_t)x, (uint32_t)y, g.extent_w, g.extent_h);
    zwlr_virtual_pointer_v1_frame(g.ptr[0]);
    wl_display_flush(g.dpy);
    return 0;
}

int wayland_button(int button, int down) {
    if (!g.ready || !g.ptr[0]) return -1;
    uint32_t linux_btn = button <= 1 ? BTN_LEFT : (button == 2 ? BTN_MIDDLE : BTN_RIGHT);
    uint32_t state = down ? WL_POINTER_BUTTON_STATE_PRESSED : WL_POINTER_BUTTON_STATE_RELEASED;
    zwlr_virtual_pointer_v1_button(g.ptr[0], now_ms(), linux_btn, state);
    zwlr_virtual_pointer_v1_frame(g.ptr[0]);
    wl_display_flush(g.dpy);
    g.down = down ? 1 : 0;
    g.ptr_down[0] = g.down;
    return 0;
}

int wayland_key(int evdev, int down) {
    if (!g.ready || !g.kbd || evdev <= 0) return -1;
    zwp_virtual_keyboard_v1_key(g.kbd, now_ms(), (uint32_t)evdev,
                                down ? WL_KEYBOARD_KEY_STATE_PRESSED : WL_KEYBOARD_KEY_STATE_RELEASED);
    wl_display_flush(g.dpy);
    return 0;
}

int wayland_wheel(int direction) {
    if (!g.ready || !g.ptr[0]) return -1;
    int discrete = direction < 0 ? -1 : 1;
    wl_fixed_t value = wl_fixed_from_int(discrete * 15);
    uint32_t t = now_ms();
    zwlr_virtual_pointer_v1_axis_source(g.ptr[0], WL_POINTER_AXIS_SOURCE_WHEEL);
    zwlr_virtual_pointer_v1_axis(g.ptr[0], t, WL_POINTER_AXIS_VERTICAL_SCROLL, value);
    zwlr_virtual_pointer_v1_axis_discrete(g.ptr[0], t, WL_POINTER_AXIS_VERTICAL_SCROLL, value, discrete);
    zwlr_virtual_pointer_v1_frame(g.ptr[0]);
    wl_display_flush(g.dpy);
    return 0;
}

// state: 0 up, 1 down, 2 move. id is the contact index.
int wayland_touch(int id, int x, int y, int state) {
    struct zwlr_virtual_pointer_v1 *p = ptr_at(id);
    if (!p) return -1;
    if (x < 0) x = 0;
    if (y < 0) y = 0;
    if (id == 0) {
        g.px = x;
        g.py = y;
    }
    zwlr_virtual_pointer_v1_motion_absolute(p, now_ms(), (uint32_t)x, (uint32_t)y, g.extent_w, g.extent_h);
    if (state == 1 && !g.ptr_down[id]) {
        zwlr_virtual_pointer_v1_button(p, now_ms(), BTN_LEFT, WL_POINTER_BUTTON_STATE_PRESSED);
        g.ptr_down[id] = 1;
        if (id == 0) g.down = 1;
    } else if (state == 0 && g.ptr_down[id]) {
        zwlr_virtual_pointer_v1_button(p, now_ms(), BTN_LEFT, WL_POINTER_BUTTON_STATE_RELEASED);
        g.ptr_down[id] = 0;
        if (id == 0) g.down = 0;
    }
    zwlr_virtual_pointer_v1_frame(p);
    wl_display_flush(g.dpy);
    return 0;
}

int wayland_pointer_x(void) { return g.px; }
int wayland_pointer_y(void) { return g.py; }
int wayland_button_down(void) { return g.down; }
