# SPDX-License-Identifier: MIT
"""Optional ctypes bridge to liblinux_auto. Falls back cleanly when absent."""

from __future__ import annotations

import ctypes
import os
from pathlib import Path


def library_path() -> str:
    override = os.environ.get("LINUX_AUTO_LIB", "").strip()
    if override:
        return override
    here = Path(__file__).resolve().parents[2] / "lib" / "liblinux_auto.so"
    if here.is_file():
        return str(here)
    return "liblinux_auto.so"


def load(path: str | None = None) -> ctypes.CDLL | None:
    target = path or library_path()
    try:
        lib = ctypes.CDLL(target)
    except OSError:
        return None
    try:
        lib.la_version.restype = ctypes.c_char_p
        lib.la_abi_version.restype = ctypes.c_uint32
        lib.la_error_string.argtypes = [ctypes.c_int32]
        lib.la_error_string.restype = ctypes.c_char_p
    except AttributeError:
        return None
    return lib


def version(lib: ctypes.CDLL | None = None) -> str:
    handle = lib if lib is not None else load()
    if handle is None:
        return ""
    raw = handle.la_version()
    if not raw:
        return ""
    return raw.decode("utf-8", "replace")


def abi_version(lib: ctypes.CDLL | None = None) -> int:
    handle = lib if lib is not None else load()
    if handle is None:
        return 0
    return int(handle.la_abi_version())


def error_string(code: int, lib: ctypes.CDLL | None = None) -> str:
    handle = lib if lib is not None else load()
    if handle is None:
        return ""
    raw = handle.la_error_string(int(code))
    if not raw:
        return ""
    return raw.decode("utf-8", "replace")
