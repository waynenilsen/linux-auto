// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Wayne Nilsen

// USB chapter-9 / FunctionFS layout used by native/usb_aoa.c.
// Local copies so Blood can compile this file for a fetched package:
// external FFI is built with -fno-gnu-inline-asm, and linux/usb/ch9.h
// pulls GNU inline assembly through asm/byteorder.h.
#ifndef LINUX_AUTO_USB_DEFS_H
#define LINUX_AUTO_USB_DEFS_H

#include <stdint.h>

#define USB_DIR_OUT 0
#define USB_DIR_IN 0x80
#define USB_TYPE_MASK (0x03 << 5)
#define USB_TYPE_VENDOR (0x02 << 5)
#define USB_DT_INTERFACE 0x04
#define USB_DT_ENDPOINT 0x05
#define USB_DT_ENDPOINT_SIZE 7
#define USB_CLASS_VENDOR_SPEC 0xff
#define USB_ENDPOINT_XFER_BULK 2

struct usb_ctrlrequest {
    uint8_t bRequestType;
    uint8_t bRequest;
    uint16_t wValue;
    uint16_t wIndex;
    uint16_t wLength;
} __attribute__((packed));

struct usb_interface_descriptor {
    uint8_t bLength;
    uint8_t bDescriptorType;
    uint8_t bInterfaceNumber;
    uint8_t bAlternateSetting;
    uint8_t bNumEndpoints;
    uint8_t bInterfaceClass;
    uint8_t bInterfaceSubClass;
    uint8_t bInterfaceProtocol;
    uint8_t iInterface;
} __attribute__((packed));

struct usb_endpoint_descriptor_no_audio {
    uint8_t bLength;
    uint8_t bDescriptorType;
    uint8_t bEndpointAddress;
    uint8_t bmAttributes;
    uint16_t wMaxPacketSize;
    uint8_t bInterval;
} __attribute__((packed));

#define FUNCTIONFS_DESCRIPTORS_MAGIC_V2 3
#define FUNCTIONFS_STRINGS_MAGIC 2
#define FUNCTIONFS_HAS_FS_DESC 1
#define FUNCTIONFS_HAS_HS_DESC 2
#define FUNCTIONFS_SETUP 4
#define FUNCTIONFS_ENABLE 2
#define FUNCTIONFS_DISABLE 3
#define FUNCTIONFS_UNBIND 1

struct usb_functionfs_descs_head_v2 {
    uint32_t magic;
    uint32_t length;
    uint32_t flags;
} __attribute__((packed));

struct usb_functionfs_strings_head {
    uint32_t magic;
    uint32_t length;
    uint32_t str_count;
    uint32_t lang_count;
} __attribute__((packed));

struct usb_functionfs_event {
    union {
        struct usb_ctrlrequest setup;
    } __attribute__((packed)) u;
    uint8_t type;
    uint8_t _pad[3];
} __attribute__((packed));

#endif
