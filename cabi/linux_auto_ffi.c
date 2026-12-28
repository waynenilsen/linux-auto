// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Wayne Nilsen

/* C helpers for the linux-auto Blood C ABI: heap buffers, TLS last-error,
 * and trampolines that invoke embedder callbacks stored as function pointers. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

static _Thread_local int32_t la_tls_err;

void la__set_error(int32_t e) { la_tls_err = e; }

int32_t la__get_error(void) { return la_tls_err; }

uint64_t la__memdup(const uint8_t *p, size_t n) {
    if (n == 0) return 0;
    uint8_t *q = (uint8_t *)malloc(n);
    if (!q) return 0;
    if (p) memcpy(q, p, n);
    return (uint64_t)(uintptr_t)q;
}

void la__mem_free(uint64_t p) {
    if (p) free((void *)(uintptr_t)p);
}

void la__cb_video(uint64_t cb, uint64_t user, uint32_t w, uint32_t h, uint32_t dpi, uint32_t fps) {
    typedef void (*fn)(void *, uint32_t, uint32_t, uint32_t, uint32_t);
    if (cb) ((fn)(uintptr_t)cb)((void *)(uintptr_t)user, w, h, dpi, fps);
}

void la__cb_touch(uint64_t cb, uint64_t user, uint32_t action, uint32_t x, uint32_t y) {
    typedef void (*fn)(void *, uint32_t, uint32_t, uint32_t);
    if (cb) ((fn)(uintptr_t)cb)((void *)(uintptr_t)user, action, x, y);
}

void la__cb_key(uint64_t cb, uint64_t user, uint32_t keycode, uint8_t down) {
    typedef void (*fn)(void *, uint32_t, uint8_t);
    if (cb) ((fn)(uintptr_t)cb)((void *)(uintptr_t)user, keycode, down);
}

void la__cb_state(uint64_t cb, uint64_t user, int32_t old_state, int32_t new_state) {
    typedef void (*fn)(void *, int32_t, int32_t);
    if (cb) ((fn)(uintptr_t)cb)((void *)(uintptr_t)user, old_state, new_state);
}

void la__cb_audio_config(uint64_t cb, uint64_t user, int32_t codec, uint32_t rate,
                         uint32_t bits, uint32_t ch, int32_t stream) {
    typedef struct {
        int32_t codec;
        uint32_t sample_rate;
        uint32_t bits;
        uint32_t channels;
        int32_t stream_type;
    } la_audio_config_t;
    typedef void (*fn)(void *, const la_audio_config_t *);
    if (!cb) return;
    la_audio_config_t cfg;
    cfg.codec = codec;
    cfg.sample_rate = rate;
    cfg.bits = bits;
    cfg.channels = ch;
    cfg.stream_type = stream;
    ((fn)(uintptr_t)cb)((void *)(uintptr_t)user, &cfg);
}

void la__cb_audio_focus(uint64_t cb, uint64_t user, int32_t state) {
    typedef void (*fn)(void *, int32_t);
    if (cb) ((fn)(uintptr_t)cb)((void *)(uintptr_t)user, state);
}
