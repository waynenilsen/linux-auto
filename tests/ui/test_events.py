# SPDX-License-Identifier: MIT
from __future__ import annotations

import unittest

from linux_auto_ui.events import friendly_cli_error, parse_event_line, parse_kv
from linux_auto_ui.state import ConnectionState


class EventTests(unittest.TestCase):
    def test_parse_kv(self) -> None:
        fields = parse_kv('event=connected width=800 height=480 codec=aac sink=linux_auto_sink')
        self.assertEqual(fields["event"], "connected")
        self.assertEqual(fields["width"], "800")
        self.assertEqual(fields["codec"], "aac")

    def test_machine_line(self) -> None:
        event = parse_event_line("linux-auto: event=waiting_usb udc=1 accessory=0")
        self.assertIsNotNone(event)
        assert event is not None
        self.assertEqual(event.name, "waiting_usb")
        self.assertEqual(event.state, ConnectionState.WAITING_USB)
        self.assertEqual(event.get("udc"), "1")

    def test_connected_line(self) -> None:
        event = parse_event_line(
            "linux-auto: event=connected width=1280 height=720 fps=30 codec=pcm sink=linux_auto_sink backend=wayland"
        )
        assert event is not None
        self.assertEqual(event.get_int("width"), 1280)
        self.assertEqual(event.get_int("fps"), 30)
        self.assertEqual(event.state, ConnectionState.CONNECTED)

    def test_human_display_and_audio(self) -> None:
        display = parse_event_line("display wayland (auto) wayland-0 800x480 dpi 160 scale 1000")
        assert display is not None
        self.assertEqual(display.name, "display")
        self.assertEqual(display.get("width"), "800")
        audio = parse_event_line("audio auto (pipewire) 48000Hz 2ch")
        assert audio is not None
        self.assertEqual(audio.get("backend"), "pipewire")
        self.assertEqual(audio.get("rate"), "48000")

    def test_friendly_errors_are_not_raw(self) -> None:
        self.assertIn("USB", friendly_cli_error("error 12"))
        self.assertIn("Bluetooth", friendly_cli_error("error 13"))
        self.assertNotIn("Traceback", friendly_cli_error("error 9"))


if __name__ == "__main__":
    unittest.main()
