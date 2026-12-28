# SPDX-License-Identifier: MIT

# Linux Auto on Omamobile

Omamobile runs Arch Linux ARM + Hyprland + Omarchy on mainline Linux
phones. Linux Auto is the phone side of Android Auto: this device looks
like a phone to the car. Everyday use is the GTK4/libadwaita companion
(`linux-auto-ui`). The car itself sees a dedicated landscape viewport
(`linux-auto-car-shell`) on a headless Wayland output.

## Zero-CLI phone flow

1. Open **Linux Auto** from the app grid.
2. Leave **Wired USB-C** selected, plug into the head unit, tap
   **Connect**. Or switch to **Wireless**, tap **Saved cars**, pick the
   radio, then Connect.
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

The phone compositor stays on the phone. The car display is a dedicated
headless output (`HEADLESS-1`). Source the helper so the companion is
sized for a handset **and** so `Phone (Car)` / `Messages (Car)` windows
from the one-process omaphone / omamessages apps pin to that car output
without moving the portrait phone windows:

```
source = /usr/share/linux-auto/hyprland-linux-auto.conf
```

To preview the car shell on the phone:

```sh
linux-auto-car-shell --width 800 --height 480 --demo
linux-auto-car-shell --width 1280 --height 720 --demo
```

## Auto-connect USB

Optional `systemd --user` unit `linux-auto.service` plus
`/usr/lib/udev/rules.d/99-linux-auto-aoa.rules`. Enable only if you want
a session without opening the companion:

```sh
systemctl --user enable --now linux-auto.service
```

The in-app **Auto-connect USB** switch is the everyday path.

## Arch package

In this repository: `pkgbuild/PKGBUILD` (checkout build, `aarch64` and
`x86_64`). For omamobile/omamobile, copy `contrib/omamobile/` to
`packages/linux-auto/` after tagging `vX.Y.Z`. Blood 0.0.22 ships
`linux-arm64` compiler archives; the UI does not compile Rust.
