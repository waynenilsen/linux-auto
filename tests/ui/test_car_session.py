# SPDX-License-Identifier: MIT
"""The car screen and the phone's running app, end to end.

A second headless compositor plays the phone's desktop, `fake_phone.py` plays
omaphone, and the real `linux-auto` daemon starts the car screen.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "linux-auto"
NEEDS = ("labwc", "dbus-daemon", "gdbus", "ffmpeg", "openssl", "wlr-randr")

SHELL = """#!/usr/bin/env python3
import json, os, sys, time
sys.path.insert(0, {ui!r})
from linux_auto_ui.car_launch import launch_car_app
with open({env!r}, "w") as out:
    json.dump(dict(os.environ), out)
launch_car_app("phone")
time.sleep(120)
"""


def missing() -> str:
    if not CLI.is_file():
        return "build the CLI first: make cli"
    gone = [name for name in NEEDS if not shutil.which(name)]
    if gone:
        return "not installed: " + ", ".join(gone)
    try:
        import gi

        gi.require_version("Gtk", "4.0")
    except (ImportError, ValueError):
        return "GTK 4 for Python is not installed"
    return ""


def wait_for(check, seconds: float = 20.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = check()
        if got:
            return got
        time.sleep(0.1)
    return None


@unittest.skipIf(missing(), missing())
class CarSessionTests(unittest.TestCase):
    def setUp(self) -> None:
        # Short, because a Unix socket path has to fit in 107 bytes.
        self.tmp = Path(tempfile.mkdtemp(prefix="la-", dir="/tmp"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.log = self.tmp / "phone.log"
        self.shell_env = self.tmp / "shell-env.json"
        runtime = self.tmp / "run"
        runtime.mkdir(mode=0o700)
        bindir = self.tmp / "bin"
        bindir.mkdir()
        self._script(bindir / "omaphone", (Path(__file__).parent / "fake_phone.py").read_text())
        self._script(bindir / "car-shell", SHELL.format(ui=str(ROOT / "ui"), env=str(self.shell_env)))

        bus = subprocess.Popen(
            ["dbus-daemon", "--session", "--nofork", "--print-address=1"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        )
        self._stop_later(bus)
        assert bus.stdout is not None
        self.env = {
            "PATH": f"{bindir}:{os.environ['PATH']}",
            "HOME": str(self.tmp / "home"),
            "LANG": "C.UTF-8",
            "XDG_RUNTIME_DIR": str(runtime),
            "XDG_DATA_HOME": str(self.tmp / "data"),
            "XDG_CONFIG_HOME": str(self.tmp / "config"),
            "DBUS_SESSION_BUS_ADDRESS": bus.stdout.readline().strip(),
            "GSK_RENDERER": "cairo",
            "GDK_BACKEND": "wayland",
            "GTK_A11Y": "none",
            "FAKE_PHONE_LOG": str(self.log),
            "LINUX_AUTO_CAR_SHELL": str(bindir / "car-shell"),
        }
        self._stop_later(self._spawn(
            ["labwc"], WLR_BACKENDS="headless", WLR_RENDERER="pixman",
            WLR_LIBINPUT_NO_DEVICES="1", LIBSEAT_BACKEND="noop",
        ))
        self.assertTrue(wait_for((runtime / "wayland-0").exists), "phone compositor did not start")
        self.env["WAYLAND_DISPLAY"] = "wayland-0"
        self.phone = self._spawn(["omaphone"])
        self._stop_later(self.phone)
        self.assertTrue(wait_for(lambda: self._events("phone")), "phone app did not start")

    def _script(self, path: Path, text: str) -> None:
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def _spawn(self, argv: list[str], **extra: str) -> subprocess.Popen:
        env = {**self.env, **extra}
        found = shutil.which(argv[0], path=env["PATH"])
        assert found, argv[0]
        return subprocess.Popen([found, *argv[1:]], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _stop_later(self, proc: subprocess.Popen) -> None:
        def stop() -> None:
            proc.terminate()  # the daemon stops its compositor on the way out
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            if proc.stdout:
                proc.stdout.close()

        self.addCleanup(stop)

    def _events(self, kind: str) -> list[dict]:
        if not self.log.is_file():
            return []
        rows = [json.loads(line) for line in self.log.read_text().splitlines()]
        return [row for row in rows if row["event"] == kind]

    def _start_car(self) -> tuple[subprocess.Popen, dict]:
        port = "5391"
        daemon = self._spawn([
            str(CLI), "listen", "--port", port, "--backend", "wayland", "--audio", "none",
            "--cert-dir", str(self.tmp / "certs"),
        ])
        self._stop_later(daemon)
        needle = f"0100007F:{int(port):04X}"
        self.assertTrue(wait_for(lambda: needle in Path("/proc/net/tcp").read_text()), "daemon is not listening")
        self._stop_later(self._spawn([str(CLI), "hu-sim", "--port", port, "--cert-dir", str(self.tmp / "certs")]))
        car = wait_for(lambda: self._events("car"))
        self.assertTrue(car, "no car window")
        return daemon, car[0]

    def _car_compositors(self) -> list[str]:
        out = subprocess.run(["pgrep", "-af", f"{self.tmp}.*config/labwc"], capture_output=True, text=True, check=False)
        return [line for line in out.stdout.splitlines() if "labwc -C" in line]

    def test_car_window_belongs_to_the_running_phone_app(self) -> None:
        daemon, car = self._start_car()
        phone = self._events("phone")[0]
        self.assertEqual(car["pid"], phone["pid"])
        self.assertTrue(car["remote"])
        self.assertIn("linux-auto-wl-", car["display"])
        self.assertEqual(phone["data"], str(self.tmp / "data"))

        env = json.loads(self.shell_env.read_text())
        for name in ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR", "XDG_DATA_HOME", "XDG_CONFIG_HOME"):
            self.assertEqual(env[name], self.env[name], name)
        self.assertTrue(env["WAYLAND_DISPLAY"].startswith("/"))
        self.assertEqual(len(self._car_compositors()), 1)

        daemon.send_signal(signal.SIGTERM)
        self.assertEqual(daemon.wait(timeout=8), 0)
        self.assertEqual(len(self._events("closed")), 1)
        self.assertEqual(self._car_compositors(), [])
        time.sleep(0.5)
        self.assertIsNone(self.phone.poll(), "the phone app died with the car screen")


if __name__ == "__main__":
    unittest.main()
