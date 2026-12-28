# Provenance and licensing

linux-auto as a whole is **GPL-3.0-or-later** (see [LICENSE](../LICENSE)).

Releases up to and including v0.2.0 were labelled MIT. That label was wrong:
their protocol code was written from GPL-3.0-or-later sources, and they
contained a port of AARE's GPL-3.0-or-later `extract_key.py`. The port has
been removed. The protocol code stays, under the licence it needs.

## This is not a clean-room implementation

The protocol code was written with
[AARE](https://github.com/prototux/AARE) (GPL-3.0-or-later) at hand, not from
a specification written by somebody else. Names, values, grouping and state
order match it closely enough that we treat the files below as derived works.

| File | Derived from |
| --- | --- |
| `ids.blood` | AARE `aap/.../MessageIds.kt`; the enum values are those of the `aap_protobuf` definitions |
| `proto_aap.blood` | Message layouts and field numbers of the `aap_protobuf` definitions, encoded and decoded by hand here (no `.proto` file and no generated code is included) |
| `frame.blood` | AARE `aap/.../Frame.kt`, `FrameIo.kt` |
| `session.blood` | AARE `aap/.../AapSession.kt` (states, message order, version answer) |
| `headunit.blood` | The head-unit side of the same messages, as in AARE's `headunit/` |
| `wpp.blood`, `wireless.blood` | AARE `aap/.../wireless/Wpp.kt`, `WirelessBootstrap.kt`, and the `aap_protobuf/aaw` definitions |
| `include/linux_auto.h`, `cabi/*.blood` | Our API; its constants repeat `ids.blood` |

`aap_protobuf` comes from [aasdk](https://github.com/opencardev/aasdk),
Copyright (C) 2018 f1x.studio (Michal Szwaj) and the OpenCarDev community,
GPL-3.0-or-later. AARE's copy carries that notice in
`aap/src/main/proto/NOTICE.md`. The comparison was made against AARE commit
`9a82bb056faf87413f98d423982bdc592669ccd6`.

## Google's Android Auto app

No code, certificate, key or other file from Google's app is in this
repository, and nothing here reads or processes that app.

Some protocol facts reached us through AARE, whose research notes
(`docs/research/gearhead-notes.md`) say they come from static analysis of
that app. Two values used here are described there: the 16128-byte frame
limit (`frame.blood`) and answering 1.7 to any version up to 1.7
(`ids.blood`). They are used as facts about the wire format.

## Everything else

| Files | Origin | Licence |
| --- | --- | --- |
| Other `.blood` files, `native/*.c`, `native/usb_defs.h`, `examples/`, `tests/ffi/` | Written for this project. `usb_aoa.c` follows the public Android Open Accessory documentation and the kernel's FunctionFS interface; `usb_defs.h` restates the kernel's structure layouts | GPL-3.0-or-later |
| `ui/`, `tests/ui/`, `pkgbuild/`, `contrib/`, `tools/` | Written for this project; marked MIT in each file | MIT ([LICENSES/MIT.txt](../LICENSES/MIT.txt)) |
| `native/protocols/*.xml` and the C files `wayland-scanner` generates from them | wayland-protocols, wlroots, Purism; notices kept in each file | MIT-style, as each file says |

Build and link dependencies: Blood's standard library and `proto` package,
OpenSSL 3 (Apache-2.0), libX11, libXtst, libwayland-client and libxkbcommon
(MIT-style), and BlueZ's libbluetooth (GPL-2.0-or-later). All are compatible
with GPL-3.0-or-later. OpenSSL 1.1 is not.

A program that links `liblinux_auto`, or imports the Blood package, forms a
combined work under the GPL when it is distributed.
