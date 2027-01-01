"""Daily reminder: a systemd user timer runs `almanca --hatirlat`, which sends
the notification. The app itself doesn't have to be running."""

import os
import shutil
import signal
import subprocess
import time
from datetime import datetime
from pathlib import Path

from gi.repository import Gio, GLib

from . import APP_ID, paths
from .store import Store
from .streak import streak

NAME = "almanca-hatirlat"
TIMER = f"{NAME}.timer"
LAUNCHER = Path.home() / ".local/bin/almanca"
DEFAULT_TIME = "19:00"
GIVE_UP = 6 * 60 * 60  # seconds until an unanswered notification is withdrawn

SERVICE_TEXT = """\
[Unit]
Description=Almanca: günlük ders hatırlatması

[Service]
Type=exec
ExecStart=%h/.local/bin/almanca --hatirlat
"""

TIMER_TEXT = """\
[Unit]
Description=Almanca: her gün {time}

[Timer]
OnCalendar=*-*-* {time}:00
AccuracySec=1s
# Computer was off or asleep at that time: remind once it is on again
Persistent=true

[Install]
WantedBy=timers.target
"""


def unit_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd/user"


def has_systemd() -> bool:
    return shutil.which("systemctl") is not None and Path("/run/systemd/system").exists()


def problem() -> str:
    """Why the reminder can't be set here; empty when it can."""
    if not has_systemd():
        return "systemd olmadığı için bu bilgisayarda çalışmaz"
    # Test folders must never touch the real timer
    if not LAUNCHER.exists() or os.environ.get("ALMANCA_VERI"):
        return "Çalışması için önce ./kur.sh ile kur"
    return ""


def read_time(text: str) -> str:
    return datetime.strptime(text.strip(), "%H:%M").strftime("%H:%M")


def saved(store) -> tuple[bool, str]:
    return (store.setting("hatirlatma_acik", "1") == "1",
            store.setting("hatirlatma_saati", DEFAULT_TIME))


def systemctl(*arguments, check=True):
    result = subprocess.run(["systemctl", "--user", *arguments],
                            capture_output=True, text=True, timeout=30)
    if check and result.returncode:
        raise RuntimeError(result.stderr.strip() or f"systemctl {arguments[0]}")
    return result


def schedule(store, on: bool, at: str) -> None:
    """Writes and starts the timer, or removes it."""
    at = read_time(at)
    if not has_systemd():
        raise RuntimeError("systemd bulunamadı")
    folder = unit_dir()
    if (folder / TIMER).exists():
        systemctl("disable", "--now", TIMER, check=False)
        # Forget the last run. Otherwise choosing an hour that is already past
        # would count as "missed" and notify right away.
        systemctl("clean", "--what=state", TIMER, check=False)
    if on:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{NAME}.service").write_text(SERVICE_TEXT)
        (folder / TIMER).write_text(TIMER_TEXT.format(time=at))
        systemctl("daemon-reload")
        systemctl("enable", "--now", TIMER)
    else:
        for name in (TIMER, f"{NAME}.service"):
            (folder / name).unlink(missing_ok=True)
        systemctl("daemon-reload")
    store.set_setting("hatirlatma_acik", "1" if on else "0")
    store.set_setting("hatirlatma_saati", at)


def message(store, now: datetime, force=False):
    """Title and text, or None when there is nothing to remind of."""
    today = now.date()
    if store.day(today).done:
        return None
    # Yesterday's missed reminder, delivered at this morning's start: today's
    # own one is still to come.
    if not force and now.strftime("%H:%M") < saved(store)[1]:
        return None
    current, _ = streak(store.finished_days(), today)
    text = (f"{current} günlük serin devam etsin. " if current else "")
    return "Almanca dersi zamanı", text + "Ders en fazla 10 dakika."


class Notification:
    BUS = "org.freedesktop.Notifications"
    PATH = "/org/freedesktop/Notifications"

    def __init__(self, title, text):
        self.title, self.text = title, text
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.loop = GLib.MainLoop()
        self.id = None
        self.token = ""
        self.clicked = False

    def call(self, method, arguments, reply=None):
        return self.bus.call_sync(self.BUS, self.PATH, self.BUS, method, arguments, reply,
                                  Gio.DBusCallFlags.NO_AUTO_START, 10_000, None)

    def wait_for_daemon(self, seconds=300):
        """At login the timer can be faster than the desktop shell."""
        for _ in range(seconds):
            owned = self.bus.call_sync(
                "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                "NameHasOwner", GLib.Variant("(s)", (self.BUS,)), GLib.VariantType("(b)"),
                Gio.DBusCallFlags.NONE, 10_000, None).unpack()[0]
            if owned:
                return True
            time.sleep(1)
        return False

    def on_signal(self, _bus, _sender, _path, _interface, name, arguments):
        values = arguments.unpack()
        if values[0] != self.id:
            return
        if name == "ActivationToken":
            self.token = values[1]
        elif name == "ActionInvoked":
            self.clicked = True
            self.loop.quit()
        elif name == "NotificationClosed":
            # Some daemons close first and report the click right after
            GLib.timeout_add(300, self.loop.quit)

    def show(self, withdraw):
        """Waits for a click. Returns True if there was one."""
        self.bus.signal_subscribe(self.BUS, self.BUS, None, self.PATH, None,
                                  Gio.DBusSignalFlags.NONE, self.on_signal)
        self.id = self.call("Notify", GLib.Variant("(susssasa{sv}i)", (
            "Almanca", 0, APP_ID, self.title, self.text,
            ["default", "Aç", "start", "Derse başla"],
            {"desktop-entry": GLib.Variant("s", APP_ID), "urgency": GLib.Variant("y", 1)},
            0)), GLib.VariantType("(u)")).unpack()[0]

        def tick():
            if withdraw():
                self.call("CloseNotification", GLib.Variant("(u)", (self.id,)))
                self.loop.quit()
                return GLib.SOURCE_REMOVE
            return GLib.SOURCE_CONTINUE
        GLib.timeout_add_seconds(20, tick)

        def stopped():
            # A notification left behind would have a dead button
            self.call("CloseNotification", GLib.Variant("(u)", (self.id,)))
            self.loop.quit()
            return GLib.SOURCE_REMOVE
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, stopped)
        self.loop.run()
        return self.clicked


def open_app(token=""):
    # Through systemd, so the app outlives this service
    command = ["systemd-run", "--user", "--collect", "--quiet"]
    if token:
        command.append(f"--setenv=XDG_ACTIVATION_TOKEN={token}")
    subprocess.run([*command, str(LAUNCHER)], check=True)


def remind(force=False) -> int:
    paths.prepare()
    store = Store(paths.db_file())
    content = message(store, datetime.now(), force)
    if content is None:
        print("Hatırlatma gerekmiyor.")
        return 0
    notification = Notification(*content)
    if not notification.wait_for_daemon():
        print("Bildirim servisi bulunamadı.")
        return 1
    content = message(store, datetime.now(), force)
    if content is None:
        return 0
    end = time.monotonic() + GIVE_UP
    today = datetime.now().date()
    if notification.show(lambda: store.day(today).done or time.monotonic() > end):
        open_app(notification.token)
    return 0
