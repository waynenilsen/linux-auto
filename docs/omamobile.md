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

When a head unit connects, `linux-auto` starts an isolated Wayland
session and launches `linux-auto-car-shell` if it is on `PATH` (the
native bitmap `car_ui` remains the fallback).

The shell is landscape, dark, and touch-only:

- Left rail, 64px+ targets: Home, Maps, Phone, Messages, Now Playing
  (MPRIS + car volume), Apps.
- Home dashboard: four glanceable cards (Maps, Now Playing, Phone,
  clock/status). No keyboard. No 8pt chrome.
- Phone / Messages / Maps follow the omamobile 2-window contract:
  - Phone: D-Bus `open-car-window` on `org.omamobile.Phone`, else
    `omaphone --car`, else `omaphone`. Window title: `Phone (Car)`.
  - Messages: D-Bus `open-car-window` on `org.omamobile.Messages`, else
    `omamessages --car`, else `omamessages`. Window title:
    `Messages (Car)`.
  - Maps: `gnome-maps --new-window`, else `gnome-maps`.
  - On disconnect, linux-auto sends `close-car-window` to both apps.
- GDK scale is set for the car output so Adwaita apps stay finger-sized
  at WVGA and 720p. Preview the env:

  ```sh
  linux-auto-ui --print-car-env --width 800 --height 480
  linux-auto-ui --print-car-env --width 1280 --height 720 --dpi 160
  ```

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
