# SPDX-License-Identifier: MIT
"""Connection and session state for the companion app and car shell."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum


class ConnectionState(str, Enum):
    IDLE = "idle"
    WAITING_USB = "waiting_usb"
    CONNECTING_WIRELESS = "connecting_wireless"
    LISTENING = "listening"
    HEADUNIT = "headunit"
    CONNECTED = "connected"
    ERROR = "error"

    @property
    def title(self) -> str:
        return {
            ConnectionState.IDLE: "Idle",
            ConnectionState.WAITING_USB: "Waiting for USB",
            ConnectionState.CONNECTING_WIRELESS: "Connecting Wireless",
            ConnectionState.LISTENING: "Waiting for Head Unit",
            ConnectionState.HEADUNIT: "Head Unit Connected",
            ConnectionState.CONNECTED: "Connected",
            ConnectionState.ERROR: "Needs Attention",
        }[self]

    @property
    def is_active(self) -> bool:
        return self in {
            ConnectionState.WAITING_USB,
            ConnectionState.CONNECTING_WIRELESS,
            ConnectionState.LISTENING,
            ConnectionState.HEADUNIT,
            ConnectionState.CONNECTED,
        }

    @property
    def is_busy(self) -> bool:
        return self in {
            ConnectionState.WAITING_USB,
            ConnectionState.CONNECTING_WIRELESS,
            ConnectionState.LISTENING,
            ConnectionState.HEADUNIT,
        }


class Transport(str, Enum):
    USB = "usb"
    WIRELESS = "wireless"

    @property
    def label(self) -> str:
        return "Wired USB-C" if self is Transport.USB else "Wireless"


class CertStatusKind(str, Enum):
    MISSING = "missing"
    VALID = "valid"
    EXPIRED = "expired"
    NOT_YET_VALID = "not_yet_valid"
    EXPIRING = "expiring"
    MISMATCH = "mismatch"
    ERROR = "error"

    @property
    def title(self) -> str:
        return {
            CertStatusKind.MISSING: "No production certificate",
            CertStatusKind.VALID: "Certificate ready",
            CertStatusKind.EXPIRED: "Certificate expired",
            CertStatusKind.NOT_YET_VALID: "Certificate not yet valid",
            CertStatusKind.EXPIRING: "Certificate expiring soon",
            CertStatusKind.MISMATCH: "Key does not match certificate",
            CertStatusKind.ERROR: "Certificate unreadable",
        }[self]


@dataclass(frozen=True)
class SavedCar:
    name: str
    address: str
    channel: int = 1

    def display_name(self) -> str:
        label = (self.name or "").strip()
        return label if label else self.address


@dataclass
class SessionSnapshot:
    state: ConnectionState = ConnectionState.IDLE
    transport: Transport = Transport.USB
    width: int = 0
    height: int = 0
    fps: int = 0
    codec: str = ""
    audio_backend: str = ""
    sink: str = ""
    bt_address: str = ""
    message: str = ""
    error: str = ""

    @property
    def resolution_label(self) -> str:
        if self.width > 0 and self.height > 0:
            fps = f" @ {self.fps} fps" if self.fps else ""
            return f"{self.width}×{self.height}{fps}"
        return "—"

    @property
    def codec_label(self) -> str:
        codec = (self.codec or "").strip().upper()
        return codec if codec else "—"

    @property
    def sink_label(self) -> str:
        if not self.sink:
            return "—"
        if self.audio_backend:
            return f"{self.sink} ({self.audio_backend})"
        return self.sink

    def with_event(self, **changes: object) -> "SessionSnapshot":
        return replace(self, **changes)


@dataclass
class UsbStatus:
    udc: bool = False
    accessory: bool = False
    plugged: bool = False
    hint: str = ""

    @property
    def ready(self) -> bool:
        return self.udc or self.accessory or self.plugged


@dataclass
class CertReport:
    kind: CertStatusKind = CertStatusKind.MISSING
    imported: bool = False
    mode: str = "self-signed"
    subject: str = ""
    issuer: str = ""
    not_before: str = ""
    not_after: str = ""
    days_remaining: int | None = None
    key_match: bool | None = None
    hint: str = ""
    error: str = ""

    @property
    def ok_for_production(self) -> bool:
        return self.kind in {CertStatusKind.VALID, CertStatusKind.EXPIRING}


@dataclass
class BluetoothDevice:
    address: str
    name: str
    paired: bool = False
    connected: bool = False

    def display_name(self) -> str:
        label = (self.name or "").strip()
        return label if label else self.address


@dataclass
class NowPlaying:
    identity: str = ""
    title: str = ""
    artist: str = ""
    album: str = ""
    playing: bool = False
    can_play: bool = True
    can_pause: bool = True
    can_go_next: bool = True
    can_go_previous: bool = True
    volume: float = 0.7
    available: bool = False


@dataclass
class AppTile:
    id: str
    title: str
    subtitle: str
    command: tuple[str, ...]
    icon: str = "application-x-executable-symbolic"


@dataclass
class UiModel:
    session: SessionSnapshot = field(default_factory=SessionSnapshot)
    usb: UsbStatus = field(default_factory=UsbStatus)
    cert: CertReport = field(default_factory=CertReport)
    cars: list[SavedCar] = field(default_factory=list)
    devices: list[BluetoothDevice] = field(default_factory=list)
    scanning: bool = False
    auto_connect_usb: bool = False
    now_playing: NowPlaying = field(default_factory=NowPlaying)
