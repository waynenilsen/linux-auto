# SPDX-License-Identifier: MIT

# linux-auto (Omamobile package)

Android Auto phone for Arch Linux ARM + Hyprland + Omarchy: a Blood
`linux-auto` daemon, `linux-auto-ui` (GTK4/libadwaita companion), and
`linux-auto-car-shell` (landscape car viewport). The full tree lives in
[waynenilsen/linux-auto](https://github.com/waynenilsen/linux-auto);
this directory is the drop-in for `omamobile/omamobile`
(`packages/linux-auto/`), matching `packages/omacam/`.

- **Licence:** the package is GPL-3.0-or-later as a whole (`COPYING`), with
  an MIT user interface. The protocol code is derived from
  [AARE](https://github.com/prototux/AARE) (compared at commit `9a82bb0`) and
  its [aasdk](https://github.com/opencardev/aasdk) message definitions, both
  GPL-3.0-or-later. `docs/provenance.md` in linux-auto lists it file by file.
- **A new release:** tag `vX.Y.Z` on linux-auto, set `pkgver` here, put
  the tarball sha256 in `sha256sums`
  (`curl -sL https://github.com/waynenilsen/linux-auto/archive/refs/tags/vX.Y.Z.tar.gz | sha256sum`),
  and run `tools/build-packages packages/linux-auto`.
- **Build time:** Blood 0.0.22 publishes `linux-x86_64` and
  `linux-arm64` compiler archives. The PKGBUILD lists them as sources with
  their sha256, and `prepare()` fetches the one Blood dependency at the commit
  and hash in `package.lock`; `build()` needs no network. The UI is Python + PyGObject, so
  qemu-user does not compile Rust or Node. `check()` runs the GTK-free
  controller tests.
- Pixel 7 Pro (`cheetah`, `aarch64`) is the reference device.
