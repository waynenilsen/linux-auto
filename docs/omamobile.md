# SPDX-License-Identifier: MIT

# Linux Auto on Omamobile

Omamobile runs Arch Linux ARM + Hyprland + Omarchy on mainline Linux
phones. Linux Auto is the phone side of Android Auto: this device looks
like a phone to the car. Everyday use is the GTK4/libadwaita companion
(`linux-auto-ui`). The car itself sees a dedicated landscape viewport
(`linux-auto-car-shell`) on a headless Wayland output.

## Zero-CLI phone flow

1. Open **Linux Auto** from the app grid.
2. Switch to **Wireless**, tap **Saved cars**, pick the radio, then
   **Connect**. **Wired USB-C** needs a kernel with `/dev/usb_accessory`
   (see "Wired USB and Omamobile's USB link").
3. If a factory radio refuses the session, open **Certificate** and
   import the PEM identity (never paste CLI errors into the car).
4. **Car workspace** picks Wayland vs X11, PipeWire vs Pulse, PCM vs AAC,
   plus Test Display and Route Audio to Car.

Live state on the home card: Idle, Waiting for USB, Connecting Wireless,
Connected — plus negotiated `width×height @ fps`, codec, and the
`linux_auto_sink` PipeWire route.

## Car viewport (800×480 and 1280×720)

When a head unit connects, `linux-auto` starts a second, headless Wayland
compositor (labwc or sway) for the car screen and launches
`linux-auto-car-shell` on it if that is on `PATH` (the native bitmap
`car_ui` remains the fallback).

Only the display is separate. The shell, and every app it starts, gets the
user's own `DBUS_SESSION_BUS_ADDRESS`, `XDG_RUNTIME_DIR` and XDG config,
data, state and cache directories, with `WAYLAND_DISPLAY` pointing at the
car compositor by absolute path. The compositor itself gets no session bus,
because labwc and sway would otherwise publish their display to the systemd
user manager and break the phone's desktop. A private bus is started only
when the user has none.

The shell is landscape, dark, and touch-only:

- Left rail, 64px+ targets: Home, Maps, Phone, Messages, Now Playing
  (MPRIS + car volume), Apps.
- Home dashboard: four glanceable cards (Maps, Now Playing, Phone,
  clock/status). No keyboard. No 8pt chrome.
- Phone / Messages / Maps follow the omamobile 2-window contract:
  - Phone: `omaphone --car`, else D-Bus `open-car-window` on
    `org.omamobile.Phone`, else `omaphone`. Window title: `Phone (Car)`.
  - Messages: `omamessages --car`, else D-Bus `open-car-window` on
    `org.omamobile.Messages`, else `omamessages`. Window title:
    `Messages (Car)`.
  - Maps: `gnome-maps --new-window`, else `gnome-maps`.
  - On disconnect, linux-auto sends `close-car-window` to both apps, waits
    for the reply, and only then stops the car compositor.
- GDK scale is set for the car output so Adwaita apps stay finger-sized
  at WVGA and 720p. Preview the env:

  ```sh
  linux-auto-ui --print-car-env --width 800 --height 480
  linux-auto-ui --print-car-env --width 1280 --height 720 --dpi 160
  ```

### Car windows: what the apps have to do

`omaphone --car` and `omamessages --car` reach the instance that is already
running, so contacts, messages and the phone agent are the real ones. For
the window to appear in the car, that instance must open it on the caller's
display. The versions in omaphone and omamessages PR #8 do not yet: they
open `Phone (Car)` on their own display, which is the phone. They need to:

1. Add `ApplicationFlags::SEND_ENVIRONMENT` next to `HANDLES_COMMAND_LINE`.
2. On `--car`, read `command_line.getenv("WAYLAND_DISPLAY")`, open it with
   `gdk::Display::open()`, call `window.set_display()` before presenting, and
   add the app's CSS provider to that display too.
3. On `close-car-window`, destroy the window **and** call
   `display.close()`. GTK exits the whole process when a display it still has
   open goes away, so a skipped close would take the phone window with it.

`tests/ui/fake_phone.py` is a minimal app that does this, and
`tests/ui/test_car_session.py` runs it on two compositors against the real
daemon: one process, one window on each, and the phone window survives the
disconnect.

Two limits follow from step 3. If the car compositor crashes, or
`linux-auto` is killed with SIGKILL, an app with an open car window exits.
And an app that was first started from the car screen ends with it.

The X11 fallback (`--backend x11`) runs XFCE on a private bus and profile and
does not use the car shell, so it has no second-window support.

## Hyprland

The phone's Hyprland stays on the phone, and the car screen is a compositor
of its own, so no rule is needed for apps that open their car window there.
Until omaphone and omamessages do ("Car windows" above), their `Phone (Car)`
and `Messages (Car)` windows open on the phone. This snippet moves them to a
workspace of their own, so they do not cover the phone.

Omamobile ships Hyprland 0.57, which reads Lua only. Add the line at the end
of `~/.config/hypr/looknfeel.lua`, after the line that loads Omamobile's
`phone.lua`, because later rules win:

```lua
dofile("/usr/share/linux-auto/hyprland-linux-auto.lua")
```

To preview the car shell on the phone:

```sh
linux-auto-car-shell --width 800 --height 480 --demo
linux-auto-car-shell --width 1280 --height 720 --demo
```

## Wired USB and Omamobile's USB link

A USB device controller (UDC) carries one gadget at a time. On Omamobile the
initramfs creates it as `/sys/kernel/config/usb_gadget/g1`, with NCM and ACM
functions, and it is how you SSH into the phone and how you recover it.
linux-auto leaves it alone:

- **Wireless** uses Bluetooth and Wi-Fi only. It is the mode that works on
  Omamobile today.
- **`linux-auto usb`** opens `/dev/usb_accessory` and nothing else. If the
  kernel has no such device it exits with status 69 and says so. It never
  falls through to configfs.
- **`linux-auto usb --mode gadget`** builds its own gadget. It is for a
  development machine with a free UDC, needs root, and is refused with status
  69 while any other gadget exists in configfs, bound or not. So on Omamobile
  it always refuses, also as root.

The Pixel 8 Pro kernel has no `usb_accessory` driver under `drivers/usb`, so
the device never appears there and the udev rule never matches. It also sends
only `change` events for the UDC, never `bind`, so a rule could not tell a
car being plugged in either. **Wired Android Auto does not work on that phone
yet.**

### How wired mode could coexist

Not implemented. It would have to add a function to the existing gadget, as
`omamobile-link-gadget` in `omamobile-install-link` does, and not replace it:

1. A root service owned by Omamobile, not this user service, adds one
   FunctionFS function to `g1` after NCM and ACM, passes its endpoints to the
   user session, and restores `g1` when it stops, also after a crash
   (`ExecStopPost=`).
2. Rebinding `g1` drops SSH for a moment, so it happens only when the user
   asks for a wired session, never on a plug event, and never while the
   install link is active.
3. Open question: Android Auto expects the accessory product ID (`18d1:2d00`)
   after the AOA handshake, and one gadget has one product ID. Whether head
   units accept the accessory function beside NCM and ACM needs testing in a
   car. If they do not, wired mode costs the SSH link for that session and
   needs a deadman that brings it back.

## Optional user service

`linux-auto.service` starts a wired session without the companion. Nothing
starts it unless you enable it. The udev rule only grants the logged-in user
access to `/dev/usb_accessory`:

```sh
systemctl --user enable --now linux-auto.service
```

Without `/dev/usb_accessory` systemd skips the unit (`ConditionPathExists=`).
If the device goes away later the daemon exits with status 69, which is not
restarted. Other failures are retried after 5 seconds, and after five starts
within a minute the unit stays stopped until you start it again.

## Arch package

In this repository: `pkgbuild/PKGBUILD` (checkout build, `aarch64` and
`x86_64`). For omamobile/omamobile, copy `contrib/omamobile/` to
`packages/linux-auto/` after tagging `vX.Y.Z`. Blood 0.0.22 ships
`linux-arm64` compiler archives; the UI does not compile Rust.
