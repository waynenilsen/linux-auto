# SPDX-License-Identifier: MIT
"""Parse machine-readable `linux-auto:` event lines from the daemon."""

from __future__ import annotations

from dataclasses import dataclass

from . import EVENT_PREFIX
from .state import ConnectionState

EVENT_STATES = {
    "idle": ConnectionState.IDLE,
    "waiting_usb": ConnectionState.WAITING_USB,
    "connecting_wireless": ConnectionState.CONNECTING_WIRELESS,
    "listening": ConnectionState.LISTENING,
    "headunit": ConnectionState.HEADUNIT,
    "connected": ConnectionState.CONNECTED,
    "error": ConnectionState.ERROR,
    "audio": ConnectionState.CONNECTED,
    "display": ConnectionState.CONNECTED,
}


@dataclass(frozen=True)
class DaemonEvent:
    name: str
    fields: dict[str, str]

    @property
    def state(self) -> ConnectionState | None:
        return EVENT_STATES.get(self.name)

    def get(self, key: str, default: str = "") -> str:
        return self.fields.get(key, default)

    def get_int(self, key: str, default: int = 0) -> int:
        raw = self.fields.get(key, "")
        if not raw:
            return default
        try:
            return int(raw)
        except ValueError:
            return default


def parse_kv(text: str) -> dict[str, str]:
    """Parse `key=value` tokens. Values may be quoted."""
    out: dict[str, str] = {}
    token = ""
    key = ""
    in_quote = False
    i = 0
    body = text.strip()
    while i < len(body):
        ch = body[i]
        if ch == '"':
            in_quote = not in_quote
            i += 1
            continue
        if not in_quote and ch in " \t":
            if key:
                out[key] = token
                key = ""
                token = ""
            i += 1
            continue
        if not in_quote and ch == "=" and not key:
            key = token
            token = ""
            i += 1
            continue
        token += ch
        i += 1
    if key:
        out[key] = token
    elif token:
        out[token] = "1"
    return out


def parse_event_line(line: str) -> DaemonEvent | None:
    text = (line or "").strip()
    if not text:
        return None
    if text.startswith(EVENT_PREFIX):
        body = text[len(EVENT_PREFIX) :].strip()
    elif text.startswith("linux-auto "):
        body = text[len("linux-auto ") :].strip()
    else:
        # Human daemon lines we still understand.
        return _parse_human_line(text)
    fields = parse_kv(body)
    name = fields.pop("event", "") or fields.pop("name", "")
    if not name:
        return None
    return DaemonEvent(name=name, fields=fields)


def _parse_human_line(text: str) -> DaemonEvent | None:
    if text.startswith("waiting for USB"):
        return DaemonEvent("waiting_usb", {})
    if text.startswith("connecting wireless"):
        rest = text[len("connecting wireless") :].strip()
        return DaemonEvent("connecting_wireless", {"bt": rest.split()[0] if rest else ""})
    if text.startswith("listening on"):
        return DaemonEvent("listening", {"bind": text.split(" ", 2)[-1]})
    if text == "head unit connected":
        return DaemonEvent("headunit", {})
    if text.startswith("USB accessory ready"):
        return DaemonEvent("headunit", {"transport": "usb"})
    if text.startswith("display "):
        # display wayland (auto) wayland-0 800x480 dpi 160 scale 1000
        fields: dict[str, str] = {"event": "display"}
        parts = text.split()
        if len(parts) >= 2:
            fields["backend"] = parts[1]
        for part in parts:
            if "x" in part and part[0].isdigit():
                wh = part.split("x", 1)
                if len(wh) == 2 and wh[0].isdigit() and wh[1].isdigit():
                    fields["width"] = wh[0]
                    fields["height"] = wh[1]
            if part == "dpi" or part.endswith("dpi"):
                continue
        try:
            dpi_idx = parts.index("dpi")
            fields["dpi"] = parts[dpi_idx + 1]
        except (ValueError, IndexError):
            pass
        return DaemonEvent("display", {k: v for k, v in fields.items() if k != "event"})
    if text.startswith("audio "):
        # audio auto (pipewire) 48000Hz 2ch
        parts = text.split()
        fields = {}
        if len(parts) >= 2:
            fields["pref"] = parts[1]
        if len(parts) >= 3:
            fields["backend"] = parts[2].strip("()")
        for part in parts:
            if part.endswith("Hz") and part[:-2].isdigit():
                fields["rate"] = part[:-2]
            if part.endswith("ch") and part[:-2].isdigit():
                fields["channels"] = part[:-2]
        return DaemonEvent("audio", fields)
    if text.startswith("udc="):
        fields = parse_kv(text.replace(" ", " "))
        return DaemonEvent("usb_status", fields)
    if text.startswith("error"):
        return DaemonEvent("error", {"message": text})
    return None


def friendly_cli_error(text: str) -> str:
    raw = (text or "").strip()
    mapping = {
        "error 12": "This phone cannot act as a USB accessory. Plug into the car with USB-C, or use wireless.",
        "error 25": "USB is in use by this phone's SSH and recovery link. Use wireless.",
        "error 13": "Could not reach the car over Bluetooth. Move closer, then tap the car again.",
        "error 10": "Could not open a network connection to the head unit.",
        "error 1": "The certificate could not be used. Open Certificate setup for details.",
        "error 21": "Pick a saved car before connecting wirelessly.",
        "error 20": "A destination is required for this connection.",
    }
    if raw in mapping:
        return mapping[raw]
    if raw.startswith("error "):
        return "The connection stopped. Unplug, wait a moment, then tap Connect again."
    if "No such file" in raw or "not found" in raw.lower():
        return "Linux Auto is not installed on this PATH. Reinstall the package, then try again."
    return raw or "Something went wrong."
