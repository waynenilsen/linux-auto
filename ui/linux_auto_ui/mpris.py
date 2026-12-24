# SPDX-License-Identifier: MIT
"""MPRIS Now Playing + car volume helpers (D-Bus optional, injectable)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace

from .cli import CliResult
from .state import NowPlaying

MPRIS_PREFIX = "org.mpris.MediaPlayer2."


class MprisBus:
    """Minimal session-bus surface so tests do not need a real D-Bus."""

    def list_names(self) -> list[str]:
        return []

    def get(self, name: str, method: str, *args: object) -> object:
        raise KeyError(name)


def snapshot_from_metadata(
    identity: str,
    metadata: dict[str, object],
    playback: str = "Paused",
    *,
    can_go_next: bool = True,
    can_go_previous: bool = True,
    volume: float = 0.7,
) -> NowPlaying:
    title = str(metadata.get("xesam:title") or metadata.get("title") or "")
    artist_raw = metadata.get("xesam:artist") or metadata.get("artist") or ""
    if isinstance(artist_raw, (list, tuple)):
        artist = ", ".join(str(a) for a in artist_raw if a)
    else:
        artist = str(artist_raw)
    album = str(metadata.get("xesam:album") or metadata.get("album") or "")
    playing = playback.lower() == "playing"
    return NowPlaying(
        identity=identity,
        title=title or identity or "Nothing playing",
        artist=artist,
        album=album,
        playing=playing,
        can_play=True,
        can_pause=True,
        can_go_next=can_go_next,
        can_go_previous=can_go_previous,
        volume=max(0.0, min(float(volume), 1.0)),
        available=True,
    )


def pick_player(names: Sequence[str]) -> str:
    players = [n for n in names if n.startswith(MPRIS_PREFIX)]
    if not players:
        return ""
    preferred = ("spotify", "rhythmbox", "amberol", "elisa", "vlc", "mpv", "chromium")
    for needle in preferred:
        for name in players:
            if needle in name.lower():
                return name
    return players[0]


def identity_from_name(bus_name: str) -> str:
    if bus_name.startswith(MPRIS_PREFIX):
        tail = bus_name[len(MPRIS_PREFIX) :]
        return tail.split(".")[0].replace("_", " ").title() or "Media"
    return bus_name or "Media"


def demo_now_playing() -> NowPlaying:
    return NowPlaying(
        identity="Linux Auto",
        title="Night Drive",
        artist="Omarchy Radio",
        album="Car Mix",
        playing=True,
        available=True,
        volume=0.72,
    )


def clamp_volume(value: float) -> float:
    return max(0.0, min(value, 1.0))


def volume_command(backend: str, value: float, sink: str = "linux_auto_sink") -> list[str]:
    pct = int(round(clamp_volume(value) * 100))
    if backend == "pipewire":
        return ["wpctl", "set-volume", f"{sink}", f"{pct}%"]
    if backend == "pulse":
        return ["pactl", "set-sink-volume", sink, f"{pct}%"]
    return ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{pct}%"]


def parse_volume_percent(text: str, default: float = 0.7) -> float:
    raw = (text or "").strip().replace("%", "")
    try:
        value = float(raw.split()[0])
    except (ValueError, IndexError):
        return default
    if value > 1.5:
        value = value / 100.0
    return clamp_volume(value)


class MediaController:
    def __init__(
        self,
        bus: MprisBus | None = None,
        runner: Callable[[Sequence[str], float | None], CliResult] | None = None,
        demo: NowPlaying | None = None,
    ) -> None:
        self.bus = bus
        self.runner = runner
        self.demo = demo
        self._player = ""

    def snapshot(self) -> NowPlaying:
        if self.demo is not None:
            return self.demo
        if self.bus is None:
            return NowPlaying()
        try:
            names = self.bus.list_names()
        except Exception:
            return NowPlaying()
        name = pick_player(names)
        if not name:
            return NowPlaying()
        self._player = name
        try:
            metadata = self.bus.get(name, "Metadata")
            playback = str(self.bus.get(name, "PlaybackStatus") or "Paused")
            volume = float(self.bus.get(name, "Volume") or 0.7)
            can_next = bool(self.bus.get(name, "CanGoNext"))
            can_prev = bool(self.bus.get(name, "CanGoPrevious"))
        except Exception:
            return NowPlaying(identity=identity_from_name(name), available=False)
        if not isinstance(metadata, dict):
            metadata = {}
        return snapshot_from_metadata(
            identity_from_name(name),
            metadata,
            playback,
            can_go_next=can_next,
            can_go_previous=can_prev,
            volume=volume,
        )

    def play_pause(self, now: NowPlaying) -> NowPlaying:
        playing = not now.playing
        return replace(now, playing=playing, available=True)

    def next_track(self, now: NowPlaying) -> NowPlaying:
        return now

    def previous_track(self, now: NowPlaying) -> NowPlaying:
        return now

    def set_volume(self, now: NowPlaying, value: float, backend: str = "auto") -> NowPlaying:
        volume = clamp_volume(value)
        if self.runner is not None:
            argv = volume_command("pipewire" if backend == "auto" else backend, volume)
            self.runner(argv, 4)
        return replace(now, volume=volume)
