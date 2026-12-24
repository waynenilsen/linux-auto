# SPDX-License-Identifier: MIT
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from linux_auto_ui.config import UiConfig, config_dir, load, remove_car, save, upsert_car
from linux_auto_ui.state import SavedCar


class ConfigTests(unittest.TestCase):
    def test_xdg_path(self) -> None:
        self.assertEqual(config_dir("/xdg", "/home/me"), Path("/xdg/linux-auto"))
        self.assertEqual(config_dir("", "/home/me"), Path("/home/me/.config/linux-auto"))

    def test_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ui.json"
            cfg = UiConfig(transport="wireless", audio="pipewire", audio_codec="aac")
            cfg = upsert_car(cfg, SavedCar("Touring", "aa:bb:cc:11:22:33"))
            save(cfg, path)
            loaded = load(path)
            self.assertEqual(loaded.transport, "wireless")
            self.assertEqual(loaded.audio, "pipewire")
            self.assertEqual(loaded.saved_cars[0].address, "AA:BB:CC:11:22:33")
            self.assertEqual(loaded.last_car, "AA:BB:CC:11:22:33")
            loaded = remove_car(loaded, "AA:BB:CC:11:22:33")
            self.assertEqual(loaded.saved_cars, [])

    def test_rejects_bad_values(self) -> None:
        cfg = UiConfig(audio="nope", transport="telepathy", wireless_channel=0).normalized()
        self.assertEqual(cfg.audio, "auto")
        self.assertEqual(cfg.transport, "usb")
        self.assertEqual(cfg.wireless_channel, 1)


if __name__ == "__main__":
    unittest.main()
