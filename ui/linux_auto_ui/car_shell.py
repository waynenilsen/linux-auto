# SPDX-License-Identifier: MIT
"""Landscape car viewport shell for 800x480 and 1280x720 head units."""

from __future__ import annotations

import os
import subprocess
from datetime import datetime

from . import APP_ID_CAR, APP_NAME, SINK_DESC
from .apps import DEFAULT_APPS, installed_apps, load_launcher_tiles
from .car_launch import launch_car_app
from .car_layout import layout_for
from .controller import demo_model
from .icons import RAIL_ICONS, load_image
from .mpris import MediaController, demo_now_playing
from .state import AppTile, ConnectionState, NowPlaying, UiModel
from .theme import CAR_CSS


def _gi():
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gio, GLib, Gtk, Pango

    return Adw, Gio, GLib, Gtk, Pango


class CarShellApplication:
    def __init__(
        self,
        *,
        width: int = 1280,
        height: int = 720,
        demo: bool = False,
        screenshot: str = "",
        screenshot_path: str = "",
        model: UiModel | None = None,
        media: MediaController | None = None,
        launcher: list[AppTile] | None = None,
    ) -> None:
        Adw, Gio, GLib, Gtk, Pango = _gi()
        self.Adw, self.Gio, self.GLib, self.Gtk, self.Pango = Adw, Gio, GLib, Gtk, Pango
        self.layout = layout_for(width, height)
        self.demo = demo
        self.screenshot = screenshot
        self.screenshot_path = screenshot_path
        self.model = model or (
            demo_model(width=self.layout.width, height=self.layout.height) if demo else UiModel()
        )
        self.media = media or MediaController(demo=demo_now_playing() if demo else None)
        self.model.now_playing = self.media.snapshot()
        self.apps = installed_apps()
        self.launcher = launcher if launcher is not None else load_launcher_tiles()
        self.window = None
        self.stack = None
        self._clock = None
        self._rail_buttons: dict[str, object] = {}
        # The shell shares the user's bus. A preview on the phone must not take
        # over the launch meant for the car screen.
        self.app = Adw.Application(application_id=APP_ID_CAR, flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.app.connect("activate", self._on_activate)

    def run(self, argv: list[str] | None = None) -> int:
        import sys

        return self.app.run(argv if argv is not None else sys.argv)

    def _css(self) -> None:
        Gtk = self.Gtk
        provider = Gtk.CssProvider()
        provider.load_from_data(CAR_CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_display(
            self.window.get_display(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )
        self.Adw.StyleManager.get_default().set_color_scheme(self.Adw.ColorScheme.FORCE_DARK)

    def _on_activate(self, _app) -> None:
        Adw, _, GLib, Gtk, _ = self.Adw, self.Gio, self.GLib, self.Gtk, self.Pango
        win = Gtk.ApplicationWindow(application=self.app, title=f"{APP_NAME} Car")
        win.set_default_size(self.layout.width, self.layout.height)
        win.set_size_request(self.layout.width, self.layout.height)
        win.set_resizable(False)
        win.add_css_class("car-shell")
        if self.layout.height <= 520:
            win.add_css_class("compact")
        win.set_decorated(False)
        # Hidden header so Adwaita CSD chrome cannot grow a 800x480 HU viewport.
        bar = Gtk.HeaderBar()
        bar.set_show_title_buttons(False)
        bar.set_visible(False)
        win.set_titlebar(bar)
        self.window = win
        self._css()

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        root.append(self._rail())
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(
            Gtk.StackTransitionType.NONE if self.screenshot else Gtk.StackTransitionType.CROSSFADE
        )
        self.stack.set_hexpand(True)
        self.stack.add_named(self._home(), "home")
        self.stack.add_named(self._app_placeholder("maps", "Maps", "Navigation fills the car screen when gnome-maps is installed."), "maps")
        self.stack.add_named(self._app_placeholder("phone", "Phone", "Calls from omaphone land here — large targets, no keyboard."), "phone")
        self.stack.add_named(self._app_placeholder("messages", "Messages", "omamessages opens as a glanceable conversation list."), "messages")
        self.stack.add_named(self._media(), "media")
        self.stack.add_named(self._launcher(), "launcher")
        root.append(self.stack)
        win.set_child(root)
        self._tick_clock()
        GLib.timeout_add(15_000, self._tick_clock)
        win.present()
        if not self.screenshot:
            win.fullscreen()
        if self.screenshot:
            GLib.idle_add(self._run_screenshot)

    def _rail(self):
        Gtk = self.Gtk
        rail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self.layout.rail_gap)
        rail.add_css_class("car-rail")
        if self.layout.height <= 520:
            rail.add_css_class("compact")
        rail.set_size_request(self.layout.rail_width, self.layout.height)
        rail.set_vexpand(False)
        clock = Gtk.Label(label=datetime.now().strftime("%H:%M"))
        clock.add_css_class("clock-pill")
        clock.set_wrap(False)
        self._clock = clock
        rail.append(clock)
        items = (
            ("home", "Home", "user-home-symbolic"),
            ("maps", "Maps", "map-symbolic"),
            ("phone", "Phone", "call-start-symbolic"),
            ("messages", "SMS", "chat-symbolic"),
            ("media", "Now", "multimedia-player-symbolic"),
            ("launcher", "Apps", "view-app-grid-symbolic"),
        )
        compact = self.layout.height <= 520
        icon_px = 28 if compact else 26
        for tag, label, icon in items:
            btn = Gtk.Button()
            btn.set_size_request(self.layout.rail_button, self.layout.rail_button)
            btn.set_tooltip_text(label)
            icon_widget = load_image(Gtk, RAIL_ICONS.get(tag, icon), icon_px)
            if compact:
                btn.set_child(icon_widget)
            else:
                inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                inner.set_halign(Gtk.Align.CENTER)
                inner.set_valign(Gtk.Align.CENTER)
                inner.append(icon_widget)
                inner.append(Gtk.Label(label=label))
                btn.set_child(inner)
            btn.connect("clicked", lambda *_a, t=tag: self._goto(t))
            rail.append(btn)
            self._rail_buttons[tag] = btn
        rail.append(Gtk.Box(vexpand=True))
        status = Gtk.Label(label="AA", wrap=True)
        status.add_css_class("status-ok")
        self._widgets_status = status
        rail.append(status)
        self._sync_rail("home")
        return rail

    def _sync_rail(self, tag: str) -> None:
        for name, btn in self._rail_buttons.items():
            if name == tag:
                btn.add_css_class("suggested-action")
            else:
                btn.remove_css_class("suggested-action")

    def _card(self, kicker: str, title: str, body: str, action: str, tag: str):
        Gtk = self.Gtk
        card = Gtk.Button()
        card.add_css_class("car-card")
        card.set_hexpand(True)
        card.set_vexpand(True)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        k = Gtk.Label(label=kicker, xalign=0)
        k.add_css_class("card-kicker")
        t = Gtk.Label(label=title, xalign=0)
        t.add_css_class("card-title")
        t.set_wrap(True)
        b = Gtk.Label(label=body, xalign=0)
        b.add_css_class("card-body")
        b.set_wrap(True)
        inner.append(k)
        inner.append(t)
        inner.append(b)
        inner.append(Gtk.Box(vexpand=True))
        go = Gtk.Label(label=action, xalign=0)
        go.add_css_class("accent")
        inner.append(go)
        card.set_child(inner)
        card.connect("clicked", lambda *_: self._goto(tag))
        return card, t, b

    def _home(self):
        Gtk = self.Gtk
        grid = Gtk.Grid()
        grid.set_column_spacing(self.layout.card_gap)
        grid.set_row_spacing(self.layout.card_gap)
        grid.set_margin_top(self.layout.content_pad)
        grid.set_margin_bottom(self.layout.content_pad)
        grid.set_margin_start(self.layout.content_pad)
        grid.set_margin_end(self.layout.content_pad)
        maps, _, _ = self._card("Navigation", "Maps", "Glance the route. Tap for gnome-maps.", "Open maps", "maps")
        now = self.model.now_playing
        media, self._home_now_title, self._home_now_body = self._card(
            "Now playing",
            now.title or "Nothing playing",
            now.artist or SINK_DESC,
            "Controls",
            "media",
        )
        phone, _, _ = self._card("Calls", "Phone", "Large dialer via omaphone.", "Open phone", "phone")
        snap = self.model.session
        clock_body = snap.resolution_label if snap.width else "Ready for the car"
        status, self._home_clock_title, self._home_clock_body = self._card(
            "Status",
            datetime.now().strftime("%H:%M"),
            f"{snap.state.title} · {clock_body}",
            "Stay glanceable",
            "home",
        )
        for widget in (maps, media, phone, status):
            widget.set_size_request(self.layout.card_width, self.layout.card_height)
        grid.attach(maps, 0, 0, 1, 1)
        grid.attach(media, 1, 0, 1, 1)
        grid.attach(phone, 0, 1, 1, 1)
        grid.attach(status, 1, 1, 1, 1)
        return grid

    def _app_placeholder(self, app_id: str, title: str, body: str):
        Adw = self.Adw
        page = Adw.StatusPage(title=title, description=body, icon_name="open-menu-symbolic")
        btn = self.Gtk.Button(label=f"Launch {title}")
        btn.add_css_class("suggested-action")
        btn.add_css_class("media-btn")
        btn.set_halign(self.Gtk.Align.CENTER)
        btn.connect("clicked", lambda *_: self._launch(app_id))
        page.set_child(btn)
        return page

    def _media(self):
        Gtk = self.Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.set_hexpand(True)
        outer.set_vexpand(True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        box.add_css_class("media-stage")
        box.set_margin_top(self.layout.content_pad)
        box.set_margin_bottom(self.layout.content_pad)
        box.set_margin_start(self.layout.content_pad)
        box.set_margin_end(self.layout.content_pad)
        box.set_hexpand(True)
        box.set_vexpand(True)
        box.set_valign(Gtk.Align.FILL)
        kicker = Gtk.Label(label="NOW PLAYING")
        kicker.add_css_class("now-kicker")
        kicker.set_halign(Gtk.Align.CENTER)
        title = Gtk.Label(label=self.model.now_playing.title or "Nothing playing")
        title.add_css_class("now-title")
        title.set_wrap(True)
        title.set_justify(Gtk.Justification.CENTER)
        title.set_hexpand(True)
        artist = Gtk.Label(label=self.model.now_playing.artist or "Route audio to Linux Auto")
        artist.add_css_class("now-artist")
        artist.set_justify(Gtk.Justification.CENTER)
        artist.set_hexpand(True)
        self._np_title = title
        self._np_artist = artist
        transport = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=20)
        transport.set_halign(Gtk.Align.CENTER)
        btn_size = max(self.layout.rail_button, 88)
        prev_b = Gtk.Button()
        play_b = Gtk.Button()
        next_b = Gtk.Button()
        prev_b.set_child(load_image(Gtk, "prev", 36))
        play_b.set_child(load_image(Gtk, "pause" if self.model.now_playing.playing else "play", 36))
        next_b.set_child(load_image(Gtk, "next", 36))
        for btn in (prev_b, play_b, next_b):
            btn.add_css_class("media-btn")
            btn.set_size_request(btn_size, btn_size)
        prev_b.connect("clicked", lambda *_: self._media_prev())
        play_b.connect("clicked", lambda *_: self._media_toggle())
        next_b.connect("clicked", lambda *_: self._media_next())
        transport.append(prev_b)
        transport.append(play_b)
        transport.append(next_b)
        vol_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        vol_row.add_css_class("vol-row")
        vol_icon = load_image(Gtk, "volume", 28)
        vol_lbl = Gtk.Label(label="Car volume", xalign=0)
        vol = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 0.05)
        vol.set_value(self.model.now_playing.volume)
        vol.set_hexpand(True)
        vol.set_valign(Gtk.Align.CENTER)
        vol.connect("value-changed", lambda s: self._media_volume(s.get_value()))
        vol_row.append(vol_icon)
        vol_row.append(vol_lbl)
        vol_row.append(vol)
        box.append(Gtk.Box(vexpand=True))
        box.append(kicker)
        box.append(title)
        box.append(artist)
        box.append(transport)
        box.append(vol_row)
        box.append(Gtk.Box(vexpand=True))
        self._play_btn = play_b
        outer.append(box)
        return outer

    def _launcher(self):
        Gtk = self.Gtk
        grid = Gtk.FlowBox()
        grid.set_min_children_per_line(2)
        grid.set_max_children_per_line(3)
        grid.set_selection_mode(Gtk.SelectionMode.NONE)
        grid.set_margin_top(self.layout.content_pad)
        grid.set_margin_start(self.layout.content_pad)
        grid.set_margin_end(self.layout.content_pad)
        tiles = list(self.apps) + [t for t in self.launcher if t.id not in {a.id for a in self.apps}]
        if not tiles:
            tiles = list(DEFAULT_APPS)
        for tile in tiles[:9]:
            btn = Gtk.Button(label=tile.title)
            btn.add_css_class("launcher-tile")
            btn.set_size_request(160, 88)
            btn.connect("clicked", lambda *_a, t=tile: self._launch_tile(t))
            grid.append(btn)
        return grid

    def _goto(self, tag: str) -> None:
        if tag in {"maps", "phone", "messages"}:
            launched = launch_car_app(tag) if not self.screenshot else False
            if launched:
                self._sync_rail(tag)
                return
        if self.stack is not None:
            self.stack.set_visible_child_name(tag)
        self._sync_rail(tag)

    def _launch(self, app_id: str) -> bool:
        if app_id in {"maps", "phone", "messages"}:
            return launch_car_app(app_id)
        for tile in self.apps:
            if tile.id == app_id and tile.command:
                return self._launch_tile(tile)
        return False

    def _launch_tile(self, tile: AppTile) -> bool:
        if not tile.command:
            if tile.id in {"media", "home"}:
                self._goto("media" if tile.id == "media" else "home")
                return True
            return False
        try:
            subprocess.Popen(list(tile.command), start_new_session=True, env=os.environ.copy())
            return True
        except OSError:
            return False

    def _media_toggle(self) -> None:
        self.model.now_playing = self.media.play_pause(self.model.now_playing)
        self._refresh_media()

    def _media_next(self) -> None:
        self.model.now_playing = self.media.next_track(self.model.now_playing)

    def _media_prev(self) -> None:
        self.model.now_playing = self.media.previous_track(self.model.now_playing)

    def _media_volume(self, value: float) -> None:
        self.model.now_playing = self.media.set_volume(self.model.now_playing, value)

    def _refresh_media(self) -> None:
        now = self.model.now_playing
        if hasattr(self, "_np_title"):
            self._np_title.set_text(now.title or "Nothing playing")
            self._np_artist.set_text(now.artist or SINK_DESC)
        if hasattr(self, "_play_btn") and self._play_btn is not None:
            self._play_btn.set_child(load_image(self.Gtk, "pause" if now.playing else "play", 36))
        if hasattr(self, "_home_now_title"):
            self._home_now_title.set_text(now.title or "Nothing playing")
            self._home_now_body.set_text(now.artist or SINK_DESC)

    def _tick_clock(self) -> bool:
        stamp = datetime.now().strftime("%H:%M")
        if self._clock is not None:
            self._clock.set_text(stamp)
        if hasattr(self, "_home_clock_title") and self._home_clock_title is not None:
            self._home_clock_title.set_text(stamp)
        snap = self.model.session
        if hasattr(self, "_widgets_status"):
            self._widgets_status.set_text("AA" if snap.state is ConnectionState.CONNECTED else "•")
        return True

    def _run_screenshot(self) -> bool:
        from .screenshot import capture_window_png

        tag = self.screenshot
        if tag in {"media", "now"}:
            self._goto("media")
        elif tag in {"launcher", "apps"}:
            self._goto("launcher")
        elif tag in {"maps"}:
            self._goto("maps")
        else:
            self._goto("home")
        path = self.screenshot_path or f"/tmp/linux-auto-car-{tag or 'home'}.png"
        capture_window_png(
            self.window,
            path,
            timeout_ms=700,
            width=self.layout.width,
            height=self.layout.height,
        )
        return False
