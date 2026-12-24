# SPDX-License-Identifier: MIT
"""Headless GTK4 window capture via X11 `import` (preferred) or GSK."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path


def capture_window_png(
    window: object,
    path: str,
    timeout_ms: int = 700,
    width: int = 0,
    height: int = 0,
) -> None:
    from gi.repository import GLib, Gtk, Graphene  # type: ignore

    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    captured = {"ok": False, "error": "", "tries": 0}

    def _quit() -> bool:
        app = window.get_application()
        if app is not None:
            app.quit()
        return False

    def _finish(ok: bool) -> bool:
        captured["ok"] = ok
        GLib.timeout_add(80, _quit)
        return False

    def _do() -> bool:
        captured["tries"] += 1
        try:
            window.queue_allocate()
            window.queue_draw()
            if _capture_x11(window, dest):
                if not _png_is_mostly_empty(dest):
                    return _finish(True)
            native = window.get_native()
            renderer = native.get_renderer() if native is not None else None
            aw = int(window.get_allocated_width() or window.get_width() or 0)
            ah = int(window.get_allocated_height() or window.get_height() or 0)
            if (aw < 80 or ah < 80 or renderer is None) and captured["tries"] < 24:
                return True
            w = aw if aw >= 80 else (width or 412)
            h = ah if ah >= 80 else (height or 915)
            paintable = Gtk.WidgetPaintable.new(window)
            snapshot = Gtk.Snapshot.new()
            paintable.snapshot(snapshot, float(w), float(h))
            node = snapshot.to_node()
            if renderer is None or node is None:
                if captured["tries"] < 24:
                    return True
                return _finish(dest.is_file())
            rect = Graphene.Rect()
            rect.init(0, 0, float(w), float(h))
            texture = renderer.render_texture(node, rect)
            texture.save_to_png(str(dest))
            if _png_is_mostly_empty(dest) and captured["tries"] < 24:
                return True
            return _finish(dest.is_file() and dest.stat().st_size > 0)
        except Exception as exc:  # pragma: no cover - exercised in screenshot runs
            captured["error"] = str(exc)
            if captured["tries"] < 24:
                return True
        return _finish(dest.is_file())

    GLib.timeout_add(max(timeout_ms, 250), _do)


def _capture_x11(window: object, dest: Path) -> bool:
    if not shutil.which("import"):
        return False
    try:
        import gi

        gi.require_version("GdkX11", "4.0")
        from gi.repository import GdkX11  # type: ignore
    except Exception:
        return False
    native = window.get_native() if hasattr(window, "get_native") else None
    surface = native.get_surface() if native is not None else None
    if surface is None:
        return False
    try:
        xid = GdkX11.X11Surface.get_xid(surface)
    except Exception:
        return False
    try:
        proc = subprocess.run(
            ["import", "-window", str(xid), str(dest)],
            check=False,
            capture_output=True,
            timeout=4,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0 and dest.is_file() and dest.stat().st_size > 0


def _png_is_mostly_empty(path: Path) -> bool:
    try:
        from gi.repository import GdkPixbuf  # type: ignore

        pix = GdkPixbuf.Pixbuf.new_from_file(str(path))
    except Exception:
        return False
    width = pix.get_width()
    height = pix.get_height()
    n_ch = pix.get_n_channels()
    rowstride = pix.get_rowstride()
    raw = pix.get_pixels()
    lit = 0
    samples = 0
    step_x = max(1, width // 40)
    step_y = max(1, height // 40)
    for y in range(0, height, step_y):
        row = y * rowstride
        for x in range(0, width, step_x):
            i = row + x * n_ch
            samples += 1
            r = raw[i]
            g = raw[i + 1]
            b = raw[i + 2]
            if r + g + b > 40:
                lit += 1
    return samples > 0 and (lit / samples) < 0.08


def schedule(fn: Callable[[], None], delay_ms: int = 80) -> None:
    from gi.repository import GLib  # type: ignore

    GLib.timeout_add(delay_ms, lambda: (fn(), False)[1])
