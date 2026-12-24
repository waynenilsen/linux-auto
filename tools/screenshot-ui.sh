#!/bin/sh
# SPDX-License-Identifier: MIT
# Headless GTK4/libadwaita screenshots: phone 412x915 and car 800x480 / 1280x720.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
OUT=${1:-/opt/cursor/artifacts}
export PYTHONPATH="$ROOT/ui${PYTHONPATH:+:$PYTHONPATH}"
export GDK_BACKEND=${GDK_BACKEND:-x11}
export ADW_DISABLE_PORTAL=1
export GSK_RENDERER=${GSK_RENDERER:-cairo}
mkdir -p "$OUT"
UI="$ROOT/ui/linux-auto-ui"
SHELL="$ROOT/ui/linux-auto-car-shell"
chmod +x "$UI" "$SHELL"

run() {
  if command -v xvfb-run >/dev/null 2>&1; then
    xvfb-run -a -s "-screen 0 1400x1000x24" "$@"
  else
    "$@"
  fi
}

run python3 "$UI" --demo --screenshot main --size 412x915 --out "$OUT/linux-auto-phone-main.png"
run python3 "$UI" --demo --screenshot picker --size 412x915 --out "$OUT/linux-auto-phone-picker.png"
run python3 "$UI" --demo --screenshot cert --size 412x915 --out "$OUT/linux-auto-phone-cert.png"
run python3 "$SHELL" --demo --screenshot dashboard --width 800 --height 480 --out "$OUT/linux-auto-car-800x480.png"
run python3 "$SHELL" --demo --screenshot dashboard --width 1280 --height 720 --out "$OUT/linux-auto-car-1280x720.png"
run python3 "$SHELL" --demo --screenshot media --width 1280 --height 720 --out "$OUT/linux-auto-car-media-1280x720.png"
ls -l "$OUT"/linux-auto-*.png
