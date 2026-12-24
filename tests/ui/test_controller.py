# SPDX-License-Identifier: MIT
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from linux_auto_ui.cli import BluetoothCli, CliResult, LinuxAutoCli
from linux_auto_ui.controller import SessionController
from linux_auto_ui.state import ConnectionState, SavedCar, Transport


class FakeProc:
    def __init__(self) -> None:
        self.terminated = False

    def poll(self) -> None:
        return None

    def send_signal(self, _sig: int) -> None:
        self.terminated = True


class ControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.calls: list[tuple[str, ...]] = []

        def linux_runner(argv, timeout=None):
            self.calls.append(tuple(argv))
            cmd = argv[1] if len(argv) > 1 else ""
            if cmd == "usb-status":
                return CliResult(0, "udc=true\naccessory=false\n", "")
            if cmd == "cert":
                return CliResult(0, "mode: self-signed\nimported: no\n", "")
            return CliResult(0, "", "")

        def bt_runner(argv, timeout=None):
            return CliResult(0, "Device AA:BB:CC:11:22:33 Family Touring\n", "")

        def popen(argv, **kwargs):
            self.calls.append(tuple(argv))
            return FakeProc()

        self._tmp = tempfile.TemporaryDirectory()
        self.ctl = SessionController(
            cli=LinuxAutoCli(binary="linux-auto", runner=linux_runner),
            bluetooth=BluetoothCli(runner=bt_runner),
            config_path=Path(self._tmp.name) / "ui.json",
            popen=popen,
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_usb_refresh_and_event_machine(self) -> None:
        usb = self.ctl.refresh_usb()
        self.assertTrue(usb.ready)
        self.ctl.apply_line("linux-auto: event=waiting_usb")
        self.assertEqual(self.ctl.model.session.state, ConnectionState.WAITING_USB)
        self.ctl.apply_line(
            "linux-auto: event=connected width=800 height=480 fps=30 codec=aac sink=linux_auto_sink backend=pipewire"
        )
        snap = self.ctl.model.session
        self.assertEqual(snap.state, ConnectionState.CONNECTED)
        self.assertEqual(snap.width, 800)
        self.assertEqual(snap.codec, "aac")
        self.assertEqual(snap.sink, "linux_auto_sink")
        self.assertEqual(snap.resolution_label, "800×480 @ 30 fps")

    def test_connect_usb_argv(self) -> None:
        self.ctl.set_transport(Transport.USB)
        self.assertTrue(self.ctl.connect())
        self.assertEqual(self.ctl.model.session.state, ConnectionState.WAITING_USB)
        launched = [c for c in self.calls if c and c[0] == "linux-auto" and "usb" in c]
        self.assertTrue(launched)
        self.assertIn("--audio", launched[-1])
        self.ctl.disconnect()
        self.assertEqual(self.ctl.model.session.state, ConnectionState.IDLE)

    def test_wireless_requires_car(self) -> None:
        self.ctl.set_transport(Transport.WIRELESS)
        self.assertFalse(self.ctl.connect())
        self.assertEqual(self.ctl.model.session.state, ConnectionState.ERROR)
        self.ctl.save_car(SavedCar("Touring", "aa:bb:cc:11:22:33"))
        self.assertTrue(self.ctl.connect())
        self.assertEqual(self.ctl.model.session.state, ConnectionState.CONNECTING_WIRELESS)
        launched = [c for c in self.calls if "wireless" in c]
        self.assertIn("AA:BB:CC:11:22:33", launched[-1])

    def test_scan_cars(self) -> None:
        devices = self.ctl.scan_cars()
        self.assertEqual(devices[0].address, "AA:BB:CC:11:22:33")

    def test_human_error_is_friendly(self) -> None:
        self.ctl.apply_line("error 12")
        self.assertEqual(self.ctl.model.session.state, ConnectionState.ERROR)
        self.assertIn("USB", self.ctl.model.session.error)


if __name__ == "__main__":
    unittest.main()
