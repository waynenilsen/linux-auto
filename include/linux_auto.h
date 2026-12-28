/* SPDX-License-Identifier: GPL-3.0-or-later */
/* SPDX-FileCopyrightText: 2018 f1x.studio (Michal Szwaj) and the OpenCarDev community */
/* SPDX-FileCopyrightText: 2026 The AARE authors (https://github.com/prototux/AARE) */
/* SPDX-FileCopyrightText: 2026 Wayne Nilsen */
/* Derived from AARE and its aasdk protobuf definitions. See docs/provenance.md. */
#ifndef LINUX_AUTO_H
#define LINUX_AUTO_H

/*
 * linux-auto C ABI
 *
 * Embed the Android Auto phone stack from C, C++, or Rust (`extern "C"` /
 * bindgen) without shelling out to the CLI.
 *
 * Handles (`la_config_t *`, `la_session_t *`, …) are opaque. Do not
 * dereference them. On this LP64 Linux ABI they are passed like pointers;
 * the implementation stores boxed Blood objects behind them.
 *
 * Ownership
 *   - Every `la_*_create` / `la_*_default` / `la_*_open` returns a handle
 *     the caller owns. Pair it with the matching `la_*_destroy` / `la_*_close`.
 *   - `la_buffer_t.data` is heap memory owned by the caller. Free it with
 *     `la_free_buffer`. NULL/0-length buffers are valid and free as a no-op.
 *   - Input slices (`const uint8_t *`, `size_t`) are borrowed for the
 *     duration of the call only. The library copies what it needs to keep.
 *   - Callback function pointers are borrowed. They must remain valid until
 *     `la_session_set_callbacks` replaces them or the session is destroyed.
 *     Callbacks run synchronously on the thread that calls `la_session_feed_bytes`
 *     (or `la_session_step`). They must not re-enter the same handle.
 *
 * Errors
 *   - Functions that return `la_error_t` use `LA_OK` (0) on success.
 *   - Functions that return a handle return NULL on failure.
 *   - `la_last_error()` is thread-local: it records the last error on this
 *     thread. `la_error_string` maps a code to a static English string;
 *     never parse it.
 *
 * Threads
 *   - Distinct handles may be used from different threads.
 *   - A single handle is not safe for concurrent use. Serialize calls.
 *   - If you create OS threads yourself, call `la_thread_enter()` once on
 *     each new thread before any other `la_*` call, and `la_thread_leave()`
 *     before the thread exits. The first thread that loads the library is
 *     already registered.
 *   - `la_last_trap_code()` is non-zero if the Blood runtime trapped. That
 *     is distinct from `la_last_error()`.
 *
 * Transport
 *   - The session is a feed-bytes / take-out state machine. Plug in TCP,
 *     USB AOA, RFCOMM, or a custom pipe by copying bytes yourself, or bind
 *     an fd with `la_session_set_fd` and call `la_session_step`.
 */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* -------------------------------------------------------------------------- */
/* Version                                                                    */
/* -------------------------------------------------------------------------- */

/** Library version string, e.g. "0.1.0". Static storage, never free. */
extern const char *la_version(void);

/** Stable C ABI number. Compare against `LA_ABI_VERSION`. */
extern uint32_t la_abi_version(void);

#define LA_ABI_VERSION 2u

/* -------------------------------------------------------------------------- */
/* Errors                                                                     */
/* -------------------------------------------------------------------------- */

typedef int32_t la_error_t;

enum {
    LA_OK = 0,
    LA_ERR_INVALID_ARG = 1,
    LA_ERR_HANDLE = 2,
    LA_ERR_NOMEM = 3,
    LA_ERR_PROTO = 4,
    LA_ERR_TLS = 5,
    LA_ERR_AUTH = 6,
    LA_ERR_IO = 7,
    LA_ERR_STATE = 8,
    LA_ERR_CLOSED = 9,
    LA_ERR_USB = 10,
    LA_ERR_WIFI = 11,
    LA_ERR_OVERFLOW = 12,
    LA_ERR_SHORT = 13,
    LA_ERR_INTERNAL = 14,
    LA_ERR_AGAIN = 15,
    LA_ERR_TLS_BAD_CERT = 16,
    LA_ERR_TLS_CLOCK = 17,
    LA_ERR_TLS_DROP = 18,
    /** The head unit certificate is missing or not covered by the peer CA. */
    LA_ERR_PEER = 19
};

#define LA_BACKEND_AUTO    0
#define LA_BACKEND_WAYLAND 1
#define LA_BACKEND_X11     2

#define LA_AUDIO_AUTO     0
#define LA_AUDIO_PIPEWIRE 1
#define LA_AUDIO_PULSE    2
#define LA_AUDIO_NONE     3

#define LA_CODEC_AUTO   0
#define LA_CODEC_PCM    1
#define LA_CODEC_AAC_LC 2

#define LA_AUDIO_STREAM_GUIDANCE 1
#define LA_AUDIO_STREAM_MEDIA    3

#define LA_AUDIO_FOCUS_RELEASE        0
#define LA_AUDIO_FOCUS_GAIN           1
#define LA_AUDIO_FOCUS_GAIN_TRANSIENT 2
#define LA_AUDIO_FOCUS_GAIN_NAVI      4

#define LA_AUDIO_FOCUS_STATE_GAIN            1
#define LA_AUDIO_FOCUS_STATE_LOSS            3
#define LA_AUDIO_FOCUS_STATE_LOSS_TRANSIENT  5

/** Thread-local last `la_error_t` (0 if the previous call succeeded). */
extern la_error_t la_last_error(void);

/** Static string for `err`. Never NULL. Do not free or parse. */
extern const char *la_error_string(la_error_t err);

/* -------------------------------------------------------------------------- */
/* Buffers                                                                    */
/* -------------------------------------------------------------------------- */

typedef struct la_buffer {
    uint8_t *data;
    size_t len;
} la_buffer_t;

#if defined(__STDC_VERSION__) && __STDC_VERSION__ >= 201112L
_Static_assert(sizeof(la_buffer_t) == 16, "la_buffer_t must be two 64-bit fields");
#endif

/** Frees `buf->data` and zeroes the struct. NULL `buf` is a no-op. */
extern void la_free_buffer(la_buffer_t *buf);

/* -------------------------------------------------------------------------- */
/* Protocol constants (AAP framing, states, ids)                              */
/* -------------------------------------------------------------------------- */

#define LA_FLAG_FIRST     0x01u
#define LA_FLAG_LAST      0x02u
#define LA_FLAG_CONTROL   0x04u
#define LA_FLAG_ENCRYPTED 0x08u

#define LA_ST_VERSION    0
#define LA_ST_HANDSHAKE  1
#define LA_ST_AUTH       2
#define LA_ST_DISCOVERY  3
#define LA_ST_OPENING    4
#define LA_ST_RUNNING    5
#define LA_ST_CLOSED     6

#define LA_MSG_VERSION_REQUEST             1u
#define LA_MSG_VERSION_RESPONSE            2u
#define LA_MSG_ENCAPSULATED_SSL            3u
#define LA_MSG_AUTH_COMPLETE               4u
#define LA_MSG_SERVICE_DISCOVERY_REQUEST   5u
#define LA_MSG_SERVICE_DISCOVERY_RESPONSE  6u
#define LA_MSG_CHANNEL_OPEN_REQUEST        7u
#define LA_MSG_CHANNEL_OPEN_RESPONSE       8u
#define LA_MSG_PING_REQUEST               11u
#define LA_MSG_PING_RESPONSE              12u
#define LA_MSG_BYEBYE_REQUEST             15u
#define LA_MSG_BYEBYE_RESPONSE            16u
#define LA_MSG_AUDIO_FOCUS_REQUEST        18u
#define LA_MSG_AUDIO_FOCUS_NOTIFICATION   19u
#define LA_MSG_MEDIA_DATA                  0u
#define LA_MSG_MEDIA_CODEC_CONFIG          1u
#define LA_MSG_MEDIA_SETUP            0x8000u
#define LA_MSG_INPUT_REPORT           0x8001u

#define LA_ACTION_DOWN  0u
#define LA_ACTION_UP    1u
#define LA_ACTION_MOVED 2u

#define LA_USB_AUTO      0
#define LA_USB_ACCESSORY 1
#define LA_USB_GADGET    2

#define LA_FD_TCP       0
#define LA_FD_RAW       1
#define LA_FD_ONE_FRAME 2

/* -------------------------------------------------------------------------- */
/* Config                                                                     */
/* -------------------------------------------------------------------------- */

typedef struct la_config la_config_t;

/** Heap-allocated defaults: 1280x720@160dpi 30fps, cert dir `/tmp/linux-auto-certs`. */
extern la_config_t *la_config_default(void);

extern void la_config_destroy(la_config_t *cfg);

extern la_error_t la_config_set_size(la_config_t *cfg, uint32_t width, uint32_t height);
extern la_error_t la_config_set_dpi(la_config_t *cfg, uint32_t dpi);
extern la_error_t la_config_set_fps(la_config_t *cfg, uint32_t fps);
extern la_error_t la_config_set_port(la_config_t *cfg, uint16_t port);
extern la_error_t la_config_set_display(la_config_t *cfg, bool on);
extern la_error_t la_config_set_cert_dir(la_config_t *cfg, const char *dir);
extern la_error_t la_config_set_cert_pem(la_config_t *cfg, const uint8_t *pem, size_t len);
extern la_error_t la_config_set_key_pem(la_config_t *cfg, const uint8_t *pem, size_t len);
extern la_error_t la_config_set_ca_pem(la_config_t *cfg, const uint8_t *pem, size_t len);
/**
 * Accept only head units whose certificate is, or chains to, one in `pem`.
 * Unset, a session accepts any head unit: set it before serving a socket
 * that other machines can reach.
 */
extern la_error_t la_config_set_peer_ca_pem(la_config_t *cfg, const uint8_t *pem, size_t len);
/** `mode` is `"self-signed"` (default) or `"custom"` (imported store or PEM). */
extern la_error_t la_config_set_cert_mode(la_config_t *cfg, const char *mode);
extern la_error_t la_config_set_allow_expired(la_config_t *cfg, bool on);
/** `backend` is `LA_BACKEND_AUTO`, `LA_BACKEND_WAYLAND`, or `LA_BACKEND_X11`. */
extern la_error_t la_config_set_backend(la_config_t *cfg, int32_t backend);
/** `backend` is `LA_AUDIO_AUTO`, `LA_AUDIO_PIPEWIRE`, `LA_AUDIO_PULSE`, or `LA_AUDIO_NONE`. */
extern la_error_t la_config_set_audio_backend(la_config_t *cfg, int32_t backend);
/** `codec` is `LA_CODEC_AUTO`, `LA_CODEC_PCM`, or `LA_CODEC_AAC_LC`. */
extern la_error_t la_config_set_audio_codec(la_config_t *cfg, int32_t codec);
extern la_error_t la_config_set_device_name(la_config_t *cfg, const char *name);
extern la_error_t la_config_set_label(la_config_t *cfg, const char *label);
extern la_error_t la_config_set_host(la_config_t *cfg, const char *host);
extern la_error_t la_config_set_bt_addr(la_config_t *cfg, const char *addr);
extern la_error_t la_config_set_bt_channel(la_config_t *cfg, int32_t channel);

/* -------------------------------------------------------------------------- */
/* Session callbacks                                                          */
/* -------------------------------------------------------------------------- */

typedef struct la_audio_config {
    int32_t codec;
    uint32_t sample_rate;
    uint32_t bits;
    uint32_t channels;
    int32_t stream_type;
} la_audio_config_t;

#if defined(__STDC_VERSION__) && __STDC_VERSION__ >= 201112L
_Static_assert(sizeof(la_audio_config_t) == 20, "la_audio_config_t layout");
#endif

typedef void (*la_on_video_config_fn)(void *user, uint32_t width, uint32_t height,
                                      uint32_t dpi, uint32_t fps);
typedef void (*la_on_touch_event_fn)(void *user, uint32_t action, uint32_t x, uint32_t y);
typedef void (*la_on_key_event_fn)(void *user, uint32_t keycode, uint8_t down);
typedef void (*la_on_state_change_fn)(void *user, int32_t old_state, int32_t new_state);
typedef void (*la_on_audio_config_fn)(void *user, const la_audio_config_t *cfg);
typedef void (*la_on_audio_focus_fn)(void *user, int32_t focus_state);

typedef struct la_callbacks {
    void *user;
    la_on_video_config_fn on_video_config;
    la_on_touch_event_fn on_touch_event;
    la_on_key_event_fn on_key_event;
    la_on_state_change_fn on_state_change;
    la_on_audio_config_fn on_audio_config;
    la_on_audio_focus_fn on_audio_focus;
} la_callbacks_t;

#if defined(__STDC_VERSION__) && __STDC_VERSION__ >= 201112L
_Static_assert(sizeof(la_callbacks_t) == 56, "la_callbacks_t is seven 64-bit fields");
#endif

typedef struct la_session_info {
    int32_t state;
    uint32_t width;
    uint32_t height;
    uint32_t dpi;
    uint32_t fps;
    uint8_t video_ch;
    uint8_t input_ch;
    uint8_t sensor_ch;
    uint8_t audio_ch;
    uint8_t video_started;
    uint8_t can_send_video;
    uint32_t frames_sent;
    uint32_t touch_count;
} la_session_info_t;

#if defined(__STDC_VERSION__) && __STDC_VERSION__ >= 201112L
_Static_assert(sizeof(la_session_info_t) == 36, "la_session_info_t layout");
#endif

/* -------------------------------------------------------------------------- */
/* Phone session                                                              */
/* -------------------------------------------------------------------------- */

typedef struct la_session la_session_t;

/**
 * Create a phone-side AAP session. Generates a self-signed cert under the
 * config cert dir when PEM bytes are not set. NULL on failure.
 */
extern la_session_t *la_session_create(const la_config_t *cfg);

extern void la_session_destroy(la_session_t *s);

extern la_error_t la_session_set_callbacks(la_session_t *s, const la_callbacks_t *cb);

/** Push inbound AAP bytes (from TCP, USB, RFCOMM, or a test harness). */
extern la_error_t la_session_feed_bytes(la_session_t *s, const uint8_t *data, size_t len);

/** Copy queued outbound AAP bytes into `out` (caller frees). Empty is success. */
extern la_error_t la_session_take_out(la_session_t *s, la_buffer_t *out);

/**
 * Feed one H.264 access unit. No-op / `LA_ERR_STATE` until the video channel
 * is started and the unacked window allows it.
 */
extern la_error_t la_session_push_h264_frame(la_session_t *s, uint64_t ts_us,
                                             const uint8_t *nal, size_t len);

/** Optional codec-config (SPS/PPS) on the video channel. */
extern la_error_t la_session_push_codec_config(la_session_t *s, const uint8_t *data, size_t len);

extern la_error_t la_session_push_audio(la_session_t *s, uint64_t ts_us,
                                        const uint8_t *pcm, size_t len);

/**
 * Push one audio access unit matching the negotiated codec (PCM s16le or a
 * raw AAC-LC frame). Unlike `la_session_push_audio`, this does not encode.
 */
extern la_error_t la_session_push_audio_frame(la_session_t *s, uint64_t ts_us,
                                             const uint8_t *data, size_t len);

/** `focus_type` is `LA_AUDIO_FOCUS_GAIN`, `GAIN_TRANSIENT`, `GAIN_NAVI`, or `RELEASE`. */
extern la_error_t la_session_request_audio_focus(la_session_t *s, int32_t focus_type);

extern int32_t la_session_state(const la_session_t *s);
extern la_error_t la_session_info(const la_session_t *s, la_session_info_t *out);
/** Last TLS alert description (0 if none). Matches handshake diagnostics. */
extern int32_t la_session_tls_alert(const la_session_t *s);
/** AAP AUTH_COMPLETE status (0 if none; `-3` is head-unit cert refusal). */
extern int32_t la_session_auth_status(const la_session_t *s);

/** Bind a non-blocking fd. `kind` is `LA_FD_TCP`, `LA_FD_RAW`, or `LA_FD_ONE_FRAME`. */
extern la_error_t la_session_set_fd(la_session_t *s, int32_t fd, int32_t kind);

/** One non-blocking read / feed / write cycle on the bound fd. */
extern la_error_t la_session_step(la_session_t *s);

/* -------------------------------------------------------------------------- */
/* Head-unit simulator (for embedding tests and custom HU frontends)          */
/* -------------------------------------------------------------------------- */

typedef struct la_hu la_hu_t;

extern la_hu_t *la_hu_create(const la_config_t *cfg);
extern void la_hu_destroy(la_hu_t *h);
extern la_error_t la_hu_begin(la_hu_t *h);
extern la_error_t la_hu_feed_bytes(la_hu_t *h, const uint8_t *data, size_t len);
extern la_error_t la_hu_take_out(la_hu_t *h, la_buffer_t *out);
extern la_error_t la_hu_send_touch(la_hu_t *h, uint32_t x, uint32_t y, uint32_t action);
extern uint32_t la_hu_frames(const la_hu_t *h);
extern uint8_t la_hu_video_started(const la_hu_t *h);

/* -------------------------------------------------------------------------- */
/* AAP framing codec                                                          */
/* -------------------------------------------------------------------------- */

typedef struct la_aap_message {
    uint8_t channel;
    uint8_t flags;
    uint16_t id;
    uint32_t _pad;
    uint8_t *body;
    size_t body_len;
} la_aap_message_t;

#if defined(__STDC_VERSION__) && __STDC_VERSION__ >= 201112L
_Static_assert(sizeof(la_aap_message_t) == 24, "la_aap_message_t layout");
#endif

/** Encode `plain` (already id+body, or any payload) into on-wire frames. */
extern la_error_t la_aap_encode_plain(uint8_t channel, bool control, bool encrypted,
                                      const uint8_t *plain, size_t plain_len,
                                      la_buffer_t *out);

/** Encode a message id and body (prepends the 2-byte id). */
extern la_error_t la_aap_encode_message(uint8_t channel, bool control, uint16_t id,
                                        const uint8_t *body, size_t body_len,
                                        la_buffer_t *out);

typedef struct la_codec la_codec_t;

extern la_codec_t *la_codec_create(void);
extern void la_codec_destroy(la_codec_t *c);
extern la_error_t la_codec_feed(la_codec_t *c, const uint8_t *data, size_t len);

/**
 * Parse one complete plaintext AAP message.
 * Returns 1 if `out` was filled (caller frees `out->body` via `la_free`),
 * 0 if more bytes are needed, or a negative `la_error_t`.
 */
extern int32_t la_codec_next(la_codec_t *c, la_aap_message_t *out);

extern void la_free(void *p);

/* -------------------------------------------------------------------------- */
/* Protobuf helpers                                                           */
/* -------------------------------------------------------------------------- */

typedef struct la_touch_event {
    uint32_t action;
    uint32_t x;
    uint32_t y;
    uint8_t has_touch;
    uint8_t _pad[3];
} la_touch_event_t;

extern la_error_t la_proto_encode_touch(uint32_t x, uint32_t y, uint32_t action,
                                        la_buffer_t *out);
extern la_error_t la_proto_decode_touch(const uint8_t *data, size_t len,
                                        la_touch_event_t *out);
extern la_error_t la_proto_encode_discovery_request(const char *label,
                                                    const char *device_name,
                                                    const char *instance_id,
                                                    la_buffer_t *out);
extern la_error_t la_proto_encode_sensor_ok(la_buffer_t *out);

/* -------------------------------------------------------------------------- */
/* TLS 1.2 feed-bytes (AAP ENCAPSULATED_SSL)                                  */
/* -------------------------------------------------------------------------- */

typedef struct la_tls la_tls_t;

extern la_tls_t *la_tls_open(bool client, const uint8_t *cert, size_t cert_len,
                             const uint8_t *key, size_t key_len);
extern la_tls_t *la_tls_open_ca(bool client, const uint8_t *cert, size_t cert_len,
                                const uint8_t *key, size_t key_len,
                                const uint8_t *ca, size_t ca_len);
extern void la_tls_close(la_tls_t *t);
extern int32_t la_tls_last_alert(const la_tls_t *t);
extern la_error_t la_tls_handshake(la_tls_t *t, const uint8_t *in, size_t in_len,
                                   la_buffer_t *out);
extern bool la_tls_done(const la_tls_t *t);
extern la_error_t la_tls_encrypt(la_tls_t *t, const uint8_t *plain, size_t len,
                                 la_buffer_t *out);
extern la_error_t la_tls_decrypt(la_tls_t *t, const uint8_t *sealed, size_t len,
                                 la_buffer_t *out);

/* -------------------------------------------------------------------------- */
/* Transport probes                                                           */
/* -------------------------------------------------------------------------- */

/** Listen on 127.0.0.1. Port 0 picks a free one. */
extern la_error_t la_tcp_listen(uint16_t port, int32_t *fd_out, uint16_t *bound_out);
/** Listen on one IPv4 address, `0.0.0.0` for all. See `la_config_set_peer_ca_pem`. */
extern la_error_t la_tcp_listen_on(const char *host, uint16_t port, int32_t *fd_out,
                                   uint16_t *bound_out);
extern la_error_t la_tcp_accept(int32_t listener, int32_t *fd_out);
extern la_error_t la_tcp_connect(const char *host, uint16_t port, int32_t *fd_out);
extern la_error_t la_fd_close(int32_t fd);
extern la_error_t la_usb_status(bool *udc, bool *accessory);
extern la_error_t la_rfcomm_connect(const char *addr, int32_t channel, int32_t *fd_out);

/* -------------------------------------------------------------------------- */
/* Runtime (Blood embedding)                                                  */
/* -------------------------------------------------------------------------- */

extern int32_t la_thread_enter(void);
extern void la_thread_leave(void);
extern int32_t la_last_trap_code(void);
extern const char *la_last_trap_msg(void);
extern int32_t la_cdylib_last_trap(void);

#ifdef __cplusplus
}
#endif

#endif /* LINUX_AUTO_H */
