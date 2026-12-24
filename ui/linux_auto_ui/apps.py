# SPDX-License-Identifier: MIT
"""Car-shell app catalog: Maps, Phone, Messages, and a launcher list."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from .state import AppTile

# Fallback argv only. Live launches go through car_launch.py so Phone/Messages
# get --car / D-Bus open-car-window and Maps gets --new-window.
DEFAULT_APPS = (
    AppTile(
        id="maps",
        title="Maps",
        subtitle="Navigation",
        command=("gnome-maps", "--new-window"),
        icon="map-symbolic",
    ),
    AppTile(
        id="phone",
        title="Phone",
        subtitle="Calls",
        command=("omaphone", "--car"),
        icon="call-start-symbolic",
    ),
    AppTile(
        id="messages",
        title="Messages",
        subtitle="Texts",
        command=("omamessages", "--car"),
        icon="chat-symbolic",
    ),
    AppTile(
        id="media",
        title="Now Playing",
        subtitle="In the car",
        command=(),
        icon="multimedia-player-symbolic",
    ),
)


def resolve_command(command: tuple[str, ...], *, which: callable | None = None) -> tuple[str, ...] | None:
    if not command:
        return None
    finder = which or shutil.which
    path = finder(command[0])
    if not path:
        return None
    return (path, *command[1:])


def installed_apps(tiles: tuple[AppTile, ...] = DEFAULT_APPS, *, which: callable | None = None) -> list[AppTile]:
    out: list[AppTile] = []
    for tile in tiles:
        if not tile.command:
            out.append(tile)
            continue
        resolved = resolve_command(tile.command, which=which)
        if resolved is not None:
            out.append(AppTile(tile.id, tile.title, tile.subtitle, resolved, tile.icon))
    return out


def parse_desktop_name(text: str) -> str:
    name = ""
    for line in text.splitlines():
        if line.startswith("Name=") and not name:
            name = line.split("=", 1)[1].strip()
        if line.startswith("Name[en]="):
            name = line.split("=", 1)[1].strip()
    return name


def parse_desktop_exec(text: str) -> tuple[str, ...]:
    for line in text.splitlines():
        if line.startswith("Exec="):
            raw = line.split("=", 1)[1].strip()
            parts = []
            for tok in raw.split():
                if tok.startswith("%"):
                    continue
                parts.append(tok)
            return tuple(parts)
    return ()


def desktop_hidden(text: str) -> bool:
    blob = text.lower()
    return "nodisplay=true" in blob or "hidden=true" in blob


def load_launcher_tiles(directories: list[Path] | None = None, limit: int = 12) -> list[AppTile]:
    dirs = directories or _default_desktop_dirs()
    tiles: list[AppTile] = []
    seen: set[str] = set()
    for folder in dirs:
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.desktop")):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if desktop_hidden(text):
                continue
            exe = parse_desktop_exec(text)
            if not exe:
                continue
            key = exe[0]
            if key in seen:
                continue
            seen.add(key)
            name = parse_desktop_name(text) or path.stem
            tiles.append(
                AppTile(
                    id=path.stem,
                    title=name,
                    subtitle="App",
                    command=exe,
                    icon="application-x-executable-symbolic",
                )
            )
            if len(tiles) >= limit:
                return tiles
    return tiles


def _default_desktop_dirs() -> list[Path]:
    dirs: list[Path] = []
    data_home = os.environ.get("XDG_DATA_HOME", "")
    if data_home:
        dirs.append(Path(data_home) / "applications")
    home = os.environ.get("HOME", "")
    if home:
        dirs.append(Path(home) / ".local/share/applications")
    data_dirs = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share")
    for item in data_dirs.split(":"):
        if item:
            dirs.append(Path(item) / "applications")
    return dirs
