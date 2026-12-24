# SPDX-License-Identifier: MIT
"""Parse bluetoothctl / BlueZ device listings for the in-app car picker."""

from __future__ import annotations

import re

from .state import BluetoothDevice, SavedCar

_DEVICE_RE = re.compile(
    r"^(?:Device\s+)?([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})\s+(.*)$"
)
_MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}$")


def normalize_address(address: str) -> str:
    text = (address or "").strip().upper().replace("-", ":")
    if not _MAC_RE.match(text):
        return ""
    return text


def parse_device_line(line: str) -> BluetoothDevice | None:
    text = (line or "").strip()
    if not text or text.startswith("[") or text.startswith("Scanning"):
        return None
    match = _DEVICE_RE.match(text)
    if not match:
        return None
    address = normalize_address(match.group(1))
    if not address:
        return None
    name = match.group(2).strip()
    if name.startswith("Device "):
        name = name[len("Device ") :].strip()
    return BluetoothDevice(address=address, name=name)


def parse_devices(text: str, *, paired: bool = False) -> list[BluetoothDevice]:
    found: dict[str, BluetoothDevice] = {}
    for line in (text or "").splitlines():
        device = parse_device_line(line)
        if device is None:
            continue
        if paired:
            device.paired = True
        existing = found.get(device.address)
        if existing is None:
            found[device.address] = device
        else:
            if device.name and (not existing.name or existing.name == existing.address):
                existing.name = device.name
            existing.paired = existing.paired or device.paired
            existing.connected = existing.connected or device.connected
    return list(found.values())


def merge_device_lists(*groups: list[BluetoothDevice]) -> list[BluetoothDevice]:
    found: dict[str, BluetoothDevice] = {}
    for group in groups:
        for device in group:
            current = found.get(device.address)
            if current is None:
                found[device.address] = BluetoothDevice(
                    address=device.address,
                    name=device.name,
                    paired=device.paired,
                    connected=device.connected,
                )
                continue
            if device.name and (not current.name or current.name == current.address):
                current.name = device.name
            current.paired = current.paired or device.paired
            current.connected = current.connected or device.connected
    return sorted(found.values(), key=lambda d: (d.name.lower(), d.address))


def looks_like_head_unit(device: BluetoothDevice) -> bool:
    name = (device.name or "").lower()
    needles = (
        "car",
        "auto",
        "head",
        "radio",
        "mazda",
        "toyota",
        "honda",
        "hyundai",
        "kia",
        "ford",
        "gm",
        "chevy",
        "volkswagen",
        "vw ",
        "audi",
        "bmw",
        "mercedes",
        "subaru",
        "nissan",
        "volvo",
        "android auto",
        "aa_",
        "infotainment",
        "sync",
        "entune",
        "uconnect",
        "carplay",  # often dual-mode HU
    )
    return any(n in name for n in needles)


def rank_devices(devices: list[BluetoothDevice], saved: list[SavedCar] | None = None) -> list[BluetoothDevice]:
    saved_addrs = {normalize_address(c.address) for c in (saved or [])}

    def score(device: BluetoothDevice) -> tuple[int, str]:
        rank = 0
        if device.address in saved_addrs:
            rank -= 30
        if device.connected:
            rank -= 20
        if device.paired:
            rank -= 10
        if looks_like_head_unit(device):
            rank -= 5
        return (rank, device.display_name().lower())

    return sorted(devices, key=score)
