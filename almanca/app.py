"""Window, home screen and end-of-lesson screen."""

import os
from datetime import date, timedelta

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import paths  # noqa: E402
from .content import load_sentences, load_words  # noqa: E402
from .lesson import Lesson  # noqa: E402
from .lesson_page import LessonPage, box, clear, german_label, label  # noqa: E402
from .store import WORD, Store  # noqa: E402
from .streak import streak  # noqa: E402

APP_ID = "com.mert_yuksel.Almanca"
WEEKDAYS = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")


def page(*children):
    content = box(*children, spacing=18, margin_top=24, margin_bottom=24,
                  margin_start=18, margin_end=18)
    return Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True,
                              child=Adw.Clamp(maximum_size=620, child=content))


def main_button(text, action):
    button = Gtk.Button(label=text, halign=Gtk.Align.START)
    button.add_css_class("suggested-action")
    button.add_css_class("pill")
    button.connect("clicked", lambda _: action())
    return button


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Almanca",
                         default_width=620, default_height=760)
        self.store = Store(paths.db_file())
        self.lesson = None
        self.closed = False

        self.back = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Ana ekran",
                               visible=False)
        self.back.connect("clicked", lambda _: self.show_home())
        menu = Gio.Menu()
        menu.append("Kelime listesini düzenle", "win.words")
        menu.append("Cümle listesini düzenle", "win.sentences")
        header = Adw.HeaderBar()
        header.pack_start(self.back)
        header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                       tooltip_text="Menü"))
        for name, file in (("words", paths.words_file()), ("sentences", paths.sentences_file())):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda *_, file=file: self.open_file(file))
            self.add_action(action)

        self.banner = Adw.Banner(button_label="Göster")
        self.banner.connect("button-clicked", lambda _: self.show_problems())

        self.streak_number = label("", "streak")
        self.streak_text = label("", "title-4")
        self.longest = label("", "dim-label")
        self.week = box(vertical=False, spacing=6, homogeneous=True)
        series = box(
            box(self.streak_number,
                box(self.streak_text, self.longest, spacing=2, valign=Gtk.Align.CENTER),
                vertical=False, spacing=16),
            self.week, spacing=14)
        series.add_css_class("panel")

        self.today_title = label("", "title-2")
        self.today_text = label()
        self.start = main_button("Derse başla", self.start_lesson)
        today = box(self.today_title, self.today_text, self.start, spacing=12)
        today.add_css_class("panel")
        self.words_text = label()
        self.words_bar = Gtk.ProgressBar()
        known = box(self.words_text, self.words_bar, spacing=10)
        known.add_css_class("panel")
        self.home = box(series, today, known, spacing=18)

        self.lesson_page = LessonPage()
        self.lesson_page.connect("finished", lambda _: self.show_done())
        self.done = box(spacing=18)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.stack.add_named(page(self.home), "home")
        self.stack.add_named(self.lesson_page, "lesson")
        self.stack.add_named(page(self.done), "done")
        view = Adw.ToolbarView(content=self.stack)
        view.add_top_bar(header)
        view.add_top_bar(self.banner)
        self.set_content(view)

        self.connect("close-request", self.on_close)
        # The window may stay open for days, and the lists may be edited meanwhile
        self.connect("notify::is-active", lambda *_: self.is_active() and self.refresh_home())
        self.minute = GLib.timeout_add_seconds(60, self.on_minute)
        self.show_home()

    # --- home ---

    def show_home(self):
        self.lesson_page.leave()
        self.back.set_visible(False)
        self.stack.set_visible_child_name("home")
        self.refresh_home()

    def on_minute(self):
        self.refresh_home()
        return GLib.SOURCE_CONTINUE

    def refresh_home(self):
        if self.closed or self.stack.get_visible_child_name() != "home":
            return
        words, self.problems = load_words(paths.words_file())
        sentences, more = load_sentences(paths.sentences_file())
        self.problems += more
        self.words = words
        self.banner.set_title(f"Listelerde {len(self.problems)} sorunlu satır var, atlandı")
        self.banner.set_revealed(bool(self.problems))

        day = date.today()
        self.refresh_streak(day)
        self.lesson = Lesson(self.store, words, sentences, day)
        state = self.store.day(day)
        nothing = self.lesson.is_empty and not (words or sentences)
        if state.done:
            self.today_title.set_label("Bugünün dersi tamam ✓")
            self.today_text.set_label("Yarın yeni kelimelerle devam.")
        elif nothing:
            self.today_title.set_label("Kelime bulunamadı")
            self.today_text.set_label("Menüden listeyi açıp kontrol et.")
        else:
            self.today_title.set_label("Dersin yarım kaldı" if state.seconds else "Bugünün dersi")
            parts = [(len(self.lesson.new), "yeni kelime"), (len(self.lesson.reviews), "tekrar"),
                     (self.lesson.sentence_count, "cümle")]
            text = ", ".join(f"{n} {name}" for n, name in parts if n)
            self.today_text.set_label(f"{text}. En fazla 10 dakika." if text
                                      else "Bugün tekrar yok, ders hemen tamamlanır.")
        self.start.set_label("Devam et" if state.seconds else "Derse başla")
        self.start.set_visible(not state.done and not nothing)
        if self.start.get_visible():
            self.start.grab_focus()

        seen = len(self.store.cards(WORD).keys() & {w.id for w in words})
        self.words_text.set_label(f"Gördüğün kelimeler: {seen} / {len(words)}")
        self.words_bar.set_fraction(seen / len(words) if words else 0)

    def refresh_streak(self, today):
        days = self.store.finished_days()
        current, longest = streak(days, today)
        self.streak_number.set_label(str(current))
        self.streak_text.set_label(
            "günlük seri" if today in days
            else "günlük seri. Bugünkü dersle devam eder." if current
            else "Seri bugünkü dersle başlar.")
        self.longest.set_label(f"En uzun seri: {longest} gün")
        clear(self.week)
        for back in range(6, -1, -1):
            day = today - timedelta(days=back)
            done = day in days
            cell = box(label(WEEKDAYS[day.weekday()], "caption", center=True),
                       label("✓" if done else "·", "heading", center=True), spacing=2)
            cell.add_css_class("day")
            if done:
                cell.add_css_class("done")
            if not back:
                cell.add_css_class("today")
            self.week.append(cell)

    def open_file(self, file):
        def opened(launcher, result):
            try:
                launcher.launch_finish(result)
            except GLib.Error as error:
                self.alert("Dosya açılamadı", f"{file}\n\n{error.message}")
        Gtk.FileLauncher.new(Gio.File.new_for_path(str(file))).launch(self, None, opened)

    def alert(self, title, text):
        dialog = Adw.AlertDialog(heading=title, body=text)
        dialog.add_response("ok", "Tamam")
        dialog.present(self)

    def show_problems(self):
        shown = self.problems[:12]
        if len(self.problems) > len(shown):
            shown.append(f"... ve {len(self.problems) - len(shown)} tane daha")
        self.alert("Sorunlu satırlar", "\n".join(shown))

    # --- lesson ---

    def start_lesson(self):
        self.refresh_home()  # the day or the lists may have changed
        self.back.set_visible(True)
        self.stack.set_visible_child_name("lesson")
        self.lesson_page.start(self.lesson, self.words)

    def show_done(self):
        lesson = self.lesson
        clear(self.done)
        self.done.append(label("Ders tamamlandı", "title-1"))
        minutes = max(1, round(lesson.seconds / 60))
        self.done.append(label(f"{lesson.asked} sorudan {lesson.right} doğru, {minutes} dakika."
                               if lesson.asked else "Bugünlük bu kadar."))
        current, longest = streak(self.store.finished_days(), lesson.today)
        record = ", en uzun serin!" if current == longest and current > 1 else "."
        self.done.append(label(f"{current} günlük seri{record}", "title-3"))
        if lesson.missed:
            missed = box(label("Bunlar yarın yine gelecek", "heading"), spacing=10)
            missed.add_css_class("panel")
            for item in lesson.missed:
                if hasattr(item, "forms"):
                    missed.append(german_label(item, "answer"))
                else:
                    missed.append(label(item.answers[0], "answer"))
                missed.append(label(item.turkish, "dim-label"))
            self.done.append(missed)
        home = main_button("Ana ekran", self.show_home)
        self.done.append(home)
        self.stack.set_visible_child_name("done")
        home.grab_focus()

    def on_close(self, _):
        self.lesson_page.leave()
        self.closed = True
        GLib.source_remove(self.minute)
        self.store.close()
        return False


class App(Adw.Application):
    def __init__(self):
        # Another data folder means a separate instance (used by the tests)
        flags = (Gio.ApplicationFlags.NON_UNIQUE if os.environ.get("ALMANCA_VERI")
                 else Gio.ApplicationFlags.DEFAULT_FLAGS)
        super().__init__(application_id=APP_ID, flags=flags)

    def do_startup(self):
        Adw.Application.do_startup(self)
        paths.prepare()
        css = Gtk.CssProvider()
        css.load_from_path(str(paths.PACKAGE / "style.css"))
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        # The stylesheet's dark section doesn't follow libadwaita by itself
        manager = Adw.StyleManager.get_default()

        def follow_theme(*_):
            css.set_property("prefers-color-scheme",
                             Gtk.InterfaceColorScheme.DARK if manager.get_dark()
                             else Gtk.InterfaceColorScheme.LIGHT)
        manager.connect("notify::dark", follow_theme)
        follow_theme()

    def do_activate(self):
        (self.get_active_window() or Window(self)).present()
