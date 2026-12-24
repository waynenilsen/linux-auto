# linux-auto

`linux-auto` is a Linux reimplementation of the phone side of Android Auto, written in [Blood](https://github.com/anomalyco/blood). A car head unit, or a desktop head-unit simulator, sees this machine as the phone. The negotiated display is a second monitor running XFCE. The car surface is touch-only: taps, holds, drags, and scrolls are injected into that monitor. The laptop keyboard stays on the primary display. This program does not start an on-screen keyboard.

The protocol follows the phone role in [AARE](https://github.com/prototux/AARE): version negotiation, TLS 1.2 inside `ENCAPSULATED_SSL`, service discovery, H.264 video, touch input, sensors, and PCM audio.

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
blood build -o linux-auto
make lib          # liblinux_auto.so, liblinux_auto.a, C ABI header
make test-ffi     # C (and Rust, if rustc is present) embedder tests
```

Blood 0.0.21 is pre-alpha. Its TLS stack speaks TLS 1.3 and has no client certificates. Android Auto needs TLS 1.2 mutual TLS in memory buffers, so this project uses a small OpenSSL shim (`native/aap_tls.c`) for the handshake and for per-frame encrypt and decrypt. That shim is unaudited, the same caveat Blood already gives for its own TLS.

## Linux packages

Debian or Ubuntu:

```sh
sudo apt-get install -y \
  build-essential clang pkg-config \
  libssl-dev libx11-dev libxtst-dev libbluetooth-dev \
  xvfb xfce4 xfce4-terminal xfwm4 xfce4-panel xfdesktop4 \
  ffmpeg openssl \
  pulseaudio-utils
```

Optional, for a real car or a wireless proof on hardware:

```sh
sudo apt-get install -y bluez network-manager
```

Runtime tools used by the daemon: `Xvfb`, `xfce4-panel`, `xfwm4`, `xfdesktop`, `xfce4-terminal`, `xfconf-query`, `dbus-daemon`, `ffmpeg` with libx264, `openssl`, and `parec` when PulseAudio or PipeWire-Pulse is running. If no audio server is available, the phone sends PCM silence so the head unit's audio sink stays open.

## Desktop head unit

The phone listens on TCP 5277, which is what `aare-headunit` and the Desktop Head Unit expect.

```sh
./linux-auto listen --port 5277
```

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

Self-signed certificates are generated under `/tmp/linux-auto-certs` on first run. Real cars usually require the Google Automotive Link phone certificate. Pass that identity with `--cert` and `--key`. A self-signed certificate is enough for the built-in simulator and for many desktop head units. See AARE's certificate notes for cars that reject anything else.

`--no-display` skips XFCE and encodes a generated H.264 pattern instead. Use it when you only want the protocol.

## Touch display

After the head unit opens the video channel, `linux-auto` starts `Xvfb` at the negotiated width, height, and DPI, then starts a touch-oriented XFCE session on that display:

- GTK touchscreen mode
- 14 pt UI font and a 56 px panel
- larger panel icons
- window manager title font sized for a finger

Touch coordinates from the head unit are mapped onto the monitor. A short press is a tap. A press that stays inside the slop past 450 ms is a hold. A mostly horizontal move is a drag with the button held. A mostly vertical move becomes wheel scrolling. Rotary events from the head unit also become wheel steps. Hardware keys such as Back and Home are mapped to X11 keysyms. No on-screen keyboard is launched.

The physical keyboard remains on the laptop's own display.

## Wired USB

Wired Android Auto is the first transport. The car is the USB host. This machine must be a USB peripheral: `/sys/class/udc` must list a device controller, and the USB-C port must support peripheral mode. Many laptops are host-only.

```sh
./linux-auto usb-status
./linux-auto usb
```

`usb` tries `/dev/usb_accessory` first, then builds a configfs FunctionFS gadget:

- vendor `0x18d1`, product `0x2d00`
- manufacturer `Android`, product `Android Auto`
- AOA requests 51 (`GET_PROTOCOL`), 52 (`SEND_STRING`), 53 (`ACCESSORY_START`)
- bulk reads of at least 16 KiB
- one AAP frame per bulk write

The process needs permission to write configfs and to bind the UDC, typically root. Load `libcomposite` and `usb_f_fs` if the kernel ships them as modules.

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

The loopback starts the phone and the built-in head-unit simulator on a local TCP connection, completes version negotiation, TLS, and service discovery, streams H.264, and delivers a touch. `demo` also writes:

- `01-xfce-second-monitor.png` — XFCE on the virtual monitor
- `02-h264-decoded.png` — a frame decoded from the AAP video channel
- `03-touch-before.png` and `04-touch-after.png` — the Applications menu before and after a simulated touch

## Embedding via C / C++ / Rust FFI

`linux-auto` builds as a C ABI library. C, C++, and Rust (`extern "C"` / bindgen) programs can drive AAP framing, TLS, a phone session, and a head-unit simulator without the CLI.

```sh
make lib
```

That writes:

- `include/linux_auto.h` — C99/C11 header (`extern "C"`, opaque handles, `la_error_t`)
- `lib/liblinux_auto.so` — shared library
- `lib/liblinux_auto.a` — static archive (link OpenSSL, X11, and Bluetooth yourself; see pkg-config)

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

A session is a feed-bytes / take-out state machine. Plug in TCP, USB AOA, RFCOMM, or your own transport, or bind a non-blocking fd with `la_session_set_fd` and call `la_session_step`. Custom frontends register `on_video_config`, `on_touch_event`, and `on_state_change`, and push encoded video with `la_session_push_h264_frame`.

C:

```c
#include "linux_auto.h"

la_config_t *cfg = la_config_default();
la_session_t *s = la_session_create(cfg);
la_session_feed_bytes(s, incoming, incoming_len);
la_buffer_t out = {0};
la_session_take_out(s, &out);
la_session_push_h264_frame(s, ts_us, nal, nal_len);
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
```

Covered paths: AAP framing and fragmentation, protobuf discovery and touch reports, TLS handshake with the mock head unit, service discovery and channel open, touch-to-monitor mapping, gesture classification, WPP frames, wired one-frame loopback, wireless bootstrap, TCP H.264 loopback, and the XFCE capture plus touch path.

## Known limitations

- Blood TLS cannot carry the AAP handshake. OpenSSL provides TLS 1.2. Treat that shim as experimental.
- A real car may reject a self-signed phone certificate.
- This VM cannot exercise USB gadget mode, Bluetooth, or Wi-Fi. Those transports are implemented and the userspace proofs pass here.
- Audio capture needs a running PulseAudio or PipeWire-Pulse server. Otherwise the phone sends silence.
- The virtual monitor is a separate X display. It is not added as an output of the laptop's existing X session.
- Sensor support answers night-mode and driving-status requests. It does not read a real GPS.
