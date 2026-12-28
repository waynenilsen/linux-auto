# SPDX-License-Identifier: MIT
"""Launch Maps / Phone / Messages onto the car viewport.

omaphone and omamessages are one process with two windows. The car shell runs
in the user's session, so `omaphone --car` hands its command line to the app
that is already running, together with this process's WAYLAND_DISPLAY: the car
screen. The app opens that display for its car window (see "Car windows" in
docs/omamobile.md).

The D-Bus action `open-car-window` is only the fallback for a missing `--car`
flag. An action carries no display, so the app opens the window on its own
one. Maps uses `gnome-maps --new-window`.

On disconnect the daemon and companion send `close-car-window`.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass

PHONE_BUS = "org.omamobile.Phone"
PHONE_PATH = "/org/omamobile/Phone"
PHONE_BIN = "omaphone"
PHONE_TITLE = "Phone (Car)"

MESSAGES_BUS = "org.omamobile.Messages"
MESSAGES_PATH = "/org/omamobile/Messages"
MESSAGES_BIN = "omamessages"
MESSAGES_TITLE = "Messages (Car)"

MAPS_BIN = "gnome-maps"
MAPS_NEW_WINDOW = "--new-window"

OPEN_CAR_WINDOW = "open-car-window"
CLOSE_CAR_WINDOW = "close-car-window"
CAR_FLAG = "--car"
ACTIVATE_METHOD = "org.freedesktop.Application.ActivateAction"

Which = Callable[[str], str | None]
HelpFn = Callable[[str], str]
RunFn = Callable[[list[str], dict[str, str] | None], int]


@dataclass(frozen=True)
class LaunchPlan:
    app_id: str
    argv: tuple[str, ...]
    dbus_dest: str = ""
    dbus_path: str = ""
    dbus_action: str = ""
    window_title: str = ""
    via: str = "fallback"


def gdbus_action_argv(dest: str, path: str, action: str) -> list[str]:
    return [
        "gdbus",
        "call",
        "--session",
        "--dest",
        dest,
        "--object-path",
        path,
        "--method",
        ACTIVATE_METHOD,
        action,
        "[]",
        "{}",
    ]


def flag_in_help(help_text: str, flag: str) -> bool:
    if not help_text or not flag:
        return False
    pattern = r"(?:^|[\s,|\[(])" + re.escape(flag) + r"(?:$|[\s,|=)\]])"
    return re.search(pattern, help_text) is not None


def read_help(binary: str) -> str:
    for args in ([binary, "--help"], [binary, "-h"]):
        try:
            proc = subprocess.run(
                args,
                check=False,
                capture_output=True,
                text=True,
                timeout=1,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        text = (proc.stdout or "") + "\n" + (proc.stderr or "")
        if text.strip():
            return text
    return ""


def name_owned(dest: str, *, run: RunFn | None = None) -> bool:
    argv = [
        "gdbus",
        "call",
        "--session",
        "--dest",
        "org.freedesktop.DBus",
        "--object-path",
        "/org/freedesktop/DBus",
        "--method",
        "org.freedesktop.DBus.NameHasOwner",
        dest,
    ]
    if run is not None:
        return run(argv, None) == 0
    try:
        proc = subprocess.run(argv, check=False, capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return "true" in (proc.stdout or "").lower() and proc.returncode == 0


def supports_flag(binary: str, flag: str, *, help_text: str | None = None, help_fn: HelpFn | None = None) -> bool:
    text = help_text if help_text is not None else (help_fn or read_help)(binary)
    return flag_in_help(text, flag)


def _which(name: str, which: Which | None) -> str | None:
    finder = which or shutil.which
    return finder(name)


def plan_phone(
    *,
    which: Which | None = None,
    help_text: str | None = None,
    bus_owned: bool | None = None,
    help_fn: HelpFn | None = None,
) -> LaunchPlan | None:
    return _plan_omamobile(
        "phone",
        PHONE_BIN,
        PHONE_BUS,
        PHONE_PATH,
        PHONE_TITLE,
        which=which,
        help_text=help_text,
        bus_owned=bus_owned,
        help_fn=help_fn,
    )


def plan_messages(
    *,
    which: Which | None = None,
    help_text: str | None = None,
    bus_owned: bool | None = None,
    help_fn: HelpFn | None = None,
) -> LaunchPlan | None:
    return _plan_omamobile(
        "messages",
        MESSAGES_BIN,
        MESSAGES_BUS,
        MESSAGES_PATH,
        MESSAGES_TITLE,
        which=which,
        help_text=help_text,
        bus_owned=bus_owned,
        help_fn=help_fn,
    )


def _plan_omamobile(
    app_id: str,
    binary: str,
    bus: str,
    path: str,
    title: str,
    *,
    which: Which | None,
    help_text: str | None,
    bus_owned: bool | None,
    help_fn: HelpFn | None,
) -> LaunchPlan | None:
    resolved = _which(binary, which)
    if resolved and supports_flag(resolved, CAR_FLAG, help_text=help_text, help_fn=help_fn):
        return LaunchPlan(
            app_id=app_id,
            argv=(resolved, CAR_FLAG),
            window_title=title,
            via="car-flag",
        )
    owned = name_owned(bus) if bus_owned is None else bus_owned
    if owned:
        argv = tuple(gdbus_action_argv(bus, path, OPEN_CAR_WINDOW))
        return LaunchPlan(
            app_id=app_id,
            argv=argv,
            dbus_dest=bus,
            dbus_path=path,
            dbus_action=OPEN_CAR_WINDOW,
            window_title=title,
            via="dbus",
        )
    if not resolved:
        return None
    return LaunchPlan(
        app_id=app_id,
        argv=(resolved,),
        window_title=title,
        via="fallback",
    )


def plan_maps(
    *,
    which: Which | None = None,
    help_text: str | None = None,
    help_fn: HelpFn | None = None,
) -> LaunchPlan | None:
    resolved = _which(MAPS_BIN, which)
    if not resolved:
        return None
    if supports_flag(resolved, MAPS_NEW_WINDOW, help_text=help_text, help_fn=help_fn):
        return LaunchPlan(
            app_id="maps",
            argv=(resolved, MAPS_NEW_WINDOW),
            window_title="Maps",
            via="new-window",
        )
    return LaunchPlan(
        app_id="maps",
        argv=(resolved,),
        window_title="Maps",
        via="fallback",
    )


def plan_for(app_id: str, **kwargs) -> LaunchPlan | None:
    if app_id == "phone":
        return plan_phone(**kwargs)
    if app_id == "messages":
        return plan_messages(**kwargs)
    if app_id == "maps":
        return plan_maps(**kwargs)
    return None


def close_car_window_plans() -> tuple[LaunchPlan, LaunchPlan]:
    return (
        LaunchPlan(
            app_id="phone",
            argv=tuple(gdbus_action_argv(PHONE_BUS, PHONE_PATH, CLOSE_CAR_WINDOW)),
            dbus_dest=PHONE_BUS,
            dbus_path=PHONE_PATH,
            dbus_action=CLOSE_CAR_WINDOW,
            window_title=PHONE_TITLE,
            via="dbus",
        ),
        LaunchPlan(
            app_id="messages",
            argv=tuple(gdbus_action_argv(MESSAGES_BUS, MESSAGES_PATH, CLOSE_CAR_WINDOW)),
            dbus_dest=MESSAGES_BUS,
            dbus_path=MESSAGES_PATH,
            dbus_action=CLOSE_CAR_WINDOW,
            window_title=MESSAGES_TITLE,
            via="dbus",
        ),
    )


def _default_run(argv: list[str], env: dict[str, str] | None) -> int:
    try:
        proc = subprocess.run(
            argv,
            check=False,
            capture_output=True,
            text=True,
            timeout=1,
            env=env,
        )
        return proc.returncode
    except (OSError, subprocess.TimeoutExpired):
        return 127


def run_plan(plan: LaunchPlan, *, run: RunFn | None = None, env: dict[str, str] | None = None, background: bool = False) -> bool:
    argv = list(plan.argv)
    if not argv:
        return False
    if background and plan.via != "dbus":
        try:
            subprocess.Popen(argv, start_new_session=True, env=env or os.environ.copy())
            return True
        except OSError:
            return False
    runner = run or _default_run
    return runner(argv, env) == 0


def launch_car_app(app_id: str, *, which: Which | None = None, env: dict[str, str] | None = None, run: RunFn | None = None) -> bool:
    plan = plan_for(app_id, which=which)
    if plan is None:
        return False
    if plan.via == "dbus":
        return run_plan(plan, run=run, env=env, background=False)
    return run_plan(plan, run=run, env=env or os.environ.copy(), background=run is None)


def close_car_windows(*, run: RunFn | None = None, env: dict[str, str] | None = None) -> None:
    """Ask omaphone and omamessages to drop their car windows. Best-effort."""
    for plan in close_car_window_plans():
        # Calling a name nobody owns could start the app just to close its window.
        if run is None and not name_owned(plan.dbus_dest):
            continue
        run_plan(plan, run=run, env=env, background=False)
