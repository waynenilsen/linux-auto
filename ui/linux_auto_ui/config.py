# SPDX-License-Identifier: MIT
"""Persist companion settings under $XDG_CONFIG_HOME/linux-auto/ui.json."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .bluetooth import normalize_address
from .state import SavedCar, Transport

VALID_AUDIO = ("auto", "pipewire", "pulse", "none")
VALID_CODEC = ("auto", "pcm", "aac")
VALID_BACKEND = ("auto", "wayland", "x11")
VALID_CERT_MODE = ("self-signed", "custom")


def config_dir(xdg_config: str | None = None, home: str | None = None) -> Path:
    xdg = xdg_config if xdg_config is not None else os.environ.get("XDG_CONFIG_HOME", "")
    if xdg:
        return Path(xdg) / "linux-auto"
    base = home if home is not None else os.environ.get("HOME", "/tmp")
    return Path(base) / ".config" / "linux-auto"


def config_path(xdg_config: str | None = None, home: str | None = None) -> Path:
    return config_dir(xdg_config, home) / "ui.json"


@dataclass
class UiConfig:
    transport: str = Transport.USB.value
    audio: str = "auto"
    audio_codec: str = "auto"
    backend: str = "auto"
    cert_mode: str = "self-signed"
    allow_expired_cert: bool = False
    auto_connect_usb: bool = False
    wireless_channel: int = 1
    last_car: str = ""
    saved_cars: list[SavedCar] = field(default_factory=list)

    def transport_enum(self) -> Transport:
        return Transport.WIRELESS if self.transport == Transport.WIRELESS.value else Transport.USB

    def normalized(self) -> "UiConfig":
        cars = []
        seen: set[str] = set()
        for car in self.saved_cars:
            addr = normalize_address(car.address)
            if not addr or addr in seen:
                continue
            seen.add(addr)
            name = (car.name or "").strip() or addr
            channel = car.channel if car.channel > 0 else 1
            cars.append(SavedCar(name=name, address=addr, channel=channel))
        last = normalize_address(self.last_car)
        if last and last not in seen:
            last = cars[0].address if cars else ""
        return UiConfig(
            transport=self.transport if self.transport in {t.value for t in Transport} else Transport.USB.value,
            audio=self.audio if self.audio in VALID_AUDIO else "auto",
            audio_codec=self.audio_codec if self.audio_codec in VALID_CODEC else "auto",
            backend=self.backend if self.backend in VALID_BACKEND else "auto",
            cert_mode=self.cert_mode if self.cert_mode in VALID_CERT_MODE else "self-signed",
            allow_expired_cert=bool(self.allow_expired_cert),
            auto_connect_usb=bool(self.auto_connect_usb),
            wireless_channel=self.wireless_channel if self.wireless_channel > 0 else 1,
            last_car=last,
            saved_cars=cars,
        )


def _car_from_obj(raw: object) -> SavedCar | None:
    if not isinstance(raw, dict):
        return None
    address = normalize_address(str(raw.get("address", "")))
    if not address:
        return None
    try:
        channel = int(raw.get("channel", 1) or 1)
    except (TypeError, ValueError):
        channel = 1
    name = str(raw.get("name", "") or "").strip()
    return SavedCar(name=name or address, address=address, channel=channel)


def load(path: Path | None = None) -> UiConfig:
    target = path or config_path()
    if not target.is_file():
        return UiConfig().normalized()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return UiConfig().normalized()
    if not isinstance(data, dict):
        return UiConfig().normalized()
    cars = []
    for item in data.get("saved_cars", []):
        car = _car_from_obj(item)
        if car is not None:
            cars.append(car)
    cfg = UiConfig(
        transport=str(data.get("transport", Transport.USB.value)),
        audio=str(data.get("audio", "auto")),
        audio_codec=str(data.get("audio_codec", "auto")),
        backend=str(data.get("backend", "auto")),
        cert_mode=str(data.get("cert_mode", "self-signed")),
        allow_expired_cert=bool(data.get("allow_expired_cert", False)),
        auto_connect_usb=bool(data.get("auto_connect_usb", False)),
        wireless_channel=int(data.get("wireless_channel", 1) or 1),
        last_car=str(data.get("last_car", "")),
        saved_cars=cars,
    )
    return cfg.normalized()


def save(cfg: UiConfig, path: Path | None = None) -> Path:
    target = path or config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(cfg.normalized())
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(target)
    return target


def upsert_car(cfg: UiConfig, car: SavedCar) -> UiConfig:
    addr = normalize_address(car.address)
    if not addr:
        return cfg.normalized()
    cars = [c for c in cfg.saved_cars if c.address != addr]
    cars.insert(0, SavedCar(name=car.name or addr, address=addr, channel=car.channel or 1))
    cfg.saved_cars = cars
    cfg.last_car = addr
    return cfg.normalized()


def remove_car(cfg: UiConfig, address: str) -> UiConfig:
    addr = normalize_address(address)
    cfg.saved_cars = [c for c in cfg.saved_cars if c.address != addr]
    if cfg.last_car == addr:
        cfg.last_car = cfg.saved_cars[0].address if cfg.saved_cars else ""
    return cfg.normalized()
