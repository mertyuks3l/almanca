"""The lesson screen: shows one step at a time and reads the answer."""

import random
import time

from gi.repository import Adw, Gdk, GObject, Gtk

from . import check
from .lesson import ASK, BUILD, SHOW
from .practice import PHRASE, QUESTION, Info
from .speaker import word_text


def label(text="", *classes, wrap=True, center=False, selectable=False):
    widget = Gtk.Label(label=text, wrap=wrap, selectable=selectable, focusable=False,
                       xalign=0.5 if center else 0,
                       justify=Gtk.Justification.CENTER if center else Gtk.Justification.LEFT)
    for name in classes:
        widget.add_css_class(name)
    return widget


def box(*children, vertical=True, spacing=12, **properties):
    widget = Gtk.Box(spacing=spacing, **properties,
                     orientation=Gtk.Orientation.VERTICAL if vertical
                     else Gtk.Orientation.HORIZONTAL)
    for child in children:
        widget.append(child)
    return widget


def clear(container):
    while child := container.get_first_child():
        container.remove(child)


def german_label(word, size, center=False, sound=None):
    """The word with its article in the gender's colour."""
    row = box(vertical=False, spacing=10,
              halign=Gtk.Align.CENTER if center else Gtk.Align.START)
    if word.article:
        row.append(label(word.article, size, word.article, wrap=False))
    row.append(label(" / ".join(word.forms), size))
    if sound:
        row.append(sound)
    return row


def with_sound(widget, sound):
    """The text with its listening buttons, or just the text."""
    if not sound:
        return widget
    widget.set_hexpand(True)
    return box(widget, sound, vertical=False, spacing=10)


def conversation(lines, sound=lambda text: None):
    """Speech bubbles: the other one on the left, you on the right.
    sound makes the listening buttons for a line."""
    talk = box(spacing=8)
    for line in lines:
        bubble = box(with_sound(label(line.answers[0], "heading"), sound(line.answers[0])),
                     label(line.turkish, "dim-label"),
                     spacing=2, halign=Gtk.Align.END if line.mine else Gtk.Align.START)
        if not line.mine:
            bubble.prepend(label(line.speaker, "caption", "dim-label"))
        if line.mine:
            bubble.set_margin_start(48)
        else:
            bubble.set_margin_end(48)
        bubble.add_css_class("bubble")
        bubble.add_css_class("mine" if line.mine else "theirs")
        talk.append(bubble)
    return talk


def word_notes(word):
    """English lookalike and false friend, each with its own mark."""
    notes = []
    if word.cognate:
        notes.append(label(f"İngilizce benzeri: {word.cognate}", "lookalike"))
    if word.warning:
        notes.append(label(f"⚠ Yanıltıcı benzer: {word.warning}", "false-friend"))
    return notes


class LessonPage(Gtk.Box):
    __gsignals__ = {"finished": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self, speaker):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.speaker = speaker
        self.heard = ""  # what Ctrl+R repeats
        self.auto_read = True
        self.lesson = self.step = self.pending = None
        self.retried = False

        self.progress = Gtk.ProgressBar()
        self.phase = label("", "dim-label", "heading")
        self.body = box(spacing=18)
        self.feedback = box()
        # Screen readers announce the result
        self.feedback.set_accessible_role(Gtk.AccessibleRole.STATUS)

        self.skip = Gtk.Button(label="Bilmiyorum")
        self.skip.add_css_class("flat")
        self.skip.connect("clicked", lambda _: self._give_up())
        self.accept = Gtk.Button(label="Benim cevabım da doğru", visible=False)
        self.accept.add_css_class("flat")
        self.accept.connect("clicked", lambda _: self._overrule())
        self.main = Gtk.Button(label="Kontrol et", hexpand=True, halign=Gtk.Align.END)
        self.main.add_css_class("suggested-action")
        self.main.add_css_class("pill")
        self.main.connect("clicked", lambda _: self._main_clicked())
        buttons = box(self.skip, self.accept, self.main, vertical=False)

        content = box(self.phase, self.body, self.feedback, spacing=18,
                      margin_top=24, margin_bottom=24, margin_start=18, margin_end=18)
        scroller = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                      child=Adw.Clamp(maximum_size=620, child=content))
        buttons.set_margin_start(18)
        buttons.set_margin_end(18)
        buttons.set_margin_top(12)
        buttons.set_margin_bottom(18)
        # 1, 2, 3... choose an option
        digits = Gtk.EventControllerKey()
        digits.connect("key-pressed", self._digit_pressed)
        self.add_controller(digits)
        replay = Gtk.EventControllerKey()
        replay.connect("key-pressed", self._replay_pressed)
        self.add_controller(replay)
        self.append(self.progress)
        self.append(scroller)
        self.append(Adw.Clamp(maximum_size=656, child=buttons))

    # --- steps ---

    def start(self, lesson, words, known=frozenset()):
        self.lesson, self.words, self.known = lesson, words, known
        self.speaker.warm_up()
        self.nouns = {f for w in words if w.is_noun for f in (*w.forms, w.plural) if f}
        self._next()

    def leave(self):
        """Saves an answer that was already judged but not yet left behind."""
        if self.pending is not None:
            self._save_pending()
        self.step = None
        self._hush()

    def _save_pending(self):
        right, self.pending = self.pending, None
        self.lesson.complete_step(right, time.monotonic() - self.started)

    # --- sound ---

    def _sound(self, text):
        """Buttons that read the text aloud; None without a voice. Only for
        German that may be known already, never for an answer still to give."""
        if not self.speaker.available:
            return None
        self.heard = text
        buttons = box(vertical=False, spacing=2, valign=Gtk.Align.CENTER)
        normal = Gtk.Button(icon_name="audio-volume-high-symbolic", tooltip_text="Dinle (Ctrl+R)")
        slow = Gtk.Button(label="Yavaş", tooltip_text="Yavaş dinle (Ctrl+Shift+R)")
        for button, slowly in ((normal, False), (slow, True)):
            button.set_focus_on_click(False)  # Enter still means "Devam"
            button.set_valign(Gtk.Align.CENTER)
            button.add_css_class("flat")
            button.add_css_class("sound")
            button.connect("clicked", lambda _, slowly=slowly: self._say(text, slowly))
            buttons.append(button)
        return buttons

    def _say(self, text, slow):
        self.heard = text
        self.speaker.say(text, slow)

    def _read_by_itself(self):
        """For a new word or phrase and for the answer, once it was given."""
        if self.auto_read and self.heard:
            self._say(self.heard, False)

    def _replay_pressed(self, _controller, key, _code, state):
        if Gdk.keyval_to_lower(key) != Gdk.KEY_r or not state & Gdk.ModifierType.CONTROL_MASK:
            return False
        if self.heard:
            self._say(self.heard, bool(state & Gdk.ModifierType.SHIFT_MASK))
        return True

    def _hush(self):
        self.heard = ""
        self.speaker.stop()

    def _next(self):
        self._hush()
        self.step = self.lesson.next()
        self.progress.set_fraction(self.lesson.progress)
        if self.step is None:
            self.emit("finished")
            return
        self.started = time.monotonic()
        self.pending, self.retried, self.placed = None, False, []
        self.entry, self.options = None, []
        self.main.set_visible(True)
        clear(self.body)
        clear(self.feedback)
        self.accept.set_visible(False)
        self.skip.set_visible(self.step.kind != SHOW)
        self.main.set_label("Devam" if self.step.kind == SHOW else "Kontrol et")
        {SHOW: self._show_word, ASK: self._ask_word, BUILD: self._ask_sentence,
         QUESTION: self._ask_question}[self.step.kind]()

    def _show_word(self):
        word = self.step.item
        if isinstance(word, Info):
            self.phase.set_label(word.title)
            heading = label(word.heading, "prompt")
            # The heading of a grammar topic or a dialogue is no German to learn
            if self.step.deck == PHRASE:
                heading = with_sound(heading, self._sound(word.heading))
                self._read_by_itself()
            self.body.append(heading)
            for text, style in ((word.text, "title-3"),
                                (word.note, "body")):
                if text:
                    self.body.append(label(text, style))
            if word.context:
                self.body.append(conversation(word.context, self._sound))
            self.main.grab_focus()
            return
        self.phase.set_label("Yeni kelime")
        self.body.append(german_label(word, "german", sound=self._sound(word_text(word))))
        meaning = word.turkish + (f"\n{word.english}" if word.english else "")
        self.body.append(label(meaning, "title-3"))
        if word.plural:
            self.body.append(label(f"Çoğulu: die {word.plural}", "dim-label"))
        for note in word_notes(word):
            self.body.append(note)
        self.main.grab_focus()
        self._read_by_itself()

    def _ask_word(self):
        word, step = self.step.item, self.step
        self.phase.set_label("Bir daha deneyelim" if step.again
                             else "Yeni kelime: Almancası ne?" if step.new
                             else "Tekrar: Almancası ne?")
        self.body.append(label(word.turkish, "prompt"))
        if word.cognate:
            hint = label(f"İngilizce benzeri: {word.cognate}", "lookalike")
            if step.new or step.again:
                self.body.append(hint)
            else:
                button = Gtk.Button(label="İpucu: İngilizce benzerini göster",
                                    halign=Gtk.Align.START, focus_on_click=False)
                button.add_css_class("flat")
                button.connect("clicked", lambda b: (hint.set_visible(True), b.set_visible(False)))
                hint.set_visible(False)
                self.body.append(button)
                self.body.append(hint)
        self._add_entry("der / die / das + kelime" if word.is_noun else "Almancası",
                        articles=word.is_noun)

    def _ask_sentence(self):
        sentence = self.step.item
        self.phase.set_label("Cümleyi Almanca yaz" if self.step.typed
                             else "Cümleyi kur: kelimelere sırayla bas")
        self.body.append(label(sentence.turkish, "prompt"))
        if self.step.typed:
            self._add_entry("Almanca cümle")
            return
        words = check.tiles(sentence, self.nouns)
        order = words[:]
        while len(set(words)) > 1 and order == words:
            random.shuffle(order)
        self.slots = Adw.WrapBox(child_spacing=8, line_spacing=8)
        self.slots.add_css_class("slots")
        self.pool = Adw.WrapBox(child_spacing=8, line_spacing=8)
        for word in order:
            tile = Gtk.Button(label=word)
            tile.add_css_class("tile")
            tile.connect("clicked", self._move_tile)
            self.pool.append(tile)
        self.body.append(self.slots)
        self.body.append(self.pool)
        self.pool.get_first_child().grab_focus()

    def _ask_question(self):
        question = self.step.item
        self.phase.set_label(question.title)
        if question.context:
            self.body.append(conversation(question.context, self._sound))
        if question.prompt:
            self.body.append(label(question.prompt, "prompt"))
        if question.hint:
            self.body.append(label(question.hint, "title-4"))
        if self.step.typed:
            self._add_entry("Cevabın")
            return
        options = list(question.options)
        if question.shuffle:
            random.shuffle(options)
        else:
            options.sort(key=lambda o: check.ARTICLES.index(o))
        choices = box(spacing=8)
        for number, text in enumerate(options, 1):
            button = Gtk.Button(child=label(f"{number}   {text}"))
            button.add_css_class("option")
            if text in check.ARTICLES and question.word:
                button.add_css_class(text)
            button.connect("clicked", self._choose, text)
            self.options.append(button)
            choices.append(button)
        self.body.append(choices)
        self.main.set_visible(False)
        self.options[0].grab_focus()

    def _digit_pressed(self, _controller, key, _code, _state):
        number = Gdk.keyval_to_unicode(key) - ord("1")
        if self.step and self.pending is None and 0 <= number < len(self.options):
            self.options[number].emit("clicked")
            return True
        return False

    def _choose(self, button, text):
        if self.pending is not None:
            return
        right = text == self.step.item.options[0]
        if not right:
            button.add_css_class("chosen-wrong")
        self._judge(right, "")

    def _move_tile(self, tile):
        if self.pending is not None:
            return
        source, target = ((self.slots, self.pool) if tile in self.placed
                          else (self.pool, self.slots))
        source.remove(tile)
        target.append(tile)
        if target is self.slots:
            self.placed.append(tile)
        else:
            self.placed.remove(tile)
        clear(self.feedback)
        # Keep the keyboard going: next free tile, or the check button
        (self.pool.get_first_child() or self.main).grab_focus()

    def _add_entry(self, placeholder, articles=False):
        self.entry = Gtk.Entry(placeholder_text=placeholder, hexpand=True,
                               input_hints=Gtk.InputHints.NO_SPELLCHECK)
        self.entry.add_css_class("reply")
        self.entry.connect("activate", lambda _: self._main_clicked())
        keys = box(vertical=False, spacing=6)
        if articles:
            for article in check.ARTICLES:
                keys.append(self._key(article, self._put_article, article))
            keys.append(Gtk.Separator(margin_start=6, margin_end=6))
        for letter in "äöüß":
            keys.append(self._key(letter, self._put_letter))
        self.keys = keys
        self.body.append(box(self.entry, keys, spacing=10))
        self.entry.grab_focus()

    def _key(self, text, action, *classes):
        button = Gtk.Button(label=text, focus_on_click=False, focusable=False)
        for name in ("key", *classes):
            button.add_css_class(name)
        button.connect("clicked", lambda _: action(text))
        return button

    def _put_letter(self, letter):
        bounds = self.entry.get_selection_bounds()
        if bounds:
            self.entry.delete_selection()
        at = self.entry.get_position()
        before = self.entry.get_text()[:at]
        # A noun starts with a capital: die Übung
        if letter != "ß" and self.step.kind == ASK and self.step.item.is_noun \
                and (not before or before.endswith(" ")):
            letter = letter.upper()
        self.entry.insert_text(letter, at)
        self.entry.grab_focus_without_selecting()
        self.entry.set_position(at + 1)

    def _put_article(self, article):
        parts = self.entry.get_text().split(maxsplit=1)
        if parts and parts[0].lower() in check.ARTICLES:
            parts = parts[1:]
        self.entry.set_text(f"{article} {' '.join(parts)}")
        self.entry.grab_focus_without_selecting()
        self.entry.set_position(-1)

    # --- answers ---

    def _main_clicked(self):
        if self.step is None:
            return
        if self.step.kind == SHOW:
            self.pending = True
        if self.pending is not None:
            self._save_pending()
            self._next()
            return
        if self.step.kind == ASK:
            result = check.check_word(self.step.item, self.entry.get_text(), self.words)
        elif self.step.typed:
            # A grammar gap asks for the exact form
            strict = self.step.kind == QUESTION and not self.step.item.open_answer
            result = check.check_sentence(self.step.item, self.entry.get_text(),
                                          known=self.known, strict=strict)
        else:
            text = " ".join(t.get_label() for t in self.placed)
            result = check.check_sentence(self.step.item, text, typed=False)
            if self.placed and self.pool.get_first_child():
                result = check.Result(check.RETRY, "Bütün kelimeleri kullan.")
        if result.status == check.RETRY:
            if not result.message:
                return  # nothing typed yet
            if self.step.typed is False or not self.retried:
                self.retried = True
                self._show_feedback("retry", result.message)
                if self.entry:
                    self.entry.grab_focus_without_selecting()
                return
        self._judge(result.status == check.RIGHT, result.message, result.typo)

    def _give_up(self):
        if self.pending is None:
            self._judge(False, "")

    def _overrule(self):
        self.pending = True
        self._main_clicked()

    def _judge(self, right, message, typo=False):
        self.pending = right
        if self.entry:
            self.entry.set_editable(False)
            self.entry.set_can_focus(False)
            self.keys.set_sensitive(False)
        elif self.options:
            for button in self.options:
                button.set_can_target(False)
                button.set_focusable(False)
        else:
            self.pool.set_sensitive(False)
            self.slots.set_sensitive(False)
        self.skip.set_visible(False)
        self.main.set_visible(True)
        self.main.set_label("Devam")

        item = self.step.item
        open_answer = self.step.kind == BUILD or (
            self.step.kind == QUESTION and self.step.typed and item.open_answer)
        self.accept.set_visible(not right and open_answer)
        extra = []
        if self.step.kind == QUESTION and not item.word:
            extra.append(self._answer(item.solution or item.answers[0]))
            if item.turkish:
                extra.append(label(item.turkish, "dim-label"))
            if item.answers[1:] and self.step.typed:
                extra.append(label("Bu da olur: " + "  /  ".join(item.answers[1:]), "dim-label"))
            if item.note:
                extra.append(label(item.note))
        elif self.step.kind in (ASK, QUESTION):
            item = getattr(item, "word", None) or item
            extra.append(german_label(item, "answer", sound=self._sound(word_text(item))))
            facts = [item.turkish, item.english,
                     f"çoğulu: die {item.plural}" if item.plural else ""]
            extra.append(label("  ·  ".join(f for f in facts if f), "dim-label"))
            extra += word_notes(item)
        else:
            extra.append(self._answer(item.answers[0]))
            if item.answers[1:]:
                extra.append(label("Bu da olur: " + "  /  ".join(item.answers[1:]), "dim-label"))
            if item.note:
                extra.append(label(item.note))
        self._show_feedback("right" if right else "wrong", message, extra, typo)
        self.main.grab_focus()
        self._read_by_itself()

    def _answer(self, text):
        return with_sound(label(text, "answer", selectable=True), self._sound(text))

    def _show_feedback(self, kind, message, extra=(), typo=False):
        # A new panel each time: a reused one keeps the height of its old text
        title = {"right": "✓ Doğru", "wrong": "✗ Yanlış", "retry": "Bir daha dene"}[kind]
        if typo:
            title = "✓ Doğru sayıldı"
        panel = box(label(title, "heading"), spacing=8)
        panel.add_css_class("panel")
        panel.add_css_class(kind)
        if message:
            panel.append(label(message))
        for widget in extra:
            panel.append(widget)
        clear(self.feedback)
        self.feedback.append(panel)
