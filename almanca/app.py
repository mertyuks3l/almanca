"""Window, home screen and end-of-lesson screen."""

import os
import subprocess
from datetime import date, timedelta

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

from . import APP_ID, check, paths, reminder  # noqa: E402
from .content import LEVELS, load_level  # noqa: E402
from .lesson import Lesson  # noqa: E402
from .lesson_page import LessonPage, box, clear, german_label, label  # noqa: E402
from .practice import DIALOGUE, GRAMMAR, PHRASE, Studio  # noqa: E402
from .speaker import Speaker  # noqa: E402
from .store import WORD, Store  # noqa: E402
from .streak import streak  # noqa: E402

LISTS = (("Kelime listesini düzenle", "kelimeler"),
         ("Cümle listesini düzenle", "cumleler"),
         ("Tabir listesini düzenle", "tabirler"),
         ("Dilbilgisi listesini düzenle", "dilbilgisi"),
         ("Diyalog listesini düzenle", "diyaloglar"))
WEEKDAYS = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")


def page(*children):
    content = box(*children, spacing=18, margin_top=24, margin_bottom=24,
                  margin_start=18, margin_end=18)
    return Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True,
                              child=Adw.Clamp(maximum_size=620, child=content))


def list_row(title, subtitle, action, enabled=True):
    row = Adw.ActionRow(title=title, subtitle=subtitle, use_markup=False,
                        activatable=enabled, sensitive=enabled)
    row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
    row.connect("activated", lambda _: action())
    return row


def boxed_list(*rows):
    group = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
    group.add_css_class("boxed-list")
    for row in rows:
        group.append(row)
    return group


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
        self.studio = Studio(self.store)
        self.level = self.store.setting("seviye")
        if self.level not in LEVELS:
            self.level = LEVELS[0]
        self.round = None  # builds the current practice round, None in the daily lesson
        self.section = None  # the open practice list

        self.back = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Ana ekran",
                               visible=False)
        self.back.connect("clicked", lambda _: self.go_back())
        menu = Gio.Menu()
        for title, name in LISTS:
            menu.append(title, f"win.{name}")
        header = Adw.HeaderBar()
        header.pack_start(self.back)
        header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                       tooltip_text="Menü"))
        for _, name in LISTS:
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda *_, name=name: self.open_file(
                paths.list_file(name, self.level)))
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
        practice = box(
            label("Serbest çalışma", "title-2"),
            label("İstediğin kadar. Seriyi etkilemez.", "dim-label"),
            boxed_list(*(list_row(title, subtitle, lambda s=section: self.show_section(s))
                         for title, subtitle, section in self.sections())), spacing=10)
        self.speaker = Speaker(self.sound_failed)
        self.home = box(series, self.build_levels(), today, practice, known, self.build_sound(),
                        self.build_reminder(), spacing=18)

        self.lesson_page = LessonPage(self.speaker)
        self.lesson_page.auto_read = self.sound_switch.get_active()
        self.lesson_page.connect("finished", lambda _: self.show_done())
        self.done = box(spacing=18)
        self.practice_list = box(spacing=18)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.stack.add_named(page(self.home), "home")
        self.stack.add_named(self.lesson_page, "lesson")
        self.stack.add_named(page(self.done), "done")
        self.stack.add_named(page(self.practice_list), "practice")
        view = Adw.ToolbarView(content=self.stack)
        view.add_top_bar(header)
        view.add_top_bar(self.banner)
        self.set_content(view)

        # The stylesheet's dark colours hang on this class
        self.theme = Adw.StyleManager.get_default()
        self.theme_handler = self.theme.connect("notify::dark", self.follow_theme)
        self.follow_theme()

        self.connect("close-request", self.on_close)
        # The window may stay open for days, and the lists may be edited meanwhile
        self.connect("notify::is-active", lambda *_: self.is_active() and self.refresh_home())
        self.minute = GLib.timeout_add_seconds(60, self.on_minute)
        self.show_home()

    def build_levels(self):
        self.level_buttons = Adw.ToggleGroup(homogeneous=True, hexpand=True)
        for level in LEVELS:
            self.level_buttons.add(Adw.Toggle(name=level, label=level))
        self.level_buttons.set_active_name(self.level)
        self.level_buttons.update_property([Gtk.AccessibleProperty.LABEL], ["Seviye"])
        self.level_buttons.connect("notify::active-name", self.level_changed)
        return box(box(label("Seviye", "heading", wrap=False), self.level_buttons,
                       vertical=False, spacing=14),
                   label("Yeni kelimeler ve serbest çalışma bu seviyeden gelir. "
                         "Öğrendiğin kelimelerin tekrarı hepsinde sürer.", "dim-label"),
                   spacing=8)

    def level_changed(self, *_):
        self.level = self.level_buttons.get_active_name()
        self.store.set_setting("seviye", self.level)
        self.refresh_home()

    def follow_theme(self, *_):
        if self.theme.get_dark():
            self.add_css_class("dark-mode")
        else:
            self.remove_css_class("dark-mode")

    # --- sound ---

    def build_sound(self):
        self.sound_switch = Adw.SwitchRow(
            title="Otomatik okuma", active=self.store.setting("otomatik_okuma", "1") == "1",
            subtitle="Yeni kelimeyi ve cevabını verdikten sonra doğrusunu seslendirir")
        self.sound_switch.connect("notify::active", self.sound_changed)
        group = boxed_list(self.sound_switch)
        group.set_visible(self.speaker.available)
        return group

    def sound_changed(self, *_):
        on = self.sound_switch.get_active()
        self.store.set_setting("otomatik_okuma", "1" if on else "0")
        self.lesson_page.auto_read = on

    def sound_failed(self, text):
        # Not the same message at every step: until the next start only the buttons try
        self.lesson_page.auto_read = False
        self.alert("Ses çalınamadı", text)

    # --- reminder ---

    def build_reminder(self):
        on, at = reminder.saved(self.store)
        hour, minute = map(int, at.split(":"))
        self.reminder_timeout = 0
        self.reminder_switch = Adw.SwitchRow(title="Günlük hatırlatma", active=on,
                                             subtitle="Ders bittiyse bildirim gelmez")
        self.reminder_switch.connect("notify::active", self.reminder_changed)
        self.hour = self.time_spin(hour, 23, 1, "Saat")
        self.minute_spin = self.time_spin(minute, 59, 5, "Dakika")
        row = Adw.ActionRow(title="Hatırlatma saati")
        row.add_suffix(box(self.hour, label(":", wrap=False), self.minute_spin,
                           vertical=False, spacing=6, valign=Gtk.Align.CENTER))
        self.reminder_switch.bind_property("active", row, "sensitive",
                                           GObject.BindingFlags.SYNC_CREATE)
        group = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        group.add_css_class("boxed-list")
        group.append(self.reminder_switch)
        group.append(row)
        if problem := reminder.problem():
            group.set_sensitive(False)
            self.reminder_switch.set_subtitle(problem)
        return group

    def time_spin(self, value, highest, step, name):
        spin = Gtk.SpinButton(adjustment=Gtk.Adjustment(value=value, upper=highest,
                                                        step_increment=step),
                              numeric=True, wrap=True, width_chars=2,
                              orientation=Gtk.Orientation.HORIZONTAL)
        spin.update_property([Gtk.AccessibleProperty.LABEL], [name])

        def two_digits(s):
            s.set_text(f"{s.get_value_as_int():02d}")
            return True
        spin.connect("output", two_digits)
        two_digits(spin)
        spin.connect("value-changed", self.reminder_changed)
        return spin

    def reminder_changed(self, *_):
        """Waits until the clicking stops, then sets the timer once."""
        if self.reminder_timeout:
            GLib.source_remove(self.reminder_timeout)
        self.reminder_timeout = GLib.timeout_add(700, self.apply_reminder)

    def apply_reminder(self):
        self.reminder_timeout = 0
        at = f"{self.hour.get_value_as_int():02d}:{self.minute_spin.get_value_as_int():02d}"
        try:
            reminder.schedule(self.store, self.reminder_switch.get_active(), at)
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            self.alert("Hatırlatma ayarlanamadı", str(error))
        return GLib.SOURCE_REMOVE

    # --- home ---

    def show_home(self):
        self.lesson_page.leave()
        self.back.set_visible(False)
        self.round = None
        self.stack.set_visible_child_name("home")
        self.refresh_home()

    def on_minute(self):
        self.refresh_home()
        return GLib.SOURCE_CONTINUE

    def refresh_home(self):
        if self.closed or self.stack.get_visible_child_name() != "home":
            return
        self.load_lists()
        words, sentences = self.words, self.studio.sentences
        self.banner.set_title(f"Listelerde {len(self.problems)} sorunlu satır var, atlandı")
        self.banner.set_revealed(bool(self.problems))

        day = date.today()
        self.refresh_streak(day)
        self.lesson = Lesson(self.store, words, sentences, day,
                             other_words=self.studio.other_words,
                             other_sentences=self.other_sentences)
        state = self.store.day(day)
        nothing = self.lesson.is_empty and not (words or sentences)
        if state.done:
            self.today_title.set_label("Bugünün dersi tamam ✓")
            self.today_text.set_label("Yarın yeni kelimelerle devam. Bugün daha fazlası için serbest çalış.")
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
        self.words_text.set_label(f"Gördüğün {self.level} kelimeleri: {seen} / {len(words)}")
        self.words_bar.set_fraction(seen / len(words) if words else 0)

    def load_lists(self):
        levels = [load_level(name, lambda file, name=name: paths.list_file(file, name))
                  for name in LEVELS]
        chosen = levels.pop(LEVELS.index(self.level))
        self.words = chosen.words
        self.studio.use(chosen, [w for level in levels for w in level.words])
        self.other_sentences = [s for level in levels for s in level.sentences]
        self.every_word = self.words + self.studio.other_words
        self.problems = [p for level in (chosen, *levels) for p in level.problems]
        self.known = check.known_words(
            self.every_word, *(items for level in (chosen, *levels) for items in
                               (level.sentences, level.phrases, *level.dialogues.values())))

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

    def go_back(self):
        """From a practice round to its list, otherwise to the home screen."""
        if self.round and self.stack.get_visible_child_name() in ("lesson", "done"):
            self.lesson_page.leave()
            self.show_section(self.section)
        else:
            self.show_home()

    # --- free practice ---

    def sections(self):
        return (
            ("Kelime ve cümle", "Zor kelimeler, der/die/das, ek cümleler, yeni kelimeler",
             self.word_section),
            ("Tabirler", "Kalıplar ve deyimler, konu konu", self.phrase_section),
            ("Dilbilgisi", "Kısa anlatım, ardından boşluk doldurma", self.grammar_section),
            ("Diyaloglar", "Kafede, doktorda, trende: sıra sana gelince konuş",
             self.dialogue_section),
        )

    def show_section(self, section):
        self.section, self.round = section, None
        self.load_lists()
        title, text, rows = section()
        clear(self.practice_list)
        self.practice_list.append(label(f"{title} · {self.level}", "title-1"))
        if text:
            self.practice_list.append(label(text))
        self.practice_list.append(boxed_list(*rows))
        self.back.set_visible(True)
        self.stack.set_visible_child_name("practice")

    def word_section(self):
        studio = self.studio
        hard, nouns = len(studio.hard_words()), len(studio.seen_nouns())
        seen, unseen = len(studio.seen_words()), len(studio.unseen_words())
        first = "Önce günlük dersi yap"
        return "Kelime ve cümle", "", [
            list_row("Zorlandığın kelimeler",
                     f"Takıldığın {hard} kelime, yanında en yeniler" if hard
                     else "Şimdilik takıldığın yok, en yeniler sorulur" if seen else first,
                     lambda: self.start_round(studio.word_round), bool(seen)),
            list_row("der, die, das", f"Gördüğün {nouns} isimle hızlı tur" if nouns else first,
                     lambda: self.start_round(studio.article_round), bool(nouns)),
            list_row("Ek cümleler", "8 cümle kur",
                     lambda: self.start_round(studio.sentence_round), bool(studio.sentences)),
            list_row("5 yeni kelime daha",
                     "Önümüzdeki günlerde tekrar sayısını artırır" if unseen
                     else "Listedeki bütün kelimeleri gördün",
                     lambda: self.start_round(studio.new_word_round), bool(unseen)),
        ]

    def count_text(self, deck, items):
        seen, due = self.studio.counts(deck, items)
        text = f"{seen} / {len(items)} görüldü"
        return f"{text}, {due} tekrar zamanı gelen" if due else text

    def phrase_section(self):
        studio = self.studio
        rows = [list_row("Karışık tur", self.count_text(PHRASE, studio.phrases),
                         lambda: self.start_round(studio.phrase_round), bool(studio.phrases))]
        for topic in studio.phrase_topics():
            items = [p for p in studio.phrases if p.topic == topic]
            rows.append(list_row(topic, self.count_text(PHRASE, items), lambda topic=topic:
                                 self.start_round(lambda: studio.phrase_round(topic))))
        return "Tabirler", "Önce tanırsın, sonra kutucuklarla kurar, en sonunda yazarsın.", rows

    def grammar_section(self):
        studio = self.studio
        rows = []
        for topic in studio.grammar:
            items = [g for g in studio.gaps if g.topic == topic]
            rows.append(list_row(topic, self.count_text(GRAMMAR, items), lambda topic=topic:
                                 self.start_round(lambda: studio.grammar_round(topic)),
                                 bool(items)))
        return "Dilbilgisi", "Kolaydan zora. İlk turda seçersin, sonra yazarsın.", rows

    def dialogue_section(self):
        studio = self.studio
        rows = []
        for title, lines in studio.dialogues.items():
            mine = [line for line in lines if line.mine]
            rows.append(list_row(title, self.count_text(DIALOGUE, mine), lambda title=title:
                                 self.start_round(lambda: studio.dialogue_round(title)),
                                 bool(mine)))
        return "Diyaloglar", "İlk seferde uygun cevabı seçersin, sonra kendin yazarsın.", rows

    def start_round(self, build):
        self.round = build
        self.lesson = build()
        self.back.set_visible(True)
        self.stack.set_visible_child_name("lesson")
        self.lesson_page.start(self.lesson, self.every_word, self.known)

    # --- daily lesson ---

    def start_lesson(self):
        self.refresh_home()  # the day or the lists may have changed
        self.back.set_visible(True)
        self.stack.set_visible_child_name("lesson")
        self.lesson_page.start(self.lesson, self.every_word, self.known)

    def show_done(self):
        lesson = self.lesson
        clear(self.done)
        self.done.append(label("Tur tamamlandı" if self.round else "Ders tamamlandı", "title-1"))
        minutes = max(1, round(lesson.seconds / 60))
        self.done.append(label(f"{lesson.asked} sorudan {lesson.right} doğru, {minutes} dakika."
                               if lesson.asked else "Bugünlük bu kadar."))
        if not self.round:
            current, longest = streak(self.store.finished_days(), lesson.today)
            record = ", en uzun serin!" if current == longest and current > 1 else "."
            self.done.append(label(f"{current} günlük seri{record}", "title-3"))
        if lesson.missed:
            missed = box(label("Bunlara yeniden bak" if self.round
                               else "Bunlar yarın yine gelecek", "heading"), spacing=10)
            missed.add_css_class("panel")
            for item in lesson.missed:
                item = getattr(item, "word", None) or item
                if hasattr(item, "forms"):
                    missed.append(german_label(item, "answer"))
                else:
                    missed.append(label(getattr(item, "solution", "") or item.answers[0],
                                        "answer"))
                missed.append(label(item.turkish, "dim-label"))
            self.done.append(missed)
        if self.round:
            home = main_button("Bir tur daha", lambda: self.start_round(self.round))
            other = Gtk.Button(label="Listeye dön")
            other.add_css_class("pill")
            other.connect("clicked", lambda _: self.go_back())
            self.done.append(box(home, other, vertical=False))
        else:
            home = main_button("Ana ekran", self.show_home)
            self.done.append(home)
        self.stack.set_visible_child_name("done")
        home.grab_focus()

    def on_close(self, _):
        self.lesson_page.leave()
        if self.reminder_timeout:
            GLib.source_remove(self.reminder_timeout)
            self.apply_reminder()
        self.closed = True
        self.theme.disconnect(self.theme_handler)
        GLib.source_remove(self.minute)
        self.speaker.close()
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

    def do_activate(self):
        (self.get_active_window() or Window(self)).present()
