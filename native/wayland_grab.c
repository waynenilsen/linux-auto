// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Wayne Nilsen

// wlr-screencopy grabber: writes packed bgr0 frames to stdout for ffmpeg.
#define _GNU_SOURCE
#include "protocols/wlr-screencopy-unstable-v1-client-protocol.h"

#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>

typedef struct {
    struct wl_display *dpy;
    struct wl_registry *reg;
    struct wl_shm *shm;
    struct wl_output *output;
    struct zwlr_screencopy_manager_v1 *mgr;
    uint32_t mgr_ver;
    int running;
} Grab;

typedef struct {
    uint32_t format;
    uint32_t width;
    uint32_t height;
    uint32_t stride;
    uint32_t flags;
    int got_buffer;
    int got_done;
    int ready;
    int failed;
    struct wl_buffer *buffer;
    void *pixels;
    size_t size;
    int fd;
} Frame;

static Grab g;

static void on_sig(int sig) {
    (void)sig;
    g.running = 0;
}

static void registry_global(void *data, struct wl_registry *reg, uint32_t name,
                            const char *iface, uint32_t version) {
    Grab *grab = data;
    if (strcmp(iface, wl_shm_interface.name) == 0) {
        grab->shm = wl_registry_bind(reg, name, &wl_shm_interface, 1);
    } else if (strcmp(iface, wl_output_interface.name) == 0 && !grab->output) {
        uint32_t v = version < 4 ? version : 4;
        grab->output = wl_registry_bind(reg, name, &wl_output_interface, v);
    } else if (strcmp(iface, zwlr_screencopy_manager_v1_interface.name) == 0) {
        uint32_t v = version < 3 ? version : 3;
        grab->mgr_ver = v;
        grab->mgr = wl_registry_bind(reg, name, &zwlr_screencopy_manager_v1_interface, v);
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

static int shm_alloc(size_t size) {
    int fd = memfd_create("linux-auto-grab", 0);
    if (fd < 0) return -1;
    if (ftruncate(fd, (off_t)size) != 0) {
        close(fd);
        return -1;
    }
    return fd;
}

static void frame_buffer(void *data, struct zwlr_screencopy_frame_v1 *frame,
                         uint32_t format, uint32_t width, uint32_t height, uint32_t stride) {
    (void)frame;
    Frame *f = data;
    f->format = format;
    f->width = width;
    f->height = height;
    f->stride = stride;
    f->got_buffer = 1;
}

static void frame_flags(void *data, struct zwlr_screencopy_frame_v1 *frame, uint32_t flags) {
    (void)frame;
    Frame *f = data;
    f->flags = flags;
}

static void frame_ready(void *data, struct zwlr_screencopy_frame_v1 *frame,
                        uint32_t hi, uint32_t lo, uint32_t ns) {
    (void)frame;
    (void)hi;
    (void)lo;
    (void)ns;
    Frame *f = data;
    f->ready = 1;
}

static void frame_failed(void *data, struct zwlr_screencopy_frame_v1 *frame) {
    (void)frame;
    Frame *f = data;
    f->failed = 1;
}

static void frame_damage(void *data, struct zwlr_screencopy_frame_v1 *frame,
                         uint32_t x, uint32_t y, uint32_t w, uint32_t h) {
    (void)data;
    (void)frame;
    (void)x;
    (void)y;
    (void)w;
    (void)h;
}

static void frame_linux_dmabuf(void *data, struct zwlr_screencopy_frame_v1 *frame,
                               uint32_t format, uint32_t width, uint32_t height) {
    (void)data;
    (void)frame;
    (void)format;
    (void)width;
    (void)height;
}

static void frame_buffer_done(void *data, struct zwlr_screencopy_frame_v1 *frame) {
    (void)frame;
    Frame *f = data;
    f->got_done = 1;
}

static const struct zwlr_screencopy_frame_v1_listener frame_listener = {
    .buffer = frame_buffer,
    .flags = frame_flags,
    .ready = frame_ready,
    .failed = frame_failed,
    .damage = frame_damage,
    .linux_dmabuf = frame_linux_dmabuf,
    .buffer_done = frame_buffer_done,
};

static void frame_release(Frame *f) {
    if (f->buffer) {
        wl_buffer_destroy(f->buffer);
        f->buffer = NULL;
    }
    if (f->pixels && f->size) {
        munmap(f->pixels, f->size);
        f->pixels = NULL;
    }
    if (f->fd >= 0) {
        close(f->fd);
        f->fd = -1;
    }
    f->size = 0;
}

static int write_all(int fd, const uint8_t *p, size_t n) {
    while (n > 0) {
        ssize_t w = write(fd, p, n);
        if (w < 0) {
            if (errno == EINTR) continue;
            return -1;
        }
        p += (size_t)w;
        n -= (size_t)w;
    }
    return 0;
}

static int emit_bgr0(Frame *f, uint32_t want_w, uint32_t want_h) {
    if (!f->pixels || f->width == 0 || f->height == 0) return -1;
    uint32_t w = f->width;
    uint32_t h = f->height;
    int y_invert = (f->flags & ZWLR_SCREENCOPY_FRAME_V1_FLAGS_Y_INVERT) != 0;
    size_t out_w = want_w ? want_w : w;
    size_t out_h = want_h ? want_h : h;
    // Crop or pad to the negotiated size. Capture is usually exact.
    uint8_t *row = malloc(out_w * 4);
    if (!row) return -1;
    uint32_t y;
    for (y = 0; y < out_h; y++) {
        uint32_t src_y = y;
        if (src_y >= h) {
            memset(row, 0, out_w * 4);
        } else {
            if (y_invert) src_y = h - 1 - y;
            const uint8_t *src = (const uint8_t *)f->pixels + (size_t)src_y * f->stride;
            uint32_t x;
            for (x = 0; x < out_w; x++) {
                uint8_t b = 0, gch = 0, r = 0;
                if (x < w) {
                    const uint8_t *px = src + (size_t)x * 4;
                    // wl_shm XRGB8888 / ARGB8888 on little-endian is B,G,R,A in memory.
                    b = px[0];
                    gch = px[1];
                    r = px[2];
                }
                row[x * 4 + 0] = b;
                row[x * 4 + 1] = gch;
                row[x * 4 + 2] = r;
                row[x * 4 + 3] = 0;
            }
        }
        if (write_all(STDOUT_FILENO, row, out_w * 4) != 0) {
            free(row);
            return -1;
        }
    }
    free(row);
    return 0;
}

static int capture_once(uint32_t want_w, uint32_t want_h) {
    Frame f;
    memset(&f, 0, sizeof(f));
    f.fd = -1;
    struct zwlr_screencopy_frame_v1 *frame =
        zwlr_screencopy_manager_v1_capture_output(g.mgr, 1, g.output);
    if (!frame) return -1;
    zwlr_screencopy_frame_v1_add_listener(frame, &frame_listener, &f);
    while (g.running && !f.got_buffer && !f.failed) {
        if (wl_display_dispatch(g.dpy) < 0) {
            zwlr_screencopy_frame_v1_destroy(frame);
            return -1;
        }
    }
    if (g.mgr_ver >= 3) {
        while (g.running && !f.got_done && !f.failed) {
            if (wl_display_dispatch(g.dpy) < 0) {
                zwlr_screencopy_frame_v1_destroy(frame);
                return -1;
            }
        }
    }
    if (f.failed || !f.got_buffer) {
        zwlr_screencopy_frame_v1_destroy(frame);
        return -1;
    }
    f.size = (size_t)f.stride * f.height;
    f.fd = shm_alloc(f.size);
    if (f.fd < 0) {
        zwlr_screencopy_frame_v1_destroy(frame);
        return -1;
    }
    f.pixels = mmap(NULL, f.size, PROT_READ | PROT_WRITE, MAP_SHARED, f.fd, 0);
    if (f.pixels == MAP_FAILED) {
        f.pixels = NULL;
        frame_release(&f);
        zwlr_screencopy_frame_v1_destroy(frame);
        return -1;
    }
    struct wl_shm_pool *pool = wl_shm_create_pool(g.shm, f.fd, (int32_t)f.size);
    f.buffer = wl_shm_pool_create_buffer(pool, 0, (int32_t)f.width, (int32_t)f.height,
                                         (int32_t)f.stride, f.format);
    wl_shm_pool_destroy(pool);
    zwlr_screencopy_frame_v1_copy(frame, f.buffer);
    while (g.running && !f.ready && !f.failed) {
        if (wl_display_dispatch(g.dpy) < 0) {
            frame_release(&f);
            zwlr_screencopy_frame_v1_destroy(frame);
            return -1;
        }
    }
    int rc = -1;
    if (f.ready) rc = emit_bgr0(&f, want_w, want_h);
    frame_release(&f);
    zwlr_screencopy_frame_v1_destroy(frame);
    return rc;
}

static char *dup_name(const uint8_t *name, size_t name_len) {
    char *buf = malloc(name_len + 1);
    if (!buf) return NULL;
    memcpy(buf, name, name_len);
    buf[name_len] = 0;
    return buf;
}

int wayland_grab_run(const uint8_t *name, size_t name_len, int width, int height, int fps) {
    memset(&g, 0, sizeof(g));
    g.running = 1;
    signal(SIGTERM, on_sig);
    signal(SIGINT, on_sig);
    char *sock = NULL;
    if (name_len > 0) sock = dup_name(name, name_len);
    g.dpy = wl_display_connect(sock && sock[0] ? sock : NULL);
    free(sock);
    if (!g.dpy) return 1;
    g.reg = wl_display_get_registry(g.dpy);
    wl_registry_add_listener(g.reg, &registry_listener, &g);
    wl_display_roundtrip(g.dpy);
    if (!g.shm || !g.output || !g.mgr) {
        wl_display_disconnect(g.dpy);
        return 2;
    }
    if (fps <= 0) fps = 30;
    uint32_t want_w = width > 0 ? (uint32_t)width : 0;
    uint32_t want_h = height > 0 ? (uint32_t)height : 0;
    struct timespec period;
    period.tv_sec = 0;
    period.tv_nsec = 1000000000L / fps;
    while (g.running) {
        struct timespec start;
        clock_gettime(CLOCK_MONOTONIC, &start);
        if (capture_once(want_w, want_h) != 0) {
            if (!g.running) break;
            struct timespec wait = {0, 20000000};
            nanosleep(&wait, NULL);
            continue;
        }
        struct timespec now;
        clock_gettime(CLOCK_MONOTONIC, &now);
        long elapsed = (now.tv_sec - start.tv_sec) * 1000000000L + (now.tv_nsec - start.tv_nsec);
        long sleep_ns = period.tv_nsec - elapsed;
        if (sleep_ns > 0) {
            struct timespec sl = {0, sleep_ns};
            nanosleep(&sl, NULL);
        }
    }
    wl_display_disconnect(g.dpy);
    return 0;
}
