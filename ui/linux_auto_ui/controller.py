# SPDX-License-Identifier: MIT
"""GTK-free session controller: state machine, CLI bridge, persistence."""

from __future__ import annotations

import os
import signal
import subprocess
from collections.abc import Callable
from pathlib import Path

from . import SINK_NAME
from .bluetooth import merge_device_lists, normalize_address, parse_devices, rank_devices
from .certs import parse_status_lines
from .cli import BluetoothCli, LinuxAutoCli
from .config import UiConfig, load as load_config, remove_car, save as save_config, upsert_car
from .events import DaemonEvent, friendly_cli_error, parse_event_line
from .state import (
    BluetoothDevice,
    CertReport,
    ConnectionState,
    SavedCar,
    SessionSnapshot,
    Transport,
    UiModel,
    UsbStatus,
)
from .usb import parse_usb_status

Listener = Callable[[UiModel], None]


class SessionController:
    def __init__(
        self,
        cli: LinuxAutoCli | None = None,
        bluetooth: BluetoothCli | None = None,
        config: UiConfig | None = None,
        config_path: Path | None = None,
        popen: Callable[..., object] | None = None,
    ) -> None:
        self.cli = cli or LinuxAutoCli()
        self.bluetooth = bluetooth or BluetoothCli()
        self.config_path = config_path
        self.cfg = (config or load_config(config_path)).normalized()
        self.model = UiModel(
            session=SessionSnapshot(transport=self.cfg.transport_enum()),
            auto_connect_usb=self.cfg.auto_connect_usb,
            cars=list(self.cfg.saved_cars),
        )
        self._listeners: list[Listener] = []
        self._proc: subprocess.Popen[str] | None = None
        self._popen = popen or subprocess.Popen

    def subscribe(self, fn: Listener) -> None:
        self._listeners.append(fn)

    def _emit(self) -> None:
        for fn in list(self._listeners):
            fn(self.model)

    def persist(self) -> None:
        self.cfg.transport = self.model.session.transport.value
        self.cfg.auto_connect_usb = self.model.auto_connect_usb
        self.cfg.saved_cars = list(self.model.cars)
        save_config(self.cfg, self.config_path)

    def set_transport(self, transport: Transport) -> None:
        self.model.session.transport = transport
        self.cfg.transport = transport.value
        self.persist()
        self._emit()

    def set_audio(self, audio: str, codec: str | None = None, backend: str | None = None) -> None:
        if audio:
            self.cfg.audio = audio
        if codec:
            self.cfg.audio_codec = codec
        if backend:
            self.cfg.backend = backend
        self.persist()
        self._emit()

    def set_auto_connect_usb(self, enabled: bool) -> None:
        self.model.auto_connect_usb = enabled
        self.cfg.auto_connect_usb = enabled
        self.persist()
        self._emit()

    def set_cert_mode(self, mode: str) -> None:
        self.cfg.cert_mode = mode
        self.persist()
        self._emit()

    def apply_event(self, event: DaemonEvent) -> SessionSnapshot:
        snap = self.model.session
        state = event.state
        if state is not None and event.name != "audio":
            snap.state = state
        if event.name == "audio" and snap.state == ConnectionState.HEADUNIT:
            snap.state = ConnectionState.CONNECTED
        width = event.get_int("width")
        height = event.get_int("height")
        fps = event.get_int("fps")
        if width:
            snap.width = width
        if height:
            snap.height = height
        if fps:
            snap.fps = fps
        codec = event.get("codec") or event.get("pref")
        if codec and codec not in {"auto"}:
            snap.codec = codec
        backend = event.get("backend")
        if backend:
            snap.audio_backend = backend
        sink = event.get("sink")
        if sink:
            snap.sink = sink
        elif event.name in {"connected", "audio"} and not snap.sink:
            snap.sink = SINK_NAME
        bt = event.get("bt")
        if bt:
            snap.bt_address = normalize_address(bt) or bt
        if event.name == "error":
            snap.state = ConnectionState.ERROR
            snap.error = friendly_cli_error(event.get("message") or event.get("error"))
        if event.name == "connected" and not snap.codec:
            snap.codec = event.get("codec") or "pcm"
        self.model.session = snap
        self._emit()
        return snap

    def apply_line(self, line: str) -> SessionSnapshot | None:
        event = parse_event_line(line)
        if event is None:
            return None
        return self.apply_event(event)

    def refresh_usb(self) -> UsbStatus:
        result = self.cli.usb_status()
        status = parse_usb_status(result.text)
        self.model.usb = status
        if (
            self.model.auto_connect_usb
            and status.ready
            and self.model.session.transport is Transport.USB
            and not self.model.session.state.is_active
        ):
            self.connect()
        self._emit()
        return status

    def refresh_cert(self) -> CertReport:
        result = self.cli.cert_status()
        report = parse_status_lines(result.text)
        self.model.cert = report
        self._emit()
        return report

    def import_cert(self, cert: str, key: str, ca: str = "", allow_expired: bool | None = None) -> CertReport:
        allow = self.cfg.allow_expired_cert if allow_expired is None else allow_expired
        result = self.cli.cert_import(cert, key, ca, allow_expired=allow)
        if not result.ok:
            report = parse_status_lines(result.text)
            if report.kind.value == "missing":
                report.error = friendly_cli_error(result.text)
            self.model.cert = report
            self._emit()
            return report
        self.cfg.cert_mode = "custom"
        self.persist()
        return self.refresh_cert()

    def clear_cert(self) -> CertReport:
        self.cli.cert_clear()
        self.cfg.cert_mode = "self-signed"
        self.persist()
        return self.refresh_cert()

    def scan_cars(self) -> list[BluetoothDevice]:
        self.model.scanning = True
        self._emit()
        devices = parse_devices(self.bluetooth.devices().stdout)
        paired = parse_devices(self.bluetooth.paired().stdout, paired=True)
        scanned = parse_devices(self.bluetooth.scan().stdout)
        merged = rank_devices(merge_device_lists(devices, paired, scanned), self.model.cars)
        self.model.devices = merged
        self.model.scanning = False
        self._emit()
        return merged

    def save_car(self, car: SavedCar) -> None:
        self.cfg = upsert_car(self.cfg, car)
        self.model.cars = list(self.cfg.saved_cars)
        self.persist()
        self._emit()

    def forget_car(self, address: str) -> None:
        self.cfg = remove_car(self.cfg, address)
        self.model.cars = list(self.cfg.saved_cars)
        self.persist()
        self._emit()

    def selected_car(self) -> SavedCar | None:
        last = normalize_address(self.cfg.last_car)
        for car in self.model.cars:
            if car.address == last:
                return car
        return self.model.cars[0] if self.model.cars else None

    def connect_argv(self) -> list[str]:
        car = self.selected_car()
        bt = car.address if car else ""
        channel = car.channel if car else self.cfg.wireless_channel
        return self.cli.session_args(
            self.model.session.transport.value,
            bt=bt,
            channel=channel,
            audio=self.cfg.audio,
            audio_codec=self.cfg.audio_codec,
            backend=self.cfg.backend,
            cert_mode=self.cfg.cert_mode,
            allow_expired=self.cfg.allow_expired_cert,
        )

    def connect(self) -> bool:
        if self.model.session.state.is_active:
            return True
        if self.model.session.transport is Transport.WIRELESS and self.selected_car() is None:
            self.model.session.state = ConnectionState.ERROR
            self.model.session.error = "Pick a car from the scanner, then tap Connect."
            self._emit()
            return False
        argv = [self.cli.binary, *self.connect_argv()]
        self.model.session.error = ""
        if self.model.session.transport is Transport.USB:
            self.model.session.state = ConnectionState.WAITING_USB
        else:
            car = self.selected_car()
            self.model.session.state = ConnectionState.CONNECTING_WIRELESS
            self.model.session.bt_address = car.address if car else ""
        self._emit()
        try:
            self._proc = self._popen(  # type: ignore[assignment]
                argv,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
        except FileNotFoundError:
            self.model.session.state = ConnectionState.ERROR
            self.model.session.error = friendly_cli_error("linux-auto not found")
            self._emit()
            return False
        return True

    def ingest_stdout(self, chunk: str) -> None:
        for line in chunk.splitlines():
            self.apply_line(line)

    def child_exited(self, code: int, tail: str = "") -> None:
        self._proc = None
        if tail:
            self.ingest_stdout(tail)
        if code not in (0, None) and self.model.session.state != ConnectionState.ERROR:
            self.model.session.state = ConnectionState.ERROR
            self.model.session.error = friendly_cli_error(f"error {code}" if code else tail)
        elif self.model.session.state.is_active:
            self.model.session.state = ConnectionState.IDLE
        self._emit()

    def disconnect(self) -> None:
        from .car_launch import close_car_windows

        # First: an app that still has a window on the car screen exits with it.
        close_car_windows()
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.send_signal(signal.SIGTERM)
            except (OSError, ProcessLookupError, AttributeError):
                pass
        self.model.session.state = ConnectionState.IDLE
        self.model.session.error = ""
        self._emit()

    def test_display_argv(self) -> list[str]:
        return [self.cli.binary, "listen", "--bind", "127.0.0.1", "--port", "5277", "--backend", self.cfg.backend, "--audio", "none"]

    def route_audio_argv(self) -> list[str]:
        sink = SINK_NAME
        if self.cfg.audio == "pulse":
            return ["pactl", "set-default-sink", sink]
        return ["wpctl", "set-default-sink", sink]


def demo_model(width: int = 800, height: int = 480) -> UiModel:
    """Populated model for screenshots and car-shell demos."""
    from .state import CertStatusKind, NowPlaying

    return UiModel(
        session=SessionSnapshot(
            state=ConnectionState.CONNECTED,
            transport=Transport.WIRELESS,
            width=width,
            height=height,
            fps=30,
            codec="aac",
            audio_backend="pipewire",
            sink=SINK_NAME,
            bt_address="AA:BB:CC:11:22:33",
        ),
        usb=UsbStatus(udc=True, accessory=False, plugged=True, hint="USB-C accessory path is ready."),
        cert=CertReport(
            kind=CertStatusKind.VALID,
            imported=True,
            mode="custom",
            subject="CN=linux-auto-phone",
            issuer="CN=Example Car CA",
            not_after="2028-04-12",
            days_remaining=470,
            key_match=True,
            hint="This identity will be presented to the car.",
        ),
        cars=[
            SavedCar(name="Family Touring", address="AA:BB:CC:11:22:33"),
            SavedCar(name="Weekend Hatch", address="DE:AD:BE:EF:00:01"),
        ],
        devices=[
            BluetoothDevice(address="AA:BB:CC:11:22:33", name="Family Touring", paired=True),
            BluetoothDevice(address="DE:AD:BE:EF:00:01", name="Weekend Hatch", paired=True),
            BluetoothDevice(address="11:22:33:44:55:66", name="Pixel Buds", paired=True),
        ],
        auto_connect_usb=True,
        now_playing=NowPlaying(
            identity="Linux Auto",
            title="Night Drive",
            artist="Omarchy Radio",
            album="Car Mix",
            playing=True,
            available=True,
            volume=0.72,
        ),
    )
