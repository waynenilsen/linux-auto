# SPDX-License-Identifier: MIT
"""GTK4 / libadwaita phone companion: Connect, cars, certificates, workspace."""

from __future__ import annotations

from pathlib import Path

from . import APP_ID_PHONE, APP_NAME
from .controller import SessionController, demo_model
from .state import ConnectionState, Transport, UiModel
from .theme import PHONE_CSS


def _gi():
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gio, GLib, Gtk, Pango

    return Adw, Gio, GLib, Gtk, Pango


def _state_css(state: ConnectionState) -> str:
    if state is ConnectionState.CONNECTED:
        return "ok"
    if state is ConnectionState.ERROR:
        return "err"
    if state.is_busy:
        return "busy"
    return "idle"


class PhoneApplication:
    def __init__(
        self,
        controller: SessionController | None = None,
        *,
        demo: bool = False,
        screenshot: str = "",
        screenshot_path: str = "",
        size: tuple[int, int] = (412, 915),
    ) -> None:
        Adw, Gio, GLib, Gtk, Pango = _gi()
        self.Adw, self.Gio, self.GLib, self.Gtk, self.Pango = Adw, Gio, GLib, Gtk, Pango
        self.controller = controller or SessionController()
        if demo:
            self.controller.model = demo_model()
        self.demo = demo
        self.screenshot = screenshot
        self.screenshot_path = screenshot_path
        self.size = size
        self.toast_overlay = None
        self.nav = None
        self.window = None
        self._widgets: dict[str, object] = {}
        self.app = Adw.Application(application_id=APP_ID_PHONE, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.app.connect("activate", self._on_activate)
        self.controller.subscribe(self._on_model)

    def run(self, argv: list[str] | None = None) -> int:
        import sys

        return self.app.run(argv if argv is not None else sys.argv)

    def _css(self) -> None:
        Adw, _, _, Gtk, _ = self.Adw, self.Gio, self.GLib, self.Gtk, self.Pango
        provider = Gtk.CssProvider()
        provider.load_from_data(PHONE_CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_display(
            self.window.get_display(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )
        style = Adw.StyleManager.get_default()
        style.set_color_scheme(Adw.ColorScheme.PREFER_DARK)

    def _on_activate(self, _app) -> None:
        Adw, _, GLib, Gtk, _ = self.Adw, self.Gio, self.GLib, self.Gtk, self.Pango
        win = Adw.ApplicationWindow(application=self.app, title=APP_NAME)
        win.set_default_size(self.size[0], self.size[1])
        win.set_size_request(self.size[0] if self.screenshot else 360, self.size[1] if self.screenshot else 640)
        self.window = win
        self._css()

        usb_banner = Adw.Banner(title="Head unit on USB-C")
        usb_banner.set_button_label("Connect")
        usb_banner.connect("button-clicked", lambda *_: self._connect())
        cert_banner = Adw.Banner(title="Production cars need a certificate")
        cert_banner.set_button_label("Set up")
        cert_banner.connect("button-clicked", lambda *_: self.nav.push_by_tag("cert") if self.nav else None)

        self.nav = Adw.NavigationView()
        self.nav.add(self._home_page())
        self.nav.add(self._cars_page())
        self.nav.add(self._cert_page())
        self.nav.add(self._workspace_page())

        stack = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        stack.set_hexpand(True)
        stack.set_vexpand(True)
        stack.append(usb_banner)
        stack.append(cert_banner)
        self.nav.set_hexpand(True)
        self.nav.set_vexpand(True)
        stack.append(self.nav)
        toasts = Adw.ToastOverlay(child=stack)
        toasts.set_hexpand(True)
        toasts.set_vexpand(True)
        self.toast_overlay = toasts
        win.set_content(toasts)
        self._widgets["usb_banner"] = usb_banner
        self._widgets["cert_banner"] = cert_banner
        self._on_model(self.controller.model)
        win.present()
        if self.screenshot:
            GLib.timeout_add(1100, self._run_screenshot)

    def _home_page(self):
        Adw, _, _, Gtk, _ = self.Adw, self.Gio, self.GLib, self.Gtk, self.Pango
        page = Adw.NavigationPage(title=APP_NAME, tag="home")
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        header.set_title_widget(Adw.WindowTitle(title=APP_NAME, subtitle="Android Auto for this phone"))
        toolbar.add_top_bar(header)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        scroller.set_hexpand(True)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.set_margin_top(12)
        root.set_margin_bottom(20)
        root.set_margin_start(14)
        root.set_margin_end(14)

        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        hero.add_css_class("hero-card")
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        dot = Gtk.Box()
        dot.add_css_class("status-dot")
        dot.add_css_class("idle")
        state_lbl = Gtk.Label(label="Idle", xalign=0)
        state_lbl.add_css_class("hero-state")
        state_lbl.set_wrap(True)
        head.append(dot)
        head.append(state_lbl)
        metrics = Gtk.Label(label="Plug into the car, or pick a wireless head unit.", xalign=0)
        metrics.add_css_class("hero-metrics")
        metrics.set_wrap(True)
        connect = Gtk.Button(label="Connect")
        connect.add_css_class("suggested-action")
        connect.add_css_class("hero-connect")
        connect.set_valign(Gtk.Align.END)
        connect.connect("clicked", lambda *_: self._toggle_connect())
        hero.append(head)
        hero.append(metrics)
        hero.append(connect)
        root.append(hero)

        chips = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        chips.set_homogeneous(True)
        for key, title in (("res", "Display"), ("codec", "Audio"), ("sink", "Sink")):
            chip = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            chip.add_css_class("metric-chip")
            k = Gtk.Label(label=title, xalign=0)
            k.add_css_class("title")
            v = Gtk.Label(label="—", xalign=0)
            v.add_css_class("value")
            v.set_ellipsize(self.Pango.EllipsizeMode.END)
            chip.append(k)
            chip.append(v)
            chips.append(chip)
            self._widgets[f"chip_{key}"] = v
        root.append(chips)

        transport = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        transport.add_css_class("linked")
        transport.add_css_class("transport-toggle")
        usb_btn = Gtk.ToggleButton(label="Wired USB-C")
        wifi_btn = Gtk.ToggleButton(label="Wireless")
        wifi_btn.set_group(usb_btn)
        usb_btn.set_hexpand(True)
        wifi_btn.set_hexpand(True)
        usb_btn.connect("toggled", lambda b: b.get_active() and self.controller.set_transport(Transport.USB))
        wifi_btn.connect("toggled", lambda b: b.get_active() and self.controller.set_transport(Transport.WIRELESS))
        transport.append(usb_btn)
        transport.append(wifi_btn)
        root.append(transport)

        listbox = Gtk.ListBox()
        listbox.add_css_class("boxed-list")
        listbox.append(self._action_row("Saved cars", "Tap a head unit instead of typing a MAC", "cars"))
        listbox.append(self._action_row("Certificate", "Production identity for factory radios", "cert"))
        listbox.append(self._action_row("Car workspace", "Display, audio, and Hyprland", "workspace"))
        root.append(listbox)

        auto = Adw.SwitchRow(title="Auto-connect USB", subtitle="Start when a head unit is plugged in")
        auto.connect("notify::active", lambda row, *_: self.controller.set_auto_connect_usb(row.get_active()))
        auto_group = Gtk.ListBox()
        auto_group.add_css_class("boxed-list")
        auto_group.append(auto)
        root.append(auto_group)

        scroller.set_child(root)
        toolbar.set_content(scroller)
        page.set_child(toolbar)
        self._widgets.update(
            {
                "state_lbl": state_lbl,
                "metrics": metrics,
                "connect": connect,
                "dot": dot,
                "usb_btn": usb_btn,
                "wifi_btn": wifi_btn,
                "auto": auto,
            }
        )
        return page

    def _action_row(self, title: str, subtitle: str, tag: str):
        Adw, *_ = self.Adw, self.Gio, self.GLib, self.Gtk, self.Pango
        row = Adw.ActionRow(title=title, subtitle=subtitle, activatable=True)
        row.add_suffix(self.Gtk.Image.new_from_icon_name("go-next-symbolic"))
        row.connect("activated", lambda *_: self.nav.push_by_tag(tag))
        return row

    def _cars_page(self):
        Adw, _, _, Gtk, _ = self.Adw, self.Gio, self.GLib, self.Gtk, self.Pango
        page = Adw.NavigationPage(title="Cars", tag="cars")
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        scan = Gtk.Button(label="Scan")
        scan.add_css_class("suggested-action")
        scan.set_valign(Gtk.Align.CENTER)
        scan.connect("clicked", lambda *_: self._scan())
        header.pack_end(scan)
        toolbar.add_top_bar(header)
        status = Adw.StatusPage(
            title="Find your car",
            description="Bluetooth lists nearby head units. Tap one to save it, then Connect on the home screen.",
            icon_name="network-wireless-symbolic",
        )
        saved_box = Gtk.ListBox()
        saved_box.add_css_class("boxed-list")
        found_box = Gtk.ListBox()
        found_box.add_css_class("boxed-list")
        wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        wrap.set_margin_top(8)
        wrap.set_margin_start(12)
        wrap.set_margin_end(12)
        wrap.set_margin_bottom(16)
        wrap.append(Gtk.Label(label="Saved", xalign=0))
        wrap.append(saved_box)
        wrap.append(Gtk.Label(label="Nearby", xalign=0))
        wrap.append(found_box)
        status.set_vexpand(False)
        wrap.append(status)
        scroller = Gtk.ScrolledWindow(child=wrap)
        scroller.set_vexpand(True)
        toolbar.set_content(scroller)
        page.set_child(toolbar)
        self._widgets["saved_box"] = saved_box
        self._widgets["found_box"] = found_box
        self._widgets["cars_status"] = status
        self._widgets["scan"] = scan
        return page

    def _cert_page(self):
        Adw, Gio, _, Gtk, _ = self.Adw, self.Gio, self.GLib, self.Gtk, self.Pango
        page = Adw.NavigationPage(title="Certificate", tag="cert")
        scroller = Gtk.ScrolledWindow()
        scroller.set_vexpand(True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        box.set_margin_top(12)
        box.set_margin_start(14)
        box.set_margin_end(14)
        box.set_margin_bottom(20)
        status = Adw.StatusPage(
            title="No production certificate",
            description="Desktop simulators work with the built-in identity. Some factory radios accept only a certificate they already trust. If you have one, choose it and its key here.",
            icon_name="dialog-password-symbolic",
        )
        box.append(status)
        facts = Gtk.ListBox()
        facts.add_css_class("boxed-list")
        subj = Adw.ActionRow(title="Subject", subtitle="—")
        issuer = Adw.ActionRow(title="Issuer", subtitle="—")
        expiry = Adw.ActionRow(title="Expires", subtitle="—")
        facts.append(subj)
        facts.append(issuer)
        facts.append(expiry)
        box.append(facts)
        pick_cert = Gtk.Button(label="Choose certificate…")
        pick_key = Gtk.Button(label="Choose private key…")
        pick_cert.add_css_class("touch-btn")
        pick_key.add_css_class("touch-btn")
        pick_cert.connect("clicked", lambda *_: self._pick_file("cert"))
        pick_key.connect("clicked", lambda *_: self._pick_file("key"))
        box.append(pick_cert)
        box.append(pick_key)
        hint = Gtk.Label(
            label="Files stay on this phone under ~/.config/linux-auto/certs. The private key is stored mode 0600.",
            wrap=True,
            xalign=0,
        )
        hint.add_css_class("dim-label")
        box.append(hint)
        import_btn = Gtk.Button(label="Import")
        import_btn.add_css_class("suggested-action")
        import_btn.add_css_class("hero-connect")
        import_btn.connect("clicked", lambda *_: self._import_cert())
        box.append(import_btn)
        scroller.set_child(box)
        page.set_child(scroller)
        self._widgets.update(
            {
                "cert_status": status,
                "cert_subject": subj,
                "cert_issuer": issuer,
                "cert_expiry": expiry,
                "import_btn": import_btn,
            }
        )
        self._pending_cert = ""
        self._pending_key = ""
        return page

    def _workspace_page(self):
        Adw, _, _, Gtk, _ = self.Adw, self.Gio, self.GLib, self.Gtk, self.Pango
        page = Adw.NavigationPage(title="Car workspace", tag="workspace")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(12)
        box.set_margin_start(14)
        box.set_margin_end(14)
        box.set_margin_bottom(20)
        group = Adw.PreferencesGroup(title="Display and audio")
        backend = Adw.ComboRow(title="Car display", subtitle="Headless Wayland on Hyprland / labwc")
        backend.set_model(Gtk.StringList.new(["auto", "wayland", "x11"]))
        audio = Adw.ComboRow(title="Audio backend")
        audio.set_model(Gtk.StringList.new(["auto", "pipewire", "pulse", "none"]))
        codec = Adw.ComboRow(title="Audio codec")
        codec.set_model(Gtk.StringList.new(["auto", "pcm", "aac"]))
        group.add(backend)
        group.add(audio)
        group.add(codec)
        box.append(group)
        test = Gtk.Button(label="Test Display")
        route = Gtk.Button(label="Route Audio to Car")
        test.add_css_class("touch-btn")
        route.add_css_class("suggested-action")
        route.add_css_class("touch-btn")
        test.connect("clicked", lambda *_: self._toast("Starting a dedicated car display…"))
        route.connect("clicked", lambda *_: self._toast("Playback will use the Linux Auto sink."))
        box.append(test)
        box.append(route)
        note = Gtk.Label(
            label="The car screen is a private Wayland session. Apps launched there cannot see the phone desktop. See /usr/share/linux-auto/hyprland-linux-auto.conf.",
            wrap=True,
            xalign=0,
        )
        note.add_css_class("dim-label")
        box.append(note)
        page.set_child(Gtk.ScrolledWindow(child=box))
        self._widgets["backend"] = backend
        self._widgets["audio"] = audio
        self._widgets["codec"] = codec
        def _combo_string(row) -> str:
            item = row.get_selected_item()
            return item.get_string() if item is not None else ""

        backend.connect("notify::selected", lambda row, *_: self.controller.set_audio(self.controller.cfg.audio, backend=_combo_string(row) or None))
        audio.connect("notify::selected", lambda row, *_: (_combo_string(row) and self.controller.set_audio(_combo_string(row))))
        codec.connect("notify::selected", lambda row, *_: self.controller.set_audio(self.controller.cfg.audio, codec=_combo_string(row) or None))
        return page

    def _fill_list(self, widget, cars_or_devices, saved: bool) -> None:
        Gtk = self.Gtk
        while True:
            row = widget.get_first_child()
            if row is None:
                break
            widget.remove(row)
        if not cars_or_devices:
            empty = self.Adw.ActionRow(title="Nothing here yet", subtitle="Scan to find a head unit" if not saved else "Save a car from Nearby")
            widget.append(empty)
            return
        for item in cars_or_devices:
            title = item.display_name()
            subtitle = item.address if hasattr(item, "address") else ""
            row = self.Adw.ActionRow(title=title, subtitle=subtitle, activatable=True)
            addr = item.address
            name = title
            row.connect("activated", lambda *_a, a=addr, n=name: self._pick_car(n, a))
            widget.append(row)

    def _pick_car(self, name: str, address: str) -> None:
        from .state import SavedCar

        self.controller.save_car(SavedCar(name=name, address=address))
        self._toast(f"Saved {name}")
        if self.nav is not None:
            self.nav.pop_to_tag("home")

    def _scan(self) -> None:
        if self.demo:
            self._toast("Demo cars are already listed.")
            return
        self.controller.scan_cars()
        self._toast("Looking for head units…")

    def _pick_file(self, kind: str) -> None:
        Gtk = self.Gtk
        dialog = Gtk.FileDialog(title="Certificate PEM" if kind == "cert" else "Private key PEM")

        def _done(dlg, result, k=kind):
            try:
                file = dlg.open_finish(result)
            except Exception:
                return
            path = file.get_path() if file is not None else ""
            if k == "cert":
                self._pending_cert = path
            else:
                self._pending_key = path
            self._toast(Path(path).name if path else "No file")

        dialog.open(self.window, None, _done)

    def _import_cert(self) -> None:
        if self.demo:
            self._toast("Demo identity is already installed.")
            return
        if not self._pending_cert or not self._pending_key:
            self._toast("Choose both a certificate and a private key.")
            return
        report = self.controller.import_cert(self._pending_cert, self._pending_key)
        self._toast(report.kind.title)

    def _toggle_connect(self) -> None:
        if self.controller.model.session.state.is_active:
            self.controller.disconnect()
            self._toast("Disconnected")
            return
        self._connect()

    def _connect(self) -> None:
        if self.demo:
            self.controller.model.session.state = ConnectionState.CONNECTED
            self._on_model(self.controller.model)
            self._toast("Connected (demo)")
            return
        if self.controller.connect():
            self._toast("Connecting…")
        else:
            self._toast(self.controller.model.session.error or "Could not connect")

    def _toast(self, text: str) -> None:
        if self.toast_overlay is None:
            return
        self.toast_overlay.add_toast(self.Adw.Toast(title=text))

    def _on_model(self, model: UiModel) -> None:
        if self.window is None:
            return
        snap = model.session
        state_lbl = self._widgets.get("state_lbl")
        if state_lbl is not None:
            state_lbl.set_text(snap.state.title)
        metrics = self._widgets.get("metrics")
        if metrics is not None:
            if snap.state is ConnectionState.ERROR:
                metrics.set_text(snap.error or "Could not connect.")
            elif snap.state is ConnectionState.CONNECTED:
                metrics.set_text(f"{snap.resolution_label} · {snap.codec_label} · {snap.sink_label}")
            elif snap.state is ConnectionState.WAITING_USB:
                metrics.set_text("Keep USB-C plugged into the car. Linux Auto is waiting for the accessory protocol.")
            elif snap.state is ConnectionState.CONNECTING_WIRELESS:
                metrics.set_text(f"Talking to {snap.bt_address or 'the head unit'} over Bluetooth, then Wi-Fi.")
            else:
                metrics.set_text("Plug into the car, or pick a wireless head unit.")
        connect = self._widgets.get("connect")
        if connect is not None:
            connect.set_label("Disconnect" if snap.state.is_active else "Connect")
            if snap.state.is_active:
                connect.remove_css_class("suggested-action")
                connect.add_css_class("destructive-action")
            else:
                connect.remove_css_class("destructive-action")
                connect.add_css_class("suggested-action")
        dot = self._widgets.get("dot")
        if dot is not None:
            for name in ("idle", "busy", "ok", "err"):
                dot.remove_css_class(name)
            dot.add_css_class(_state_css(snap.state))
        if "chip_res" in self._widgets:
            self._widgets["chip_res"].set_text(snap.resolution_label)
            self._widgets["chip_codec"].set_text(snap.codec_label)
            self._widgets["chip_sink"].set_text(snap.sink_label)
        usb_banner = self._widgets.get("usb_banner")
        if usb_banner is not None:
            usb_banner.set_revealed(model.usb.ready and not snap.state.is_active)
        cert_banner = self._widgets.get("cert_banner")
        if cert_banner is not None:
            cert_banner.set_revealed(not model.cert.ok_for_production and snap.state is ConnectionState.IDLE)
        auto = self._widgets.get("auto")
        if auto is not None and auto.get_active() != model.auto_connect_usb:
            auto.set_active(model.auto_connect_usb)
        usb_btn = self._widgets.get("usb_btn")
        wifi_btn = self._widgets.get("wifi_btn")
        if usb_btn is not None:
            usb_btn.set_active(snap.transport is Transport.USB)
            wifi_btn.set_active(snap.transport is Transport.WIRELESS)
        if "saved_box" in self._widgets:
            self._fill_list(self._widgets["saved_box"], model.cars, True)
            self._fill_list(self._widgets["found_box"], model.devices, False)
            empty = not model.cars and not model.devices
            self._widgets["cars_status"].set_visible(empty)
        cert_status = self._widgets.get("cert_status")
        if cert_status is not None:
            cert_status.set_title(model.cert.kind.title)
            cert_status.set_description(model.cert.hint or model.cert.error or "")
            self._widgets["cert_subject"].set_subtitle(model.cert.subject or "—")
            self._widgets["cert_issuer"].set_subtitle(model.cert.issuer or "—")
            days = ""
            if model.cert.days_remaining is not None:
                days = f" · {model.cert.days_remaining} days left"
            self._widgets["cert_expiry"].set_subtitle((model.cert.not_after or "—") + days)

    def _run_screenshot(self) -> bool:
        from .screenshot import capture_window_png

        tag = self.screenshot
        if tag in {"picker", "cars", "wireless"}:
            self.nav.push_by_tag("cars")
        elif tag in {"cert", "certificate"}:
            self.nav.push_by_tag("cert")
        elif tag in {"workspace", "display"}:
            self.nav.push_by_tag("workspace")
        path = self.screenshot_path or f"/tmp/linux-auto-{tag or 'main'}.png"
        capture_window_png(self.window, path, timeout_ms=500)
        return False
