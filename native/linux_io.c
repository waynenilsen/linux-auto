// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Wayne Nilsen

// Non-blocking fd helpers and Bluetooth RFCOMM for the phone transports.
#define _GNU_SOURCE
#include <bluetooth/bluetooth.h>
#include <bluetooth/rfcomm.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <unistd.h>

int linux_set_nonblocking(int fd, int on) {
    int flags = fcntl(fd, F_GETFL, 0);
    if (flags < 0) return -1;
    if (on) flags |= O_NONBLOCK;
    else flags &= ~O_NONBLOCK;
    return fcntl(fd, F_SETFL, flags);
}

// Returns bytes read, 0 on EOF, -1 on error, -2 on EAGAIN.
int linux_read(int fd, uint8_t *buf, size_t cap) {
    if (cap == 0) return 0;
    ssize_t n = read(fd, buf, cap);
    if (n > 0) return (int)n;
    if (n == 0) return 0;
    if (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR) return -2;
    return -1;
}

// Returns bytes written, -1 on error, -2 on EAGAIN.
int linux_write(int fd, const uint8_t *buf, size_t len) {
    if (len == 0) return 0;
    ssize_t n = write(fd, buf, len);
    if (n >= 0) return (int)n;
    if (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR) return -2;
    return -1;
}

int linux_close(int fd) {
    if (fd < 0) return 0;
    return close(fd);
}

// Read a symlink. Returns bytes written, or -1.
int linux_readlink(const uint8_t *path, size_t path_len, uint8_t *out, size_t out_cap) {
    char buf[4096];
    if (path_len == 0 || path_len >= sizeof(buf) || out_cap == 0) return -1;
    memcpy(buf, path, path_len);
    buf[path_len] = 0;
    ssize_t n = readlink(buf, (char *)out, out_cap);
    return n < 0 ? -1 : (int)n;
}

// Connect an RFCOMM client to addr "AA:BB:CC:DD:EE:FF" on channel (1-30).
// Returns the socket fd, or -1.
int rfcomm_connect(const uint8_t *addr, size_t addr_len, int channel) {
    char text[32];
    if (addr_len == 0 || addr_len >= sizeof(text) || channel < 1 || channel > 30) return -1;
    memcpy(text, addr, addr_len);
    text[addr_len] = 0;

    int fd = socket(AF_BLUETOOTH, SOCK_STREAM, BTPROTO_RFCOMM);
    if (fd < 0) return -1;

    struct sockaddr_rc rc;
    memset(&rc, 0, sizeof(rc));
    rc.rc_family = AF_BLUETOOTH;
    rc.rc_channel = (uint8_t)channel;
    if (str2ba(text, &rc.rc_bdaddr) != 0) {
        close(fd);
        return -1;
    }
    if (connect(fd, (struct sockaddr *)&rc, sizeof(rc)) != 0) {
        close(fd);
        return -1;
    }
    linux_set_nonblocking(fd, 1);
    return fd;
}
