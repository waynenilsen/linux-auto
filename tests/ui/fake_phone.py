#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Stand-in for omaphone: one process, a phone window and a car window.

It follows the contract in docs/omamobile.md ("Car windows") and appends one
JSON line per event to $FAKE_PHONE_LOG.
"""

import json
import os
import sys

if "--help" in sys.argv:
    print("Usage: omaphone [--car]")
    raise SystemExit(0)

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk

# Unset in the second instance, which only hands its command line over.
LOG = os.environ.get("FAKE_PHONE_LOG", os.devnull)


def log(event: str, **fields: object) -> None:
    row = {"event": event, "pid": os.getpid(), **fields}
    with open(LOG, "a", encoding="utf-8") as out:
        out.write(json.dumps(row) + "\n")


class FakePhone:
    def __init__(self) -> None:
        flags = Gio.ApplicationFlags.HANDLES_COMMAND_LINE | Gio.ApplicationFlags.SEND_ENVIRONMENT
        self.app = Gtk.Application(application_id="org.omamobile.Phone", flags=flags)
        self.app.connect("command-line", self.command_line)
        close = Gio.SimpleAction.new("close-car-window", None)
        close.connect("activate", self.close_car)
        self.app.add_action(close)
        self.display = None
        self.car = None

    def command_line(self, app, cmdline) -> int:
        if "--car" not in cmdline.get_arguments():
            phone = Gtk.ApplicationWindow(application=app, title="Phone")
            phone.present()
            log("phone", data=GLib.get_user_data_dir())
            return 0
        name = cmdline.getenv("WAYLAND_DISPLAY")
        self.display = Gdk.Display.open(name)
        self.car = Gtk.Window(title="Phone (Car)", display=self.display, child=Gtk.Label(label="CAR"))
        self.car.connect("map", lambda *_: log("car", display=name, remote=cmdline.get_is_remote()))
        app.add_window(self.car)
        self.car.present()
        return 0

    def close_car(self, *_args) -> None:
        if self.car is not None:
            self.car.destroy()
            self.car = None
        if self.display is not None:
            self.display.close()
            self.display = None
        log("closed")


if __name__ == "__main__":
    raise SystemExit(FakePhone().app.run(sys.argv))
