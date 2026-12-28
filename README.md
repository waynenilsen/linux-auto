# linux-auto

`linux-auto` is a Linux reimplementation of the phone side of Android Auto, written in [Blood](https://github.com/anomalyco/blood). A car head unit, or a desktop head-unit simulator, sees this machine as the phone. The negotiated display is a dedicated second screen: a headless Wayland session by default when a wlroots compositor is installed, or Xvfb plus XFCE. The car surface is touch-only: taps, holds, drags, and scrolls are injected into that screen. The laptop keyboard stays on the primary display. This program does not start an on-screen keyboard. It does not steal windows from the laptop's existing desktop.

The protocol code is derived from the phone role in [AARE](https://github.com/prototux/AARE) and its [aasdk](https://github.com/opencardev/aasdk) message definitions, both GPL-3.0-or-later, and so is linux-auto (see [License](#license)). It covers version negotiation, TLS 1.2 inside `ENCAPSULATED_SSL`, service discovery, H.264 video, touch input, sensors, Audio Focus, and PCM or AAC-LC audio.

## Blood

```sh
curl -fsSLO https://github.com/anomalyco/blood/raw/HEAD/tools/install/install.sh
sh install.sh
export PATH="$HOME/.blood/bin:$PATH"
```

From this directory:

```sh
blood check
blood test
blood build linux_auto.cli.main -o linux-auto
make lib          # liblinux_auto.so, liblinux_auto.a, C ABI header
make test-ffi     # C (and Rust, if rustc is present) embedder tests
make test-blood-lib   # workspace Path consumer in examples/blood_lib
make test-ui      # GTK-free companion / car-shell controller tests
```

## Omamobile companion and car viewport

Everyday use on a Linux phone is **Linux Auto** (`linux-auto-ui`): GTK4 +
libadwaita, touch-first, 48px+ targets, adaptive from ~360px portrait to
landscape. Connect / Disconnect is the hero action. Wired USB-C and
Wireless share a Bluetooth car picker. Certificates import through a
sheet, not a terminal. A dedicated **car viewport shell**
(`linux-auto-car-shell`) fills the headless Wayland output the daemon
starts for the head unit — left rail, glanceable 800×480 / 1280×720
dashboard, MPRIS transport. It runs in your own session (same D-Bus, settings
and data), so Phone's `omaphone --car` is a second window of the running app
and not a second copy; Messages does the same with `omamessages --car`; Maps
uses `gnome-maps --new-window`.
Disconnect sends `close-car-window`. A Hyprland Lua snippet keeps car windows
off the phone screen if an app opens them there.

```sh
linux-auto-ui
linux-auto-car-shell --width 800 --height 480 --demo
linux-auto-ui --print-car-env --width 1280 --height 720
```

Arch packaging lives in `pkgbuild/PKGBUILD` (`aarch64` and `x86_64`).
The drop-in for `omamobile/omamobile` is `contrib/omamobile/`
(copy to `packages/linux-auto/` after tagging `vX.Y.Z`). Blood 0.0.22
publishes `linux-arm64` compiler archives; the UI is Python + PyGObject.
See [docs/omamobile.md](docs/omamobile.md).

This repository is a Blood workspace. The root package `linux_auto` is the library other Blood programs import. The CLI (`cli/`) and C ABI (`cabi/`) are workspace members, so a Git consumer typechecks the library without compiling the program's `provide` or approving `@export` callbacks. `make cli` and `blood build linux_auto.cli.main -o linux-auto` still produce the `linux-auto` binary.

Blood 0.0.22 is pre-alpha. Its TLS stack speaks TLS 1.3 and has no client certificates. Android Auto needs TLS 1.2 mutual TLS in memory buffers, so this project uses a small OpenSSL shim (`native/aap_tls.c`) for the handshake and for per-frame encrypt and decrypt. That shim is unaudited, the same caveat Blood already gives for its own TLS.

## Using from Blood

A Blood program can depend on this repository as a Git package. After `v0.1.0` is tagged on `main`, this is the compiler-verified `Dep` (Blood 0.0.22):

```blood
Dep {
    name: "linux_auto"
    source: .Git {
        url: "https://github.com/waynenilsen/linux-auto.git"
        tag: "v0.1.0"
    }
    allow_ffi: true
    caps: [.Clock, .Db, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio, .Tty]
}
```

Then run `blood pkg lock`. No `allow_callbacks` and no `grants` are required: `proto` is transitive and needs no host capabilities. `allow_ffi` is required because the library links OpenSSL (TLS 1.2), X11, Wayland, and Bluetooth C.

Call sites that use TLS, certificates, or a phone session must provide the OpenSSL shim:

```blood
pub fn main() -> u8 {
    provide { std.sys.Host, linux_auto.tls.Native } {
        let plain = linux_auto.frame.plaintext(linux_auto.ids.VERSION_REQUEST, [0, 1, 0, 6])
        let wire = linux_auto.frame.encode_plain(0, false, false, plain.view_of())
        let touch = linux_auto.proto_aap.encode_touch(100, 200, 0)
        let choice = linux_auto.audio.parse("none")
        let id = linux_auto.certs.generate("/tmp/linux-auto-certs", "app")?
        let report = linux_auto.certs.inspect(id.cert_pem.view_of(), id.key_pem.view_of(), [])?
        let phone = linux_auto.session.Phone.open(id.cert_pem.view_of(), id.key_pem.view_of())?
        linux_auto.session.Phone.close(phone)
        0
    }
}
```

A `.Path` dependency only works for a workspace member. This repo's `examples/blood_lib/` is that layout (`source: .Path { path: "../.." }`). Run it with `make test-blood-lib` or `blood build linux_auto.example.main`. The C ABI is a separate member (`linux_auto.cabi`); Blood programs should depend on `linux_auto`, not the C ABI.

## Linux packages

Debian or Ubuntu:

```sh
sudo apt-get install -y \
  build-essential clang pkg-config \
  libssl-dev libx11-dev libxtst-dev libbluetooth-dev \
  libwayland-dev libxkbcommon-dev wayland-protocols \
  xvfb xfce4 xfce4-terminal xfwm4 xfce4-panel xfdesktop4 \
  labwc wlr-randr grim wf-recorder \
  ffmpeg openssl \
  pulseaudio-utils pipewire-bin pipewire-pulse
```

`labwc` is the preferred headless compositor. `sway` is a working fallback (`sudo apt-get install -y sway`). `grim` takes stills; `wf-recorder` is the fast H.264 path. If `wf-recorder` is missing, `linux-auto` captures with native `wlr-screencopy` and encodes through `ffmpeg`.

Optional, for a real car or a wireless proof on hardware:

```sh
sudo apt-get install -y bluez network-manager
```

Runtime tools used by the daemon: `labwc` or `sway` plus `wlr-randr`/`grim`/`wf-recorder` for Wayland; `Xvfb`, `xfce4-panel`, `xfwm4`, `xfdesktop`, `xfce4-terminal`, `xfconf-query` for X11; `dbus-daemon`, `ffmpeg` with libx264 (and AAC-LC when `--audio-codec auto|aac`), `openssl`; and for desktop audio capture `pw-cat`/`pw-cli` (PipeWire) or `pactl`/`parec` (PulseAudio / PipeWire-Pulse). If no audio server is reachable, or you pass `--audio none`, the phone sends paced silence so the head unit's audio sink stays open.

## Desktop head unit

`listen` serves TCP 5277, which is what `aare-headunit` and the Desktop Head Unit expect. It binds `127.0.0.1`, so only programs on this machine can connect.

```sh
./linux-auto listen --port 5277
./linux-auto listen --port 5277 --backend wayland
./linux-auto listen --port 5277 --backend x11
./linux-auto listen --port 5277 --audio auto --audio-codec auto
```

`--backend auto` (the default) starts a dedicated headless Wayland session when `labwc` or `sway` is installed, otherwise Xvfb. `--backend wayland` requires a compositor. `--backend x11` keeps the original XFCE path. `--no-display` skips both and encodes a generated H.264 pattern.

On another terminal, point a head-unit simulator at the phone:

```sh
# AARE desktop head unit
aare-headunit --host 127.0.0.1 --port 5277

# or this repo's simulator
./linux-auto hu-sim --host 127.0.0.1 --port 5277
```

ADB forwarding, when the head unit talks to a device that already has the port:

```sh
adb forward tcp:5277 tcp:5277
```

### Listening on a network

Whoever connects sees the car screen and can send touches to it. `listen` therefore refuses any address outside `127.0.0.0/8` unless you also say which head unit may connect:

```sh
linux-auto listen --bind 192.168.1.20 --peer-ca head-unit.pem
```

`--peer-ca` takes a PEM file with the head unit's own certificate, or the CA that signed it. The TLS handshake must prove that identity before any video, audio or touch is exchanged, and plaintext messages are dropped after it. A head unit that fails the check is disconnected and `listen` keeps waiting. `--peer-ca` also works with `usb` and `wireless`. Without it those accept any head unit, because the cable or the paired Bluetooth radio picks the car.

To try it with the simulator, which keeps its certificate in `--cert-dir`:

```sh
linux-auto hu-sim --cert-dir /tmp/sim              # creates /tmp/sim/hu/phone-cert.pem
linux-auto listen --bind 0.0.0.0 --peer-ca /tmp/sim/hu/phone-cert.pem
linux-auto hu-sim --host 192.168.1.20 --cert-dir /tmp/sim
```

## Certificates

Desktop head units, DHU, and the built-in simulator work with the default **self-signed** identity, generated under `/tmp/linux-auto-certs` on first run. Some production car head units refuse it and require a certificate they already trust. linux-auto does not ship, download, or recover one: you supply the certificate and private key, and you are responsible for having the right to use them.

Certificate management is **opt-in**. Session commands (`listen`, `usb`, `wireless`, `connect`, `loopback`) keep using the self-signed identity unless you pass `--cert-mode custom` or explicit `--cert` / `--key` paths.

Install a production identity into the per-user store (`$XDG_CONFIG_HOME/linux-auto/certs`, or `~/.config/linux-auto/certs`):

```sh
linux-auto cert import --cert phone-cert.pem --key phone-key.pem [--ca ca-bundle.pem]
linux-auto cert status
linux-auto cert clear
```

`import` parses the PEM files, checks that the private key matches the certificate, reads subject / issuer / notBefore / notAfter, and refuses an expired certificate unless you pass `--allow-expired-cert` (some head units do not enforce expiry). It writes the files atomically and sets the private key to mode `0600`. `status` prints the active mode, paths, subject, issuer, dates, days remaining, and key-match, and warns when the certificate expires within 14 days. `clear` removes the imported files and falls back to self-signed mode.

Present the imported identity to a car:

```sh
linux-auto listen --cert-mode custom
```

Or pass a one-off identity without installing it:

```sh
linux-auto listen --cert phone-cert.pem --key phone-key.pem [--ca ca-bundle.pem]
```

`--allow-expired-cert` is also accepted on session commands. If a head unit refuses the phone certificate (`bad_certificate`, `unknown_ca`, or AAP `AUTH_COMPLETE` status `-3`) or the system clock disagrees with the certificate (`certificate_expired` / `not_yet_valid`), the session prints a hint pointing at `linux-auto cert status` and `linux-auto cert import`.

## Wayland car display

The Wayland backend is a separate compositor, not an extra output on the desktop's. It is meant for modern Wayland-only machines (GNOME, KDE Plasma, Hyprland, Sway, Ubuntu's default session) where X11 capture would fail.

After the head unit opens the video channel:

1. `linux-auto` starts `labwc` with a runtime directory of its own with `WLR_BACKENDS=headless` (or `sway` with a generated config).
2. `wlr-randr` sets `HEADLESS-1` to the negotiated width, height, and fractional scale (`dpi / 160`, so 160→1.0, 240→1.5, 320→2.0).
3. A touch-friendly `car-ui` client fills that output: large Apps control, 56 px bar, no on-screen keyboard.
4. `wf-recorder` or native `wlr-screencopy` captures the physical framebuffer as H.264 Annex B with SPS/PPS on keyframes.
5. Incoming AAP touch is injected with `wlr-virtual-pointer` using absolute motion over the video extent, so fractional scale stays correct. Extra contacts become extra virtual pointers. Hardware keys use `virtual-keyboard`. Rotary events become wheel axis steps.

Apps launched on that screen run in your session: same D-Bus, settings and data, with `WAYLAND_DISPLAY` set to the car compositor. This separates the display, and is not a sandbox.

## X11 car display

`--backend x11` starts `Xvfb` at the negotiated width, height, and DPI, then a touch-oriented XFCE session:

- GTK touchscreen mode
- 14 pt UI font and a 56 px panel
- larger panel icons
- window manager title font sized for a finger

Touch coordinates from the head unit are mapped onto the monitor. A short press is a tap. A press that stays inside the slop past 450 ms is a hold. A mostly horizontal move is a drag with the button held. A mostly vertical move becomes wheel scrolling. Rotary events from the head unit also become wheel steps. Hardware keys such as Back and Home are mapped to X11 keysyms. No on-screen keyboard is launched.

The physical keyboard remains on the laptop's own display.

## Audio

Desktop playback is captured from a dedicated virtual sink named **Linux Auto** (`linux_auto_sink`), never from the laptop microphone. Head-unit apps can be pointed at that sink so sound does not blast out of the laptop speakers.

`--audio` (default `auto`):

| Value | Behavior |
| --- | --- |
| `auto` | PipeWire if `pw-cli` / `pw-cat` / `wpctl` / the `pipewire-0` socket is present, else PulseAudio, else silence |
| `pipewire` | Create the Linux Auto null sink (via `pactl load-module module-null-sink` on pipewire-pulse, or `pw-cli create-node adapter`) and record its **monitor** with `pw-cat --record --target linux_auto_sink.monitor` (then `pw-record`, then `parec --device=linux_auto_sink.monitor`) |
| `pulse` | Same null sink through `pactl`, capture with `parec --device=linux_auto_sink.monitor` |
| `none` | Do not talk to an audio server; send paced s16le silence at the negotiated rate and channels |

The virtual sink is unloaded on exit. Capture sample rate and channel count follow the head unit's advertised `AudioConfiguration` (typically 48 kHz stereo for media, 16 kHz mono for guidance).

`--audio-codec` (default `auto`):

| Value | Behavior |
| --- | --- |
| `auto` | Prefer AAC-LC when the head unit advertises `MEDIA_CODEC_AUDIO_AAC_LC` and `ffmpeg` can encode AAC-LC; otherwise PCM |
| `pcm` | Stream raw s16le PCM |
| `aac` | Negotiate AAC-LC, send `MEDIA_CODEC_CONFIG` with AudioSpecificConfig, encode PCM to raw AAC-LC frames; fall back to PCM if the head unit only offers PCM or ffmpeg is missing |

Audio Focus is requested on the control channel (`AUDIO_FOCUS_REQUEST` 0x0012, `AUDIO_FOCUS_NOTIFICATION` 0x0013). Media playback asks for `AUDIO_FOCUS_GAIN` and releases on stop. A `LOSS` / `LOSS_TRANSIENT` notification mutes the stream to silence until `GAIN` returns. The built-in `hu-sim` advertises PCM and AAC-LC configs and answers focus requests.

## Wired USB

Wired Android Auto is the first transport. The car is the USB host. This machine must be a USB peripheral: `/sys/class/udc` must list a device controller, and the USB-C port must support peripheral mode. Many laptops are host-only.

```sh
./linux-auto usb-status
./linux-auto usb
sudo ./linux-auto usb --mode gadget
```

`usb` opens `/dev/usb_accessory`, for kernels that provide it, and touches nothing else. Without that device it exits with status 69.

`usb --mode gadget` instead builds a configfs FunctionFS gadget:

- vendor `0x18d1`, product `0x2d00`
- manufacturer `Android`, product `Android Auto`
- AOA requests 51 (`GET_PROTOCOL`), 52 (`SEND_STRING`), 53 (`ACCESSORY_START`)
- bulk reads of at least 16 KiB
- one AAP frame per bulk write

That needs root, a free UDC, and `libcomposite` and `usb_f_fs` if the kernel ships them as modules. It is refused while any other gadget exists in configfs, because a UDC carries only one: on Omamobile that is the SSH and recovery link. See [docs/omamobile.md](docs/omamobile.md).

This development VM has no UDC and no `/dev/usb_accessory`. The gadget path is implemented; hardware bring-up has to happen on a machine with a peripheral-mode controller. The same framing rule is covered without USB by:

```sh
./linux-auto wired-proof
```

That test writes one AAP frame at a time across a local stream pair, which is the write rule USB uses.

## Wireless

Wireless Android Auto starts on Bluetooth RFCOMM UUID `4de17a00-52cb-11e6-bdf4-0800200c9a66`. The phone is the RFCOMM client. After the WPP handshake it joins the head unit's Wi-Fi with `nmcli`, then opens TCP to the address and port from the start request.

```sh
./linux-auto wireless --bt AA:BB:CC:DD:EE:FF --channel 1
```

The head unit advertises the RFCOMM service. This machine connects; it does not need to publish SDP.

A proof that does not need a car radio runs the same WPP frames over TCP, then the AAP loopback:

```sh
./linux-auto wireless-proof
```

## Loopback and screenshots

```sh
./linux-auto loopback --shots /tmp/linux-auto-shots
./linux-auto demo --shots /opt/cursor/artifacts
```

The loopback starts the phone and the built-in head-unit simulator on a local TCP connection, completes version negotiation, TLS, and service discovery, streams H.264, and delivers a touch. `demo` prefers Wayland when a compositor is installed and writes:

- `01-wayland-car-display.png` — the dedicated Wayland car display at the negotiated size
- `02-wayland-h264-decoded.png` — a frame decoded from the AAP video channel
- `03-wayland-touch-before.png` and `04-wayland-touch-after.png` — the Apps control before and after a simulated touch

`--backend x11` instead writes `01-xfce-second-monitor.png`, `02-h264-decoded.png`, `03-touch-before.png`, and `04-touch-after.png`.

## Embedding via C / C++ / Rust FFI

`linux-auto` builds as a C ABI library. C, C++, and Rust (`extern "C"` / bindgen) programs can drive AAP framing, TLS, a phone session, and a head-unit simulator without the CLI.

```sh
make lib
```

That writes:

- `include/linux_auto.h` — C99/C11 header (`extern "C"`, opaque handles, `la_error_t`)
- `lib/liblinux_auto.so` — shared library
- `lib/liblinux_auto.a` — static archive (link OpenSSL, X11, Wayland, and Bluetooth yourself; see pkg-config)

```sh
cc -std=c11 -Iinclude examples/ffi_c/main.c -Llib -llinux_auto -o /tmp/la-c
LD_LIBRARY_PATH=$PWD/lib /tmp/la-c

# pkg-config (after `make install PREFIX=/usr/local`)
cc -std=c11 examples/ffi_c/main.c $(pkg-config --cflags --libs linux-auto) -o /tmp/la-c
```

Install layout:

```sh
make install PREFIX=/usr/local
pkg-config --cflags --libs linux-auto
pkg-config --static --libs linux-auto
```

Opaque handles (`la_config_t *`, `la_session_t *`, `la_hu_t *`, `la_tls_t *`, `la_codec_t *`) are owned by the caller. Destroy them with the matching `la_*_destroy` / `la_tls_close`. Heap buffers returned in `la_buffer_t` are freed with `la_free_buffer`. Errors are integer codes; `la_last_error()` is thread-local and `la_error_string(code)` is a static string — do not parse it.

A session is a feed-bytes / take-out state machine. Plug in TCP, USB AOA, RFCOMM, or your own transport, or bind a non-blocking fd with `la_session_set_fd` and call `la_session_step`. Custom frontends register `on_video_config`, `on_audio_config`, `on_audio_focus`, `on_touch_event`, and `on_state_change`; push encoded video with `la_session_push_h264_frame`; push PCM with `la_session_push_audio` (encoded to the negotiated codec) or a ready access unit with `la_session_push_audio_frame`; and request focus with `la_session_request_audio_focus`. Config setters `la_config_set_audio_backend` and `la_config_set_audio_codec` match the CLI flags.

C:

```c
#include "linux_auto.h"

la_config_t *cfg = la_config_default();
la_session_t *s = la_session_create(cfg);
la_session_feed_bytes(s, incoming, incoming_len);
la_buffer_t out = {0};
la_session_take_out(s, &out);
la_session_push_h264_frame(s, ts_us, nal, nal_len);
la_session_push_audio_frame(s, ts_us, pcm, pcm_len);
la_session_request_audio_focus(s, LA_AUDIO_FOCUS_GAIN);
la_free_buffer(&out);
la_session_destroy(s);
la_config_destroy(cfg);
```

C, C++, and Rust examples live in `examples/ffi_c/`, `examples/ffi_cpp/`, and `examples/ffi_rust/`.

Rust (`examples/ffi_rust/main.rs`):

```rust
#[link(name = "linux_auto")]
extern "C" {
    fn la_version() -> *const std::ffi::c_char;
    fn la_session_create(cfg: *const la_config_t) -> *mut la_session_t;
    fn la_session_push_h264_frame(
        s: *mut la_session_t,
        ts_us: u64,
        nal: *const u8,
        nal_len: usize,
    ) -> i32;
}
```

A session handle is not safe for concurrent use. Distinct handles may run on different threads. Threads you create yourself should call `la_thread_enter` / `la_thread_leave`. See `include/linux_auto.h` for the full contract.

## Tests

```sh
blood test --timeout 90
make test-ffi
make test-blood-lib
make test-ui
```

Covered paths: AAP framing and fragmentation, protobuf discovery and touch reports, TLS handshake with the mock head unit, service discovery and channel open (including PCM and AAC-LC audio configs, AudioSpecificConfig, and Audio Focus request/notification), touch-to-monitor mapping, Wayland DPI/scale mapping, backend selection (`auto`/`wayland`/`x11`), audio backend selection (`auto`/`pipewire`/`pulse`/`none`) and monitor-sink capture args that never pin the default mic, gesture classification, WPP frames, wired one-frame loopback, wireless bootstrap, TCP H.264 loopback, the XFCE capture plus touch path, the headless Wayland session plus H.264 plus touch path, runtime certificate import/status/clear (including mismatched keys, corrupted PEM, expired certs, `0600` key permissions, and an AAP mutual-TLS loopback with an imported identity), and the C ABI (`make lib` / `make test-ffi`, shared and static) for C, C++, and Rust embedders including `on_audio_config`, `la_session_push_audio_frame`, and `la_session_request_audio_focus`.

## Known limitations

- Blood TLS cannot carry the AAP handshake. OpenSSL provides TLS 1.2. Treat that shim as experimental.
- A real car may reject a self-signed phone certificate. Import a production identity with `linux-auto cert import` and pass `--cert-mode custom`.
- This VM cannot exercise USB gadget mode, Bluetooth, or Wi-Fi. Those transports are implemented and the userspace proofs pass here.
- Audio capture needs PipeWire (`pw-cat` / `pw-cli`) or PulseAudio / PipeWire-Pulse (`pactl` / `parec`). Otherwise, or with `--audio none`, the phone sends paced silence. AAC-LC encoding uses `ffmpeg`; without it the phone falls back to PCM.
- The car display is a dedicated session (headless Wayland or a separate X display). It is not added as an output of the laptop's existing desktop, and windows cannot be dragged from the laptop onto the car screen.
- Wayland capture needs a wlroots compositor. GNOME/KDE are not used as the car display; they stay on the laptop.
- Sensor support answers night-mode and driving-status requests. It does not read a real GPS.

## License

GPL-3.0-or-later, see [LICENSE](LICENSE). The UI, tests for it, and packaging files are MIT, and the Wayland protocol files keep their own MIT-style notices, as each file says. A program that links `liblinux_auto` or imports the Blood package must be distributed under GPL-compatible terms.

[docs/provenance.md](docs/provenance.md) lists where the protocol code comes from, file by file. Releases up to v0.2.0 were labelled MIT by mistake.
