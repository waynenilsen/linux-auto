// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Wayne Nilsen

// Linux USB gadget phone role for Android Open Accessory (AOA) head units.
//
// A car is the USB host. The laptop must be able to act as a USB peripheral
// (a UDC in /sys/class/udc). This shim:
//   1. opens /dev/usb_accessory when the kernel has it, or
//   2. on explicit request only, builds a configfs gadget that answers the AOA
//      vendor requests. A UDC carries one gadget, so this never runs beside
//      another one: on Omamobile that gadget is the SSH and recovery link.
//
// Bulk reads use a 16 KiB buffer: a shorter read drops the rest of a USB transfer.
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include "usb_defs.h"
#include <dirent.h>
#include <endian.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>

#define AOA_GET_PROTOCOL 51
#define AOA_SEND_STRING 52
#define AOA_START 53
#define AOA_PROTOCOL 2

#define GADGET_ROOT "/sys/kernel/config/usb_gadget"
#define GADGET_NAME "linuxauto"
#define GADGET_DIR GADGET_ROOT "/" GADGET_NAME
#define FFS_DIR "/dev/ffs-linuxauto"

static int ep0 = -1;
static int ep_out = -1;
static int ep_in = -1;
static int accessory_fd = -1;
static int started = 0;
static char strings[6][256];

void aoa_close(void);

static int write_text(const char *path, const char *text) {
    int fd = open(path, O_WRONLY);
    if (fd < 0) return -1;
    size_t n = strlen(text);
    ssize_t w = write(fd, text, n);
    close(fd);
    return w == (ssize_t)n ? 0 : -1;
}

static int mkdir_p(const char *path) {
    if (mkdir(path, 0755) == 0 || errno == EEXIST) return 0;
    return -1;
}

static int read_first_udc(char *out, size_t cap) {
    FILE *f = popen("ls /sys/class/udc 2>/dev/null | head -n 1", "r");
    if (!f) return -1;
    if (!fgets(out, (int)cap, f)) {
        pclose(f);
        return -1;
    }
    pclose(f);
    size_t n = strlen(out);
    while (n > 0 && (out[n - 1] == '\n' || out[n - 1] == '\r')) out[--n] = 0;
    return n > 0 ? 0 : -1;
}

// FunctionFS descriptor blob: one vendor interface, bulk OUT then bulk IN.
static int write_ffs_descriptors(int fd) {
    struct {
        struct usb_functionfs_descs_head_v2 header;
        uint32_t fs_count;
        uint32_t hs_count;
        struct {
            struct usb_interface_descriptor intf;
            struct usb_endpoint_descriptor_no_audio sink;
            struct usb_endpoint_descriptor_no_audio source;
        } fs, hs;
    } __attribute__((packed)) blob;

    memset(&blob, 0, sizeof(blob));
    blob.header.magic = htole32(FUNCTIONFS_DESCRIPTORS_MAGIC_V2);
    blob.header.length = htole32(sizeof(blob));
    blob.header.flags = htole32(FUNCTIONFS_HAS_FS_DESC | FUNCTIONFS_HAS_HS_DESC);
    blob.fs_count = htole32(3);
    blob.hs_count = htole32(3);

    blob.fs.intf.bLength = sizeof(blob.fs.intf);
    blob.fs.intf.bDescriptorType = USB_DT_INTERFACE;
    blob.fs.intf.bNumEndpoints = 2;
    blob.fs.intf.bInterfaceClass = USB_CLASS_VENDOR_SPEC;
    blob.fs.intf.bInterfaceSubClass = 0xff;
    blob.fs.intf.bInterfaceProtocol = 0;

    blob.fs.sink.bLength = USB_DT_ENDPOINT_SIZE;
    blob.fs.sink.bDescriptorType = USB_DT_ENDPOINT;
    blob.fs.sink.bEndpointAddress = 1 | USB_DIR_OUT;
    blob.fs.sink.bmAttributes = USB_ENDPOINT_XFER_BULK;
    blob.fs.sink.wMaxPacketSize = htole16(64);

    blob.fs.source.bLength = USB_DT_ENDPOINT_SIZE;
    blob.fs.source.bDescriptorType = USB_DT_ENDPOINT;
    blob.fs.source.bEndpointAddress = 2 | USB_DIR_IN;
    blob.fs.source.bmAttributes = USB_ENDPOINT_XFER_BULK;
    blob.fs.source.wMaxPacketSize = htole16(64);

    blob.hs = blob.fs;
    blob.hs.sink.wMaxPacketSize = htole16(512);
    blob.hs.source.wMaxPacketSize = htole16(512);

    return write(fd, &blob, sizeof(blob)) == (ssize_t)sizeof(blob) ? 0 : -1;
}

static int write_ffs_strings(int fd) {
    struct usb_functionfs_strings_head head;
    const char *s = "Android Auto";
    memset(&head, 0, sizeof(head));
    head.magic = htole32(FUNCTIONFS_STRINGS_MAGIC);
    head.length = htole32(sizeof(head) + 2 + strlen(s) + 1);
    head.str_count = htole32(1);
    head.lang_count = htole32(1);
    uint16_t lang = htole16(0x0409);
    if (write(fd, &head, sizeof(head)) != (ssize_t)sizeof(head)) return -1;
    if (write(fd, &lang, 2) != 2) return -1;
    if (write(fd, s, strlen(s) + 1) != (ssize_t)(strlen(s) + 1)) return -1;
    return 0;
}

static int setup_configfs(const char *udc) {
    if (mkdir_p("/sys/kernel/config/usb_gadget") != 0) return -1;
    if (mkdir_p(GADGET_DIR) != 0) return -1;
    if (write_text(GADGET_DIR "/idVendor", "0x18d1") != 0) return -1;
    // 0x2d00 is the AOA accessory product id. Head units that probe AOA first
    // still send vendor requests; we answer those on ep0 before bulk I/O.
    if (write_text(GADGET_DIR "/idProduct", "0x2d00") != 0) return -1;
    if (write_text(GADGET_DIR "/bcdDevice", "0x0100") != 0) return -1;
    if (write_text(GADGET_DIR "/bcdUSB", "0x0200") != 0) return -1;
    mkdir_p(GADGET_DIR "/strings/0x409");
    write_text(GADGET_DIR "/strings/0x409/manufacturer", "Android");
    write_text(GADGET_DIR "/strings/0x409/product", "Android Auto");
    write_text(GADGET_DIR "/strings/0x409/serialnumber", "linux-auto");
    mkdir_p(GADGET_DIR "/configs/c.1");
    mkdir_p(GADGET_DIR "/configs/c.1/strings/0x409");
    write_text(GADGET_DIR "/configs/c.1/strings/0x409/configuration", "accessory");
    write_text(GADGET_DIR "/configs/c.1/MaxPower", "500");
    mkdir_p(GADGET_DIR "/functions/ffs.android");
    // Ignore EEXIST from a previous bind.
    symlink(GADGET_DIR "/functions/ffs.android", GADGET_DIR "/configs/c.1/ffs.android");

    mkdir_p(FFS_DIR);
    if (mount("android", FFS_DIR, "functionfs", 0, NULL) != 0 && errno != EBUSY && errno != EINVAL) {
        // Some kernels want the function instance name.
        if (mount("ffs.android", FFS_DIR, "functionfs", 0, NULL) != 0 && errno != EBUSY) return -1;
    }

    ep0 = open(FFS_DIR "/ep0", O_RDWR);
    if (ep0 < 0) return -1;
    if (write_ffs_descriptors(ep0) != 0) return -1;
    if (write_ffs_strings(ep0) != 0) return -1;
    if (write_text(GADGET_DIR "/UDC", udc) != 0) return -1;
    return 0;
}

static void handle_setup(const struct usb_ctrlrequest *req) {
    uint8_t buf[256];
    if ((req->bRequestType & USB_TYPE_MASK) != USB_TYPE_VENDOR) {
        // Stall unknown standard requests by reading/writing nothing useful.
        if (req->bRequestType & USB_DIR_IN) {
            if (write(ep0, "", 0) < 0) { /* ignore */ }
        } else if (req->wLength) {
            if (read(ep0, buf, sizeof(buf)) < 0) { /* ignore */ }
        }
        return;
    }
    if (req->bRequest == AOA_GET_PROTOCOL && (req->bRequestType & USB_DIR_IN)) {
        uint16_t proto = AOA_PROTOCOL;
        if (write(ep0, &proto, 2) < 0) { /* ignore */ }
        return;
    }
    if (req->bRequest == AOA_SEND_STRING && !(req->bRequestType & USB_DIR_IN)) {
        size_t n = req->wLength;
        if (n > sizeof(buf)) n = sizeof(buf);
        ssize_t got = read(ep0, buf, n);
        if (got > 0 && req->wIndex < 6) {
            size_t copy = (size_t)got;
            if (copy >= sizeof(strings[0])) copy = sizeof(strings[0]) - 1;
            memcpy(strings[req->wIndex], buf, copy);
            strings[req->wIndex][copy] = 0;
        }
        return;
    }
    if (req->bRequest == AOA_START) {
        started = 1;
        if (req->wLength == 0 && (req->bRequestType & USB_DIR_IN) == 0) {
            // Status stage for a zero-length OUT is a read of 0 on some kernels
            // and a write of 0 on others; try the IN completion.
        }
        if (ep_out < 0) ep_out = open(FFS_DIR "/ep1", O_RDWR);
        if (ep_in < 0) ep_in = open(FFS_DIR "/ep2", O_RDWR);
        return;
    }
    if (req->bRequestType & USB_DIR_IN) {
        if (write(ep0, "", 0) < 0) { /* ignore */ }
    } else if (req->wLength) {
        if (read(ep0, buf, sizeof(buf)) < 0) { /* ignore */ }
    }
}

// Drain pending FunctionFS events. Returns 1 when bulk endpoints are usable.
int aoa_poll(void) {
    if (accessory_fd >= 0) return 1;
    if (ep0 < 0) return 0;
    struct usb_functionfs_event ev;
    for (;;) {
        ssize_t n = read(ep0, &ev, sizeof(ev));
        if (n < 0) {
            if (errno == EAGAIN || errno == EWOULDBLOCK) break;
            return -1;
        }
        if (n < (ssize_t)sizeof(ev)) break;
        if (ev.type == FUNCTIONFS_SETUP) handle_setup(&ev.u.setup);
        else if (ev.type == FUNCTIONFS_ENABLE) {
            if (ep_out < 0) ep_out = open(FFS_DIR "/ep1", O_RDWR);
            if (ep_in < 0) ep_in = open(FFS_DIR "/ep2", O_RDWR);
            started = 1;
        } else if (ev.type == FUNCTIONFS_DISABLE || ev.type == FUNCTIONFS_UNBIND) {
            started = 0;
        }
    }
    return (started && ep_out >= 0 && ep_in >= 0) ? 1 : 0;
}

// 1 when `root` (a configfs usb_gadget directory) holds a gadget that is not
// ours. One that is unbound counts too: its owner may be about to bind it again.
int aoa_other_gadget(const uint8_t *root, size_t root_len) {
    char path[512];
    if (!root || root_len == 0 || root_len >= sizeof(path)) return 0;
    memcpy(path, root, root_len);
    path[root_len] = 0;
    DIR *d = opendir(path);
    if (!d) return 0;
    int found = 0;
    struct dirent *e;
    while (!found && (e = readdir(d))) {
        found = e->d_name[0] != '.' && strcmp(e->d_name, GADGET_NAME) != 0;
    }
    closedir(d);
    return found;
}

// mode: 0 or 1 /dev/usb_accessory, 2 functionfs gadget.
// Returns 0 on success, -1 when there is no transport, -2 when another gadget exists.
int aoa_open(int mode) {
    aoa_close();
    if (mode != 2) {
        accessory_fd = open("/dev/usb_accessory", O_RDWR | O_NONBLOCK);
        return accessory_fd >= 0 ? 0 : -1;
    }
    if (aoa_other_gadget((const uint8_t *)GADGET_ROOT, strlen(GADGET_ROOT))) return -2;
    char udc[128];
    if (read_first_udc(udc, sizeof(udc)) != 0) return -1;
    if (setup_configfs(udc) != 0) return -1;
    int flags = fcntl(ep0, F_GETFL, 0);
    if (flags >= 0) fcntl(ep0, F_SETFL, flags | O_NONBLOCK);
    return 0;
}

int aoa_ready(void) {
    return aoa_poll() == 1 ? 1 : 0;
}

// Read one bulk chunk. cap should be at least 16384.
int aoa_read(uint8_t *buf, size_t cap) {
    int fd = accessory_fd >= 0 ? accessory_fd : ep_out;
    if (fd < 0) {
        if (aoa_poll() != 1) return -2;
        fd = accessory_fd >= 0 ? accessory_fd : ep_out;
    }
    if (fd < 0) return -2;
    if (cap < 16384) {
        // Refuse short reads: the kernel drops the unread tail of a bulk transfer.
        uint8_t tmp[16384];
        ssize_t n = read(fd, tmp, sizeof(tmp));
        if (n > 0) {
            size_t copy = (size_t)n < cap ? (size_t)n : cap;
            memcpy(buf, tmp, copy);
            return (int)copy;
        }
        if (n == 0) return 0;
        if (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR) return -2;
        return -1;
    }
    ssize_t n = read(fd, buf, cap);
    if (n > 0) return (int)n;
    if (n == 0) return 0;
    if (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR) return -2;
    return -1;
}

// Write one AAP frame as a single bulk transfer.
int aoa_write(const uint8_t *buf, size_t len) {
    int fd = accessory_fd >= 0 ? accessory_fd : ep_in;
    if (fd < 0) return -1;
    size_t off = 0;
    while (off < len) {
        ssize_t n = write(fd, buf + off, len - off);
        if (n > 0) {
            off += (size_t)n;
            continue;
        }
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) return off == 0 ? -2 : (int)off;
        return -1;
    }
    return (int)len;
}

void aoa_close(void) {
    if (accessory_fd >= 0) close(accessory_fd);
    if (ep_in >= 0) close(ep_in);
    if (ep_out >= 0) close(ep_out);
    if (ep0 >= 0) close(ep0);
    accessory_fd = ep_in = ep_out = ep0 = -1;
    started = 0;
}

int aoa_udc_present(void) {
    char udc[128];
    return read_first_udc(udc, sizeof(udc)) == 0 ? 1 : 0;
}

int aoa_accessory_present(void) {
    return access("/dev/usb_accessory", R_OK | W_OK) == 0 ? 1 : 0;
}
