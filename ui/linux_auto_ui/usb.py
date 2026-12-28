# SPDX-License-Identifier: MIT
"""Parse `linux-auto usb-status` and optional udev plug notifications."""

from __future__ import annotations

from .state import UsbStatus


def parse_usb_status(text: str) -> UsbStatus:
    udc = False
    accessory = False
    hint = ""
    for raw in (text or "").splitlines():
        line = raw.strip()
        if line.startswith("udc="):
            udc = line.split("=", 1)[1].strip().lower() in {"true", "1", "yes"}
        elif line.startswith("accessory="):
            accessory = line.split("=", 1)[1].strip().lower() in {"true", "1", "yes"}
        elif line:
            hint = line
    # A UDC is present on every phone, plugged in or not, and may belong to SSH.
    plugged = accessory
    if not hint:
        if plugged:
            hint = "A USB head unit path is available. Tap Connect to start Android Auto."
        else:
            hint = "Plug the car in with USB-C, or switch to Wireless to pick a saved car."
    return UsbStatus(udc=udc, accessory=accessory, plugged=plugged, hint=hint)


def parse_udev_action(action: str, product: str = "") -> bool:
    """True when a udev event looks like an AOA / Android Auto head unit."""
    act = (action or "").lower()
    if act not in {"add", "bind", "change"}:
        return False
    blob = (product or "").lower()
    needles = ("android", "aoa", "accessory", "2d00", "2d01", "18d1")
    return (not blob) or any(n in blob for n in needles)
