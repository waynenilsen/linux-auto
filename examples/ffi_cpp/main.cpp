// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Wayne Nilsen

// Minimal C++ embedder using the C ABI.
#include "linux_auto.h"

#include <iostream>

int main() {
    la_thread_enter();
    std::cout << "linux-auto " << la_version() << " (abi " << la_abi_version() << ")\n";

    la_config_t *cfg = la_config_default();
    if (!cfg) {
        std::cerr << "config: " << la_error_string(la_last_error()) << "\n";
        return 1;
    }
    la_config_set_size(cfg, 1280, 720);
    la_config_set_cert_dir(cfg, "/tmp/linux-auto-certs");

    la_session_t *session = la_session_create(cfg);
    if (!session) {
        std::cerr << "session: " << la_error_string(la_last_error()) << "\n";
        la_config_destroy(cfg);
        return 1;
    }
    std::cout << "session state " << la_session_state(session) << "\n";

    la_session_destroy(session);
    la_config_destroy(cfg);
    la_thread_leave();
    return 0;
}
