# SPDX-License-Identifier: MIT
from __future__ import annotations

import unittest

from linux_auto_ui.bluetooth import (
    looks_like_head_unit,
    merge_device_lists,
    normalize_address,
    parse_devices,
    rank_devices,
)
from linux_auto_ui.state import BluetoothDevice, SavedCar


SAMPLE = """
Device AA:BB:CC:11:22:33 Family Touring
Device DE:AD:BE:EF:00:01 Pixel Buds
[CHG] Device 11:22:33:44:55:66 RSSI: -60
Device 11:22:33:44:55:66 Mazda Infotainment
"""


class BluetoothTests(unittest.TestCase):
    def test_normalize(self) -> None:
        self.assertEqual(normalize_address("aa-bb-cc-11-22-33"), "AA:BB:CC:11:22:33")
        self.assertEqual(normalize_address("not-a-mac"), "")

    def test_parse_devices(self) -> None:
        devices = parse_devices(SAMPLE)
        addrs = {d.address for d in devices}
        self.assertIn("AA:BB:CC:11:22:33", addrs)
        self.assertIn("11:22:33:44:55:66", addrs)
        mazda = next(d for d in devices if d.address.startswith("11:22"))
        self.assertEqual(mazda.name, "Mazda Infotainment")

    def test_rank_prefers_saved_and_cars(self) -> None:
        devices = parse_devices(SAMPLE)
        ranked = rank_devices(devices, [SavedCar("Touring", "AA:BB:CC:11:22:33")])
        self.assertEqual(ranked[0].address, "AA:BB:CC:11:22:33")
        self.assertTrue(looks_like_head_unit(BluetoothDevice("00:00:00:00:00:01", "Mazda Infotainment")))
        self.assertFalse(looks_like_head_unit(BluetoothDevice("00:00:00:00:00:02", "Pixel Buds")))

    def test_merge_paired(self) -> None:
        found = parse_devices("Device AA:BB:CC:11:22:33 Family Touring")
        paired = parse_devices("Device AA:BB:CC:11:22:33 Family Touring", paired=True)
        merged = merge_device_lists(found, paired)
        self.assertEqual(len(merged), 1)
        self.assertTrue(merged[0].paired)


if __name__ == "__main__":
    unittest.main()
