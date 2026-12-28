// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Wayne Nilsen

/* Minimal C embedder: version, config, AAP encode, phone session lifecycle. */
#include "linux_auto.h"

#include <stdio.h>
#include <string.h>

int main(void) {
    la_thread_enter();
    printf("linux-auto %s (abi %u)\n", la_version(), la_abi_version());

    la_config_t *cfg = la_config_default();
    if (!cfg) {
        fprintf(stderr, "config: %s\n", la_error_string(la_last_error()));
        return 1;
    }
    la_config_set_size(cfg, 1280, 720);
    la_config_set_cert_dir(cfg, "/tmp/linux-auto-certs");

    uint8_t body[] = {0, 1, 0, 7};
    la_buffer_t wire;
    memset(&wire, 0, sizeof(wire));
    if (la_aap_encode_message(0, false, LA_MSG_VERSION_REQUEST, body, sizeof(body), &wire) != LA_OK) {
        fprintf(stderr, "encode: %s\n", la_error_string(la_last_error()));
        return 1;
    }
    printf("aap version-request frame: %zu bytes\n", wire.len);
    la_free_buffer(&wire);

    la_session_t *session = la_session_create(cfg);
    if (!session) {
        fprintf(stderr, "session: %s\n", la_error_string(la_last_error()));
        return 1;
    }
    printf("session state %d\n", la_session_state(session));

    la_session_destroy(session);
    la_config_destroy(cfg);
    la_thread_leave();
    return 0;
}
