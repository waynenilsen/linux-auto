# SPDX-License-Identifier: MIT
from __future__ import annotations

import os
import unittest
from unittest import mock

from linux_auto_ui.cli import CliResult, LinuxAutoCli
from linux_auto_ui.ffi import error_string, version
from linux_auto_ui.usb import parse_udev_action, parse_usb_status


class CliTests(unittest.TestCase):
    def test_session_args(self) -> None:
        cli = LinuxAutoCli(binary="linux-auto", runner=lambda *_: CliResult(0, "", ""))
        usb = cli.session_args("usb", audio="pipewire", audio_codec="aac", backend="wayland", cert_mode="custom")
        self.assertEqual(usb[0], "usb")
        self.assertIn("--audio", usb)
        self.assertIn("pipewire", usb)
        wireless = cli.session_args("wireless", bt="AA:BB:CC:11:22:33", channel=1)
        self.assertEqual(wireless[0], "wireless")
        self.assertIn("AA:BB:CC:11:22:33", wireless)

    def test_usb_status(self) -> None:
        st = parse_usb_status("udc=true\naccessory=false\n")
        self.assertTrue(st.udc)
        self.assertFalse(st.ready, "a device controller alone is not a car")
        self.assertTrue(parse_usb_status("udc=true\naccessory=true\n").ready)
        self.assertFalse(parse_usb_status("udc=false\naccessory=false\n").ready)

    def test_udev(self) -> None:
        self.assertTrue(parse_udev_action("add", "Google Android Accessory 2d00"))
        self.assertFalse(parse_udev_action("remove", "anything"))

    def test_ffi_absent_is_safe(self) -> None:
        with mock.patch.dict(os.environ, {"LINUX_AUTO_LIB": "/nonexistent/liblinux_auto.so"}):
            self.assertEqual(version(None), "")
            self.assertEqual(error_string(1, None), "")


if __name__ == "__main__":
    unittest.main()
