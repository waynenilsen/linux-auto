# SPDX-License-Identifier: MIT
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import unittest

from linux_auto_ui.car_launch import (
    CAR_FLAG,
    CLOSE_CAR_WINDOW,
    MAPS_NEW_WINDOW,
    MESSAGES_BUS,
    MESSAGES_PATH,
    MESSAGES_TITLE,
    OPEN_CAR_WINDOW,
    PHONE_BUS,
    PHONE_PATH,
    PHONE_TITLE,
    close_car_window_plans,
    close_car_windows,
    flag_in_help,
    gdbus_action_argv,
    launch_car_app,
    plan_maps,
    plan_messages,
    plan_phone,
)


class CarLaunchTests(unittest.TestCase):
    def test_flag_parsing_does_not_match_car_shell(self) -> None:
        self.assertTrue(flag_in_help("Usage: omaphone [--car]", CAR_FLAG))
        self.assertFalse(flag_in_help("Usage: linux-auto-ui --car-shell", CAR_FLAG))
        self.assertTrue(flag_in_help("  --new-window           Open a new window", MAPS_NEW_WINDOW))

    def test_phone_prefers_car_flag_then_dbus_then_plain(self) -> None:
        which = lambda name: f"/usr/bin/{name}" if name == "omaphone" else None
        running = plan_phone(which=which, bus_owned=True, help_text="omaphone --car\n")
        assert running is not None
        self.assertEqual(running.via, "car-flag")
        self.assertEqual(running.argv, ("/usr/bin/omaphone", CAR_FLAG))

        dbus = plan_phone(which=which, bus_owned=True, help_text="")
        assert dbus is not None
        self.assertEqual(dbus.via, "dbus")
        self.assertEqual(dbus.dbus_dest, PHONE_BUS)
        self.assertEqual(dbus.dbus_path, PHONE_PATH)
        self.assertEqual(dbus.dbus_action, OPEN_CAR_WINDOW)
        self.assertEqual(dbus.window_title, PHONE_TITLE)
        self.assertEqual(list(dbus.argv), gdbus_action_argv(PHONE_BUS, PHONE_PATH, OPEN_CAR_WINDOW))

        flagged = plan_phone(which=which, bus_owned=False, help_text="omaphone --car\n")
        assert flagged is not None
        self.assertEqual(flagged.via, "car-flag")
        self.assertEqual(flagged.argv, ("/usr/bin/omaphone", CAR_FLAG))

        plain = plan_phone(which=which, bus_owned=False, help_text="Usage: omaphone\n")
        assert plain is not None
        self.assertEqual(plain.via, "fallback")
        self.assertEqual(plain.argv, ("/usr/bin/omaphone",))

        missing = plan_phone(which=lambda _n: None, bus_owned=False, help_text="")
        self.assertIsNone(missing)

    def test_messages_contract(self) -> None:
        which = lambda name: f"/usr/bin/{name}" if name == "omamessages" else None
        plan = plan_messages(which=which, bus_owned=True, help_text="")
        assert plan is not None
        self.assertEqual(plan.dbus_dest, MESSAGES_BUS)
        self.assertEqual(plan.dbus_path, MESSAGES_PATH)
        self.assertEqual(plan.window_title, MESSAGES_TITLE)
        flagged = plan_messages(which=which, bus_owned=False, help_text="  --car  Open the car window\n")
        assert flagged is not None
        self.assertEqual(flagged.argv, ("/usr/bin/omamessages", "--car"))

    def test_maps_new_window_then_fallback(self) -> None:
        which = lambda name: "/usr/bin/gnome-maps" if name == "gnome-maps" else None
        fresh = plan_maps(which=which, help_text="gnome-maps --new-window\n")
        assert fresh is not None
        self.assertEqual(fresh.argv, ("/usr/bin/gnome-maps", MAPS_NEW_WINDOW))
        old = plan_maps(which=which, help_text="Usage: gnome-maps\n")
        assert old is not None
        self.assertEqual(old.argv, ("/usr/bin/gnome-maps",))

    def test_close_car_window_dbus_actions(self) -> None:
        phone, messages = close_car_window_plans()
        self.assertEqual(phone.dbus_action, CLOSE_CAR_WINDOW)
        self.assertEqual(messages.dbus_action, CLOSE_CAR_WINDOW)
        self.assertIn("close-car-window", phone.argv)
        self.assertIn(MESSAGES_BUS, messages.argv)

    def test_launch_and_close_use_runner(self) -> None:
        seen: list[list[str]] = []

        def run(argv: list[str], _env) -> int:
            seen.append(argv)
            return 0

        which = lambda name: f"/usr/bin/{name}" if name == "gnome-maps" else None
        self.assertTrue(launch_car_app("maps", which=which, run=run))
        close_car_windows(run=run)
        dests = [" ".join(a) for a in seen]
        self.assertTrue(any("gnome-maps" in row for row in dests))
        self.assertTrue(any("org.omamobile.Phone" in row and "close-car-window" in row for row in dests))
        self.assertTrue(any("org.omamobile.Messages" in row and "close-car-window" in row for row in dests))

    def test_bundled_rail_icons_exist(self) -> None:
        from linux_auto_ui.icons import ICON_DIR, RAIL_ICONS

        for name in (*RAIL_ICONS.values(), "prev", "play", "pause", "next", "volume"):
            self.assertTrue((ICON_DIR / f"{name}.png").is_file(), name)

    def test_hyprland_rules_cover_the_car_window_titles(self) -> None:
        lua = next((path for name in ("lua5.4", "lua", "luajit") if (path := shutil.which(name))), None)
        if lua is None:
            self.skipTest("no Lua interpreter")
        here = Path(__file__).resolve().parent
        rules = here.parents[1] / "pkgbuild" / "hyprland-linux-auto.lua"
        for output in ([], ["HEADLESS-1"]):
            proc = subprocess.run(
                [lua, str(here / "hyprland_rules.lua"), str(rules), *output],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual((proc.stdout, proc.stderr), ("ok\n", ""))


if __name__ == "__main__":
    unittest.main()
