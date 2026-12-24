#!/bin/sh
# SPDX-License-Identifier: MIT
# Install the Blood 0.0.22 toolchain (linux-x86_64 or linux-arm64) into $1.
set -eu
ROOT=${1:-"$HOME/.blood"}
VER=${BLOOD_VERSION:-0.0.22}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
curl -fsSL "https://github.com/anomalyco/blood/raw/v${VER}/tools/install/install.sh" -o "$TMP/install.sh"
sh "$TMP/install.sh" --version "$VER" --root "$ROOT"
echo "$ROOT/bin"
