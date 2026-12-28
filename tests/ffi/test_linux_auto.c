// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Wayne Nilsen
#include "linux_auto.h"

#include <arpa/inet.h>
#include <netinet/in.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>

static int g_video;
static int g_touch;
static int g_state;
static int g_audio;
static int g_focus;
static uint32_t g_touch_x;
static uint32_t g_touch_y;
static uint32_t g_touch_action;
static int32_t g_last_state = -1;
static int32_t g_audio_codec;
static uint32_t g_audio_rate;
static uint32_t g_audio_channels;
static int32_t g_focus_state;

static void on_video(void *user, uint32_t w, uint32_t h, uint32_t dpi, uint32_t fps) {
    (void)user;
    (void)dpi;
    (void)fps;
    if (w >= 640 && h >= 480) g_video += 1;
}

static void on_touch(void *user, uint32_t action, uint32_t x, uint32_t y) {
    (void)user;
    g_touch += 1;
    g_touch_action = action;
    g_touch_x = x;
    g_touch_y = y;
}

static void on_state(void *user, int32_t old_state, int32_t new_state) {
    (void)user;
    (void)old_state;
    g_state += 1;
    g_last_state = new_state;
}

static void on_audio(void *user, const la_audio_config_t *cfg) {
    (void)user;
    if (!cfg) return;
    g_audio += 1;
    g_audio_codec = cfg->codec;
    g_audio_rate = cfg->sample_rate;
    g_audio_channels = cfg->channels;
}

static void on_focus(void *user, int32_t focus_state) {
    (void)user;
    g_focus += 1;
    g_focus_state = focus_state;
}

static int fail_at(const char *file, int line, const char *what) {
    fprintf(stderr, "FAIL %s:%d %s err=%d (%s) trap=%d %s\n", file, line, what, la_last_error(),
            la_error_string(la_last_error()), la_last_trap_code(),
            la_last_trap_msg() ? la_last_trap_msg() : "");
    return 1;
}

#define CHECK(cond) do { if (!(cond)) return fail_at(__FILE__, __LINE__, #cond); } while (0)
#define CHECK_OK(expr) do { la_error_t _e = (expr); if (_e != LA_OK) return fail_at(__FILE__, __LINE__, #expr); } while (0)

static int pump(la_session_t *phone, la_hu_t *hu) {
    la_buffer_t buf;
    memset(&buf, 0, sizeof(buf));
    CHECK_OK(la_hu_take_out(hu, &buf));
    if (buf.len > 0) {
        CHECK_OK(la_session_feed_bytes(phone, buf.data, buf.len));
        la_free_buffer(&buf);
    }
    memset(&buf, 0, sizeof(buf));
    CHECK_OK(la_session_take_out(phone, &buf));
    if (buf.len > 0) {
        CHECK_OK(la_hu_feed_bytes(hu, buf.data, buf.len));
        la_free_buffer(&buf);
    }
    return 0;
}

static int test_version_and_errors(void) {
    const char *ver = la_version();
    CHECK(ver != NULL && ver[0] != 0);
    CHECK(la_abi_version() == LA_ABI_VERSION);
    CHECK(strcmp(la_error_string(LA_OK), "ok") == 0);
    CHECK(strstr(la_error_string(LA_ERR_HANDLE), "handle") != NULL);
    CHECK(la_last_error() == LA_OK || la_last_error() >= 0);
    return 0;
}

static int test_config(void) {
    la_config_t *cfg = la_config_default();
    CHECK(cfg != NULL);
    CHECK_OK(la_config_set_size(cfg, 800, 480));
    CHECK_OK(la_config_set_dpi(cfg, 160));
    CHECK_OK(la_config_set_fps(cfg, 30));
    CHECK_OK(la_config_set_display(cfg, false));
    CHECK_OK(la_config_set_cert_dir(cfg, "/tmp/linux-auto-ffi-test-certs"));
    CHECK_OK(la_config_set_backend(cfg, LA_BACKEND_WAYLAND));
    CHECK_OK(la_config_set_backend(cfg, LA_BACKEND_AUTO));
    CHECK(la_config_set_backend(cfg, 99) == LA_ERR_INVALID_ARG);
    CHECK_OK(la_config_set_audio_backend(cfg, LA_AUDIO_PIPEWIRE));
    CHECK_OK(la_config_set_audio_backend(cfg, LA_AUDIO_PULSE));
    CHECK_OK(la_config_set_audio_backend(cfg, LA_AUDIO_NONE));
    CHECK_OK(la_config_set_audio_backend(cfg, LA_AUDIO_AUTO));
    CHECK(la_config_set_audio_backend(cfg, 99) == LA_ERR_INVALID_ARG);
    CHECK_OK(la_config_set_audio_codec(cfg, LA_CODEC_PCM));
    CHECK_OK(la_config_set_audio_codec(cfg, LA_CODEC_AAC_LC));
    CHECK_OK(la_config_set_audio_codec(cfg, LA_CODEC_AUTO));
    CHECK(la_config_set_audio_codec(cfg, 99) == LA_ERR_INVALID_ARG);
    CHECK_OK(la_config_set_cert_mode(cfg, "self-signed"));
    CHECK_OK(la_config_set_cert_mode(cfg, "custom"));
    CHECK(la_config_set_cert_mode(cfg, "bogus") == LA_ERR_INVALID_ARG);
    CHECK_OK(la_config_set_allow_expired(cfg, true));
    CHECK(strstr(la_error_string(LA_ERR_TLS_BAD_CERT), "certificate") != NULL);
    la_config_destroy(cfg);
    return 0;
}

static int test_aap_roundtrip(void) {
    const uint8_t body[] = {0, 1, 0, 6};
    la_buffer_t wire;
    memset(&wire, 0, sizeof(wire));
    CHECK_OK(la_aap_encode_message(0, false, LA_MSG_VERSION_REQUEST, body, sizeof(body), &wire));
    CHECK(wire.data != NULL && wire.len >= 6);

    la_codec_t *codec = la_codec_create();
    CHECK(codec != NULL);
    CHECK_OK(la_codec_feed(codec, wire.data, wire.len));
    la_aap_message_t msg;
    memset(&msg, 0, sizeof(msg));
    int n = la_codec_next(codec, &msg);
    CHECK(n == 1);
    CHECK(msg.channel == 0);
    CHECK(msg.id == LA_MSG_VERSION_REQUEST);
    CHECK(msg.body_len == sizeof(body));
    CHECK(msg.body != NULL && memcmp(msg.body, body, sizeof(body)) == 0);
    la_free(msg.body);
    CHECK(la_codec_next(codec, &msg) == 0);
    la_codec_destroy(codec);
    la_free_buffer(&wire);

    la_buffer_t touch;
    memset(&touch, 0, sizeof(touch));
    CHECK_OK(la_proto_encode_touch(100, 40, LA_ACTION_DOWN, &touch));
    la_touch_event_t ev;
    memset(&ev, 0, sizeof(ev));
    CHECK_OK(la_proto_decode_touch(touch.data, touch.len, &ev));
    CHECK(ev.has_touch == 1);
    CHECK(ev.x == 100 && ev.y == 40 && ev.action == LA_ACTION_DOWN);
    la_free_buffer(&touch);
    return 0;
}

static int test_tls_handshake(la_config_t *cfg) {
    la_session_t *phone = la_session_create(cfg);
    CHECK(phone != NULL);
    /* Session create writes certs; reuse those PEM files via a second config if needed.
       Standalone TLS open needs PEM bytes. Feeding phone/HU covers handshake. */
    la_session_destroy(phone);
    return 0;
}

static int test_session_loopback(void) {
    la_config_t *cfg = la_config_default();
    CHECK(cfg != NULL);
    CHECK_OK(la_config_set_size(cfg, 1280, 720));
    CHECK_OK(la_config_set_cert_dir(cfg, "/tmp/linux-auto-ffi-test-certs"));
    CHECK_OK(la_config_set_display(cfg, false));
    CHECK_OK(la_config_set_audio_backend(cfg, LA_AUDIO_NONE));
    CHECK_OK(la_config_set_audio_codec(cfg, LA_CODEC_PCM));

    la_session_t *phone = la_session_create(cfg);
    CHECK(phone != NULL);
    la_hu_t *hu = la_hu_create(cfg);
    CHECK(hu != NULL);

    la_callbacks_t cb;
    memset(&cb, 0, sizeof(cb));
    cb.on_video_config = on_video;
    cb.on_touch_event = on_touch;
    cb.on_state_change = on_state;
    cb.on_audio_config = on_audio;
    cb.on_audio_focus = on_focus;
    CHECK_OK(la_session_set_callbacks(phone, &cb));

    CHECK_OK(la_hu_begin(hu));

    int i;
    for (i = 0; i < 64; i++) {
        if (pump(phone, hu) != 0) return 1;
        if (la_session_state(phone) == LA_ST_RUNNING && la_hu_video_started(hu)) break;
    }
    CHECK(la_session_state(phone) == LA_ST_RUNNING);
    CHECK(g_state > 0);
    CHECK(g_video > 0);
    CHECK(g_last_state == LA_ST_RUNNING);

    la_session_info_t info;
    memset(&info, 0, sizeof(info));
    CHECK_OK(la_session_info(phone, &info));
    CHECK(info.width == 1280 && info.height == 720);
    CHECK(info.video_started == 1);
    CHECK(g_audio > 0);
    CHECK(g_audio_codec == LA_CODEC_PCM);
    CHECK(g_audio_rate == 48000 && g_audio_channels == 2);

    for (i = 0; i < 16; i++) {
        if (pump(phone, hu) != 0) return 1;
        if (g_focus > 0) break;
    }
    CHECK(g_focus > 0);
    CHECK(g_focus_state == LA_AUDIO_FOCUS_STATE_GAIN);

    uint8_t pcm[640];
    memset(pcm, 0, sizeof(pcm));
    la_error_t audio_rc = la_session_push_audio_frame(phone, 2000, pcm, sizeof(pcm));
    CHECK(audio_rc == LA_OK || audio_rc == LA_ERR_STATE);
    if (pump(phone, hu) != 0) return 1;
    CHECK_OK(la_session_request_audio_focus(phone, LA_AUDIO_FOCUS_RELEASE));
    if (pump(phone, hu) != 0) return 1;

    CHECK_OK(la_hu_send_touch(hu, 100, 40, LA_ACTION_DOWN));
    for (i = 0; i < 16; i++) {
        if (pump(phone, hu) != 0) return 1;
        if (g_touch > 0) break;
    }
    CHECK(g_touch > 0);
    CHECK(g_touch_x == 100 && g_touch_y == 40 && g_touch_action == LA_ACTION_DOWN);

    /* Minimal Annex-B IDR-looking bytes; window may still refuse, which is LA_ERR_STATE. */
    const uint8_t nal[] = {0, 0, 0, 1, 0x65, 0x88, 0x84, 0x00};
    la_error_t pushed = la_session_push_h264_frame(phone, 1000, nal, sizeof(nal));
    CHECK(pushed == LA_OK || pushed == LA_ERR_STATE);
    if (pump(phone, hu) != 0) return 1;

    la_session_destroy(phone);
    la_hu_destroy(hu);
    la_config_destroy(cfg);
    return 0;
}

static int test_tcp_and_usb(void) {
    int32_t fd = -1;
    uint16_t bound = 0;
    CHECK_OK(la_tcp_listen(0, &fd, &bound));
    CHECK(fd >= 0 && bound != 0);
    struct sockaddr_in addr;
    socklen_t addr_len = sizeof addr;
    CHECK(getsockname(fd, (struct sockaddr *)&addr, &addr_len) == 0);
    CHECK(addr.sin_addr.s_addr == htonl(INADDR_LOOPBACK));
    CHECK_OK(la_fd_close(fd));

    CHECK_OK(la_tcp_listen_on("0.0.0.0", 0, &fd, &bound));
    addr_len = sizeof addr;
    CHECK(getsockname(fd, (struct sockaddr *)&addr, &addr_len) == 0);
    CHECK(addr.sin_addr.s_addr == htonl(INADDR_ANY));
    CHECK_OK(la_fd_close(fd));
    CHECK(la_tcp_listen_on("not-an-address", 0, &fd, &bound) != LA_OK);

    bool udc = true;
    bool accessory = true;
    CHECK_OK(la_usb_status(&udc, &accessory));
    /* Probe must succeed even when this machine has no UDC. */
    (void)udc;
    (void)accessory;
    return 0;
}

int main(void) {
    if (la_thread_enter() != 0) {
        fprintf(stderr, "la_thread_enter failed\n");
        return 1;
    }
    if (test_version_and_errors() != 0) return 1;
    if (test_config() != 0) return 1;
    if (test_aap_roundtrip() != 0) return 1;
    la_config_t *cfg = la_config_default();
    if (!cfg) return fail_at(__FILE__, __LINE__, "la_config_default");
    if (la_config_set_cert_dir(cfg, "/tmp/linux-auto-ffi-test-certs") != LA_OK) return 1;
    if (test_tls_handshake(cfg) != 0) return 1;
    la_config_destroy(cfg);
    if (test_session_loopback() != 0) return 1;
    if (test_tcp_and_usb() != 0) return 1;
    la_thread_leave();
    printf("ok: linux-auto C FFI tests\n");
    return 0;
}
