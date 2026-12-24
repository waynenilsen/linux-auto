# SPDX-License-Identifier: MIT
from __future__ import annotations

import unittest

from linux_auto_ui.apps import installed_apps, parse_desktop_exec, parse_desktop_name, resolve_command
from linux_auto_ui.mpris import (
    demo_now_playing,
    identity_from_name,
    parse_volume_percent,
    pick_player,
    snapshot_from_metadata,
    volume_command,
)
from linux_auto_ui.state import AppTile


class MprisTests(unittest.TestCase):
    def test_snapshot(self) -> None:
        now = snapshot_from_metadata(
            "Spotify",
            {"xesam:title": "Night Drive", "xesam:artist": ["Omarchy Radio"]},
            "Playing",
        )
        self.assertEqual(now.title, "Night Drive")
        self.assertEqual(now.artist, "Omarchy Radio")
        self.assertTrue(now.playing)
        self.assertTrue(now.available)

    def test_pick_player(self) -> None:
        names = ["org.freedesktop.DBus", "org.mpris.MediaPlayer2.chromium", "org.mpris.MediaPlayer2.spotify"]
        self.assertEqual(pick_player(names), "org.mpris.MediaPlayer2.spotify")
        self.assertEqual(identity_from_name("org.mpris.MediaPlayer2.spotify"), "Spotify")
        self.assertEqual(pick_player([]), "")

    def test_volume(self) -> None:
        self.assertEqual(parse_volume_percent("72%"), 0.72)
        cmd = volume_command("pipewire", 0.5, "linux_auto_sink")
        self.assertEqual(cmd[0], "wpctl")
        self.assertIn("50%", cmd[-1])
        self.assertTrue(demo_now_playing().available)


class AppCatalogTests(unittest.TestCase):
    def test_resolve(self) -> None:
        which = lambda name: "/usr/bin/gnome-maps" if name == "gnome-maps" else None
        self.assertEqual(resolve_command(("gnome-maps",), which=which), ("/usr/bin/gnome-maps",))
        self.assertIsNone(resolve_command(("omaphone",), which=which))
        installed = installed_apps(which=which)
        ids = {t.id for t in installed}
        self.assertIn("maps", ids)
        self.assertIn("media", ids)
        self.assertNotIn("phone", ids)

    def test_desktop(self) -> None:
        text = "[Desktop Entry]\nName=Maps\nExec=gnome-maps %U\n"
        self.assertEqual(parse_desktop_name(text), "Maps")
        self.assertEqual(parse_desktop_exec(text), ("gnome-maps",))


if __name__ == "__main__":
    unittest.main()
