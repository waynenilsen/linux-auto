# SPDX-License-Identifier: MIT
"""Thin wrapper around the linux-auto CLI (injectable for tests)."""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass

Runner = Callable[[Sequence[str], float | None], "CliResult"]


@dataclass(frozen=True)
class CliResult:
    code: int
    stdout: str
    stderr: str

    @property
    def text(self) -> str:
        return self.stdout if self.stdout.strip() else self.stderr

    @property
    def ok(self) -> bool:
        return self.code == 0


def default_binary() -> str:
    override = os.environ.get("LINUX_AUTO_BIN", "").strip()
    if override:
        return override
    found = shutil.which("linux-auto")
    if found:
        return found
    here = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "linux-auto"))
    if os.path.isfile(here) and os.access(here, os.X_OK):
        return here
    return "linux-auto"


def _run_subprocess(argv: Sequence[str], timeout: float | None) -> CliResult:
    try:
        proc = subprocess.run(
            list(argv),
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return CliResult(proc.returncode, proc.stdout or "", proc.stderr or "")
    except FileNotFoundError as exc:
        return CliResult(127, "", str(exc))
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode() if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return CliResult(124, out, err or "timed out")


class LinuxAutoCli:
    def __init__(self, binary: str | None = None, runner: Runner | None = None) -> None:
        self.binary = binary or default_binary()
        self.runner = runner or _run_subprocess

    def run(self, args: Sequence[str], timeout: float | None = 20) -> CliResult:
        return self.runner([self.binary, *args], timeout)

    def usb_status(self) -> CliResult:
        return self.run(["usb-status"], timeout=8)

    def cert_status(self) -> CliResult:
        return self.run(["cert", "status"], timeout=8)

    def cert_import(self, cert: str, key: str, ca: str = "", allow_expired: bool = False) -> CliResult:
        args = ["cert", "import", "--cert", cert, "--key", key]
        if ca:
            args.extend(["--ca", ca])
        if allow_expired:
            args.append("--allow-expired-cert")
        return self.run(args, timeout=20)

    def cert_clear(self) -> CliResult:
        return self.run(["cert", "clear"], timeout=8)

    def session_args(
        self,
        transport: str,
        *,
        bt: str = "",
        channel: int = 1,
        audio: str = "auto",
        audio_codec: str = "auto",
        backend: str = "auto",
        cert_mode: str = "self-signed",
        allow_expired: bool = False,
        usb_mode: str = "auto",
    ) -> list[str]:
        args: list[str]
        if transport == "wireless":
            args = ["wireless", "--bt", bt, "--channel", str(channel)]
        else:
            args = ["usb", "--mode", usb_mode]
        args.extend(
            [
                "--audio",
                audio,
                "--audio-codec",
                audio_codec,
                "--backend",
                backend,
                "--cert-mode",
                cert_mode,
            ]
        )
        if allow_expired:
            args.append("--allow-expired-cert")
        return args


class BluetoothCli:
    def __init__(self, runner: Runner | None = None, binary: str = "bluetoothctl") -> None:
        self.binary = binary
        self.runner = runner or _run_subprocess

    def run(self, args: Sequence[str], timeout: float | None = 8) -> CliResult:
        return self.runner([self.binary, *args], timeout)

    def devices(self) -> CliResult:
        return self.run(["devices"], timeout=6)

    def paired(self) -> CliResult:
        return self.run(["devices", "Paired"], timeout=6)

    def scan(self, seconds: int = 8) -> CliResult:
        # bluetoothctl --timeout N scan on prints discovered devices.
        return self.runner([self.binary, "--timeout", str(seconds), "scan", "on"], timeout=seconds + 4)
