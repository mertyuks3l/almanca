"""Talks to a pretend notification daemon on a private D-Bus."""

import os
import tempfile
import threading
import unittest
from datetime import date
from unittest import mock

from gi.repository import Gio, GLib

from almanca import paths, reminder
from almanca.store import Store

XML = """<node><interface name="org.freedesktop.Notifications">
<method name="Notify"><arg type="s"/><arg type="u"/><arg type="s"/><arg type="s"/><arg type="s"/>
<arg type="as"/><arg type="a{sv}"/><arg type="i"/><arg type="u" direction="out"/></method>
<method name="CloseNotification"><arg type="u"/></method>
</interface></node>"""


class Daemon(threading.Thread):
    def __init__(self, address, click):
        super().__init__(daemon=True)
        self.address, self.click = address, click
        self.shown, self.ready = [], threading.Event()

    def run(self):
        context = GLib.MainContext()
        context.push_thread_default()
        bus = Gio.DBusConnection.new_for_address_sync(
            self.address, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
            | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)

        def called(_bus, _sender, path, interface, method, arguments, invocation):
            if method != "Notify":
                invocation.return_value(None)
                return
            self.shown.append(arguments.unpack())
            invocation.return_value(GLib.Variant("(u)", (7,)))

            def emit(name, signature, *values):
                bus.emit_signal(None, path, interface, name, GLib.Variant(signature, values))
            emit("ActionInvoked", "(us)", 6, "default")  # someone else's
            if self.click:
                emit("ActivationToken", "(us)", 7, "token-1")
                emit("ActionInvoked", "(us)", 7, "start")
            else:
                emit("NotificationClosed", "(uu)", 7, 2)
        bus.register_object("/org/freedesktop/Notifications",
                            Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], called)
        bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                      "RequestName", GLib.Variant("(su)", ("org.freedesktop.Notifications", 0)),
                      None, Gio.DBusCallFlags.NONE, -1, None)
        self.ready.set()
        GLib.MainLoop.new(context, False).run()


class Remind(unittest.TestCase):
    def run_remind(self, click, done=False):
        bus = Gio.TestDBus.new(Gio.TestDBusFlags.NONE)
        bus.up()
        self.addCleanup(bus.stop)
        daemon = Daemon(bus.get_bus_address(), click)
        daemon.start()
        self.assertTrue(daemon.ready.wait(5))
        connection = Gio.DBusConnection.new_for_address_sync(
            bus.get_bus_address(), Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
            | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.dict(os.environ, ALMANCA_VERI=folder), \
                mock.patch.object(Gio, "bus_get_sync", return_value=connection), \
                mock.patch.object(reminder, "open_app") as open_app:
            if done:
                store = Store(paths.db_file())
                store.save_day(date.today(), 400, 4, True)
                store.close()
            self.assertEqual(reminder.remind(force=True), 0)
        return daemon.shown, open_app

    def test_click_opens_the_app(self):
        shown, open_app = self.run_remind(click=True)
        self.assertEqual(shown[0][3], "Almanca dersi zamanı")
        open_app.assert_called_once_with("token-1")

    def test_dismissed(self):
        shown, open_app = self.run_remind(click=False)
        self.assertEqual(len(shown), 1)
        open_app.assert_not_called()

    def test_silent_when_the_lesson_is_done(self):
        shown, open_app = self.run_remind(click=True, done=True)
        self.assertEqual(shown, [])


if __name__ == "__main__":
    unittest.main()
