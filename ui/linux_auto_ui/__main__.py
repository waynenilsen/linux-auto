# SPDX-License-Identifier: MIT
"""Entry point for linux-auto-ui and linux-auto-car-shell."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def _parse_size(text: str, default: tuple[int, int]) -> tuple[int, int]:
    if not text or "x" not in text.lower():
        return default
    left, right = text.lower().split("x", 1)
    try:
        return max(int(left), 1), max(int(right), 1)
    except ValueError:
        return default


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="linux-auto-ui", description="Linux Auto companion and car viewport shell")
    parser.add_argument("--car-shell", action="store_true", help="Run the landscape car viewport shell")
    parser.add_argument("--width", type=int, default=0)
    parser.add_argument("--height", type=int, default=0)
    parser.add_argument("--size", default="", help="WxH, e.g. 412x915 or 800x480")
    parser.add_argument("--demo", action="store_true", help="Populate glanceable demo content")
    parser.add_argument("--screenshot", default="", help="Capture a scene then exit: main, picker, cert, dashboard, media")
    parser.add_argument("--out", default="", help="PNG path for --screenshot")
    parser.add_argument("--print-car-env", action="store_true", help="Print GDK/GTK env for a car resolution")
    parser.add_argument("--dpi", type=int, default=160)
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    prog = Path(sys.argv[0]).name if sys.argv else "linux-auto-ui"
    if "car-shell" in prog and "--car-shell" not in argv:
        argv.insert(0, "--car-shell")
    args = build_parser().parse_args(argv)
    car = args.car_shell
    default = (800, 480) if car else (412, 915)
    size = _parse_size(args.size, default)
    width = args.width or size[0]
    height = args.height or size[1]
    if os.environ.get("LINUX_AUTO_CAR_WIDTH") and car and not args.width and not args.size:
        width = int(os.environ.get("LINUX_AUTO_CAR_WIDTH") or width)
        height = int(os.environ.get("LINUX_AUTO_CAR_HEIGHT") or height)

    if args.print_car_env:
        from .car_layout import car_gtk_environment

        env = car_gtk_environment(width, height, args.dpi)
        for key, value in env.items():
            sys.stdout.write(f"{key}={value}\n")
        return 0

    if car:
        from .car_shell import CarShellApplication

        scene = args.screenshot or ""
        if scene in {"main", "home", ""}:
            scene = "dashboard" if args.screenshot else scene
        app = CarShellApplication(
            width=width,
            height=height,
            demo=args.demo or bool(args.screenshot),
            screenshot={"dashboard": "home", "main": "home"}.get(args.screenshot, args.screenshot),
            screenshot_path=args.out,
        )
        return app.run([prog])

    from .phone_app import PhoneApplication

    app = PhoneApplication(
        demo=args.demo or bool(args.screenshot),
        screenshot=args.screenshot,
        screenshot_path=args.out,
        size=(width, height),
    )
    return app.run([prog])


if __name__ == "__main__":
    raise SystemExit(main())
