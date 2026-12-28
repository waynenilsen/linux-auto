// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Wayne Nilsen

// XTest injection for the virtual second monitor that XFCE runs on.
#include <X11/Xlib.h>
#include <X11/extensions/XTest.h>
#include <X11/keysym.h>
#include <stdint.h>
#include <string.h>

static Display *dpy = NULL;

int x11_open(const uint8_t *name, size_t name_len) {
    char buf[128];
    if (name_len == 0 || name_len >= sizeof(buf)) return -1;
    memcpy(buf, name, name_len);
    buf[name_len] = 0;
    if (dpy) {
        XCloseDisplay(dpy);
        dpy = NULL;
    }
    dpy = XOpenDisplay(buf);
    return dpy ? 0 : -1;
}

void x11_close(void) {
    if (dpy) {
        XCloseDisplay(dpy);
        dpy = NULL;
    }
}

int x11_width(void) {
    if (!dpy) return 0;
    return DisplayWidth(dpy, DefaultScreen(dpy));
}

int x11_height(void) {
    if (!dpy) return 0;
    return DisplayHeight(dpy, DefaultScreen(dpy));
}

int x11_motion(int x, int y) {
    if (!dpy) return -1;
    XTestFakeMotionEvent(dpy, DefaultScreen(dpy), x, y, CurrentTime);
    XFlush(dpy);
    return 0;
}

int x11_button(int button, int down) {
    if (!dpy) return -1;
    XTestFakeButtonEvent(dpy, (unsigned int)button, down ? True : False, CurrentTime);
    XFlush(dpy);
    return 0;
}

int x11_keysym(int keysym, int down) {
    if (!dpy) return -1;
    KeyCode code = XKeysymToKeycode(dpy, (KeySym)keysym);
    if (code == 0) return -1;
    XTestFakeKeyEvent(dpy, code, down ? True : False, CurrentTime);
    XFlush(dpy);
    return 0;
}

// Wheel buttons: 4 is up, 5 is down. One call is one detent.
int x11_wheel(int direction) {
    if (!dpy) return -1;
    int button = direction < 0 ? 4 : 5;
    XTestFakeButtonEvent(dpy, (unsigned int)button, True, CurrentTime);
    XTestFakeButtonEvent(dpy, (unsigned int)button, False, CurrentTime);
    XFlush(dpy);
    return 0;
}

int x11_pointer_x(void) {
    if (!dpy) return 0;
    Window root, child;
    int rx, ry, wx, wy;
    unsigned int mask;
    if (!XQueryPointer(dpy, DefaultRootWindow(dpy), &root, &child, &rx, &ry, &wx, &wy, &mask)) return 0;
    return rx;
}

int x11_pointer_y(void) {
    if (!dpy) return 0;
    Window root, child;
    int rx, ry, wx, wy;
    unsigned int mask;
    if (!XQueryPointer(dpy, DefaultRootWindow(dpy), &root, &child, &rx, &ry, &wx, &wy, &mask)) return 0;
    return ry;
}

int x11_button_down(void) {
    if (!dpy) return 0;
    Window root, child;
    int rx, ry, wx, wy;
    unsigned int mask;
    if (!XQueryPointer(dpy, DefaultRootWindow(dpy), &root, &child, &rx, &ry, &wx, &wy, &mask)) return 0;
    return (mask & Button1Mask) ? 1 : 0;
}
