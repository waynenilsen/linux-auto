# SPDX-License-Identifier: MIT
from __future__ import annotations

import unittest

from linux_auto_ui.car_layout import (
    CAR_720P,
    CAR_TOUCH_MIN,
    CAR_WVGA,
    PHONE_PORTRAIT,
    PHONE_TOUCH_MIN,
    car_gtk_environment,
    layout_for,
)


class CarLayoutTests(unittest.TestCase):
    def test_wvga_targets(self) -> None:
        layout = layout_for(*CAR_WVGA)
        self.assertGreaterEqual(layout.rail_button, CAR_TOUCH_MIN)
        self.assertGreaterEqual(layout.rail_width, 80)
        self.assertEqual(layout.content_width, 800 - layout.rail_width)
        self.assertGreaterEqual(layout.card_height, 160)
        self.assertGreaterEqual(layout.card_width, 300)
        self.assertEqual(layout.gdk_scale, "1")

    def test_720p_targets(self) -> None:
        layout = layout_for(*CAR_720P)
        self.assertGreaterEqual(layout.rail_button, CAR_TOUCH_MIN)
        self.assertGreater(layout.card_width, layout_for(*CAR_WVGA).card_width)
        self.assertGreaterEqual(layout.font_pt, 18)

    def test_phone_min_touch(self) -> None:
        self.assertGreaterEqual(PHONE_TOUCH_MIN, 48)
        self.assertEqual(PHONE_PORTRAIT, (412, 915))

    def test_gtk_env(self) -> None:
        env = car_gtk_environment(800, 480, 160)
        self.assertEqual(env["GDK_BACKEND"], "wayland")
        self.assertEqual(env["GTK_THEME"], "Adwaita:dark")
        self.assertEqual(env["LINUX_AUTO_CAR_WIDTH"], "800")
        self.assertIn("GDK_DPI_SCALE", env)
        env_hi = car_gtk_environment(1280, 720, 240)
        self.assertEqual(env_hi["GDK_DPI_SCALE"], "1.25")


if __name__ == "__main__":
    unittest.main()
