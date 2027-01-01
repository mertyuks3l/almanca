"""Drives the real window through a lesson and saves pictures of it.

    python -m tests.ui_run <folder for the pictures> [--dark] [--serbest] [--seviye=A2] [--ses]

--serbest plays free practice instead of the daily lesson, --seviye picks its level.
--ses uses the installed voice and your prepared clips; nothing is really played.

Uses a temporary data folder, never your own progress. tests/hidden.sh runs it
without showing a window (needs kwin).
"""

import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

os.environ["ALMANCA_VERI"] = tempfile.mkdtemp()
if SOUND := "--ses" in sys.argv:
    os.environ["ALMANCA_SES"] = str(Path.home() / ".local/lib/almanca/ses")
    recorded = Path.home() / ".local/share/almanca/sesler"
    if recorded.is_dir():
        (Path(os.environ["ALMANCA_VERI"]) / "sesler").symlink_to(recorded)
    players = Path(tempfile.mkdtemp())
    (players / "pw-play").write_text('#!/bin/sh\necho "$1" >>"$ALMANCA_VERI/played"\n')
    (players / "pw-play").chmod(0o755)
    os.environ["PATH"] = f"{players}:{os.environ['PATH']}"

from almanca import app as ui, check  # noqa: E402
from almanca.app import Adw, GLib, Gtk  # noqa: E402
from gi.repository import Gsk  # noqa: E402
from almanca.lesson import ASK, Step  # noqa: E402
from almanca.practice import PHRASE  # noqa: E402
from almanca.speaker import speakable  # noqa: E402

SHOTS = Path(sys.argv[1])
SHOTS.mkdir(parents=True, exist_ok=True)


def shot(window, name):
    paintable = Gtk.WidgetPaintable.new(window)
    node = None
    wait(250)
    for _ in range(20):  # empty while a layout is still pending
        wait(100)
        snapshot = Gtk.Snapshot()
        paintable.snapshot(snapshot, window.get_width(), window.get_height())
        if node := snapshot.to_node():
            break
    renderer = Gsk.CairoRenderer()
    renderer.realize(None)
    renderer.render_texture(node, None).save_to_png(str(SHOTS / f"{name}.png"))
    renderer.unrealize()
    check_heights(window.stack.get_visible_child())


def wait(ms):
    loop = GLib.MainLoop()
    GLib.timeout_add(ms, loop.quit)
    loop.run()


def feedback(p):
    texts, todo = [], [p.feedback]
    while todo:
        w = todo.pop(0)
        if isinstance(w, Gtk.Label):
            texts.append(w.get_label())
        child = w.get_first_child()
        while child:
            todo.append(child)
            child = child.get_next_sibling()
    return texts


def build(p, words):
    for word in words:
        tile = p.pool.get_first_child()
        while tile.get_label() != word:
            tile = tile.get_next_sibling()
        tile.emit("clicked")


def check_heights(widget):
    """Nothing may be squeezed below the height its text needs."""
    child = widget.get_first_child()
    while child:
        # Ready-made rows lay themselves out; only our own boxes are checked
        if child.get_mapped() and child.get_width() > 0 and not isinstance(child, Gtk.ListBox):
            _, outer = child.compute_bounds(child)  # with padding, like measure()
            # measure() counts margins, the bounds don't; +2: rounding may wrap text
            width = (int(outer.size.width) + 2
                     + child.get_margin_start() + child.get_margin_end())
            need = (child.measure(Gtk.Orientation.VERTICAL, width)[0]
                    - child.get_margin_top() - child.get_margin_bottom())
            # a page longer than the window scrolls
            assert isinstance(child, Gtk.Viewport) or outer.size.height >= need, (child, outer.size.height, need)
            check_heights(child)
        child = child.get_next_sibling()


def rows(window):
    """The list rows of the open practice list, by title."""
    found, todo = {}, [window.practice_list]
    while todo:
        w = todo.pop()
        if isinstance(w, Adw.ActionRow):
            found[w.get_title()] = w
        child = w.get_first_child()
        while child:
            todo.append(child)
            child = child.get_next_sibling()
    return found


def press(widget):
    assert widget.get_sensitive() and widget.get_visible(), widget
    widget.emit("clicked")


def sound_buttons(widget):
    found, todo = [], [widget]
    while todo:
        w = todo.pop(0)
        if w.has_css_class("sound"):
            found.append(w)
        child = w.get_first_child()
        while child:
            todo.append(child)
            child = child.get_next_sibling()
    return found


def played():
    log = Path(os.environ["ALMANCA_VERI"]) / "played"
    return log.read_text().split() if log.exists() else []


def hear(action):
    """Runs the action and waits for the clip it plays."""
    before = len(played())
    action()
    for _ in range(100):
        if len(played()) > before:
            break
        wait(50)
    assert len(played()) == before + 1, "nothing was played"
    wait(50)
    return Path(played()[-1])


said = []


def note_speech(window):
    """Notes what the app says, by itself or after a click."""
    say = window.speaker.say
    window.speaker.say = lambda text, slow=False: (said.append(text), say(text, slow))


def check_sound(p):
    """Right after a step is drawn: an open question gives nothing away."""
    step = p.step
    context = getattr(step.item, "context", ())
    buttons = len(sound_buttons(p.body)) + len(sound_buttons(p.feedback))
    if not SOUND:
        assert not buttons and not p.heard
    elif step.kind != "show" and p.pending is None:
        assert buttons == 2 * len(context), (buttons, step)
        assert p.heard == (context[-1].answers[0] if context else "")
    elif step.kind != "show":
        assert sound_buttons(p.feedback) and p.heard, step
    # By itself it reads new words and phrases, and answers once they are given
    aloud = SOUND and p.auto_read and (
        p.pending is not None if step.kind != "show"
        else hasattr(step.item, "forms") or step.deck == PHRASE)
    assert said == ([p.heard] if aloud else []), (said, p.heard, step)
    said.clear()


def play(window, name=None):
    """Plays the open round; the first question is answered wrong.
    Takes one picture of each kind of step."""
    p = window.lesson_page
    missed, pictured = False, set()
    while step := p.step:
        item = step.item
        kind = f"{step.kind}-{'typed' if step.typed else 'choice'}"
        new_kind = name and kind not in pictured
        pictured.add(kind)
        check_sound(p)
        if new_kind:
            shot(window, f"{name}-{kind}")
        if step.kind == "show":
            press(p.main)
            continue
        if not missed:
            missed = True
            if p.options:
                wrong = next(b for b in p.options
                             if not b.get_child().get_label().endswith("   " + item.options[0]))
                press(wrong)
            else:
                press(p.skip)
            assert p.pending is False
        else:
            if p.options:
                n = next(i for i, b in enumerate(p.options)
                         if b.get_child().get_label().endswith("   " + item.options[0]))
                assert p._digit_pressed(None, ord("1") + n, 0, 0)
            elif step.kind == "build" and not step.typed:
                build(p, check.tiles(item, p.nouns))
                press(p.main)
            else:
                p.entry.set_text(item.german if step.kind == "ask" else item.answers[0])
                p.entry.emit("activate")
            assert p.pending is True, item
        check_sound(p)
        if new_kind:
            shot(window, f"{name}-{kind}-answered")
        press(p.main)
    assert window.stack.get_visible_child_name() == "done"


def practice(window):
    """Every practice list: open it, play its rounds, go back."""
    day = window.store.day(date.today())
    for number, (title, _, section) in enumerate(window.sections()):
        window.show_section(section)
        shot(window, f"p{number}-list")
        for n, row in enumerate(rows(window)):
            rows(window)[row].emit("activated")
            play(window, f"p{number}-{n}" if n < (3 if not number else 1) else None)
            if not n:
                shot(window, f"p{number}-done")
                window.start_round(window.round)  # one more round, left halfway
                said.clear()
            window.go_back()
            assert window.stack.get_visible_child_name() == "practice"
        window.go_back()
        assert window.stack.get_visible_child_name() == "home", title
    assert window.store.day(date.today()) == day
    assert window.streak_number.get_label() == "4"


def drive_practice(window):
    """Only free practice, as on the day after a first lesson."""
    Gtk.Settings.get_default().set_property("gtk-enable-animations", False)
    today = date.today()
    level = next((a.split("=")[1] for a in sys.argv if a.startswith("--seviye=")), "A1")
    window.level_buttons.set_active_name(level)
    assert window.level == level and window.store.setting("seviye", "A1") == level
    for word in window.words[:5]:
        window.store.grade("kelime", word.id, True, today - timedelta(days=1))
    for back in range(4):
        window.store.save_day(today - timedelta(days=back), 400, 4, True)
    window.refresh_home()
    note_speech(window)
    practice(window)
    window.close()
    print(f"arayüz testi tamam (serbest çalışma, {level})")


def drive(window):
    for back in (1, 2, 3, 5, 6):
        window.store.save_day(date.today() - timedelta(days=back), 400, 4, True)
    window.refresh_home()
    assert window.streak_number.get_label() == "3"
    Gtk.Settings.get_default().set_property("gtk-enable-animations", False)
    p = window.lesson_page
    shot(window, "1-home")
    for level in ui.LEVELS[1:]:  # another level brings its own words
        window.level_buttons.set_active_name(level)
        assert {w.id.split("-")[0] for w in window.lesson.new} == {level.lower()}
        assert level in window.words_text.get_label()
        window.show_section(window.grammar_section)
        assert window.studio.gaps[0].id.startswith(level.lower())
        window.go_back()
    shot(window, "1-home-level")
    window.level_buttons.set_active_name("A1")
    note_speech(window)
    assert window.sound_switch.get_mapped() == SOUND
    if SOUND:
        first_word = hear(lambda: window.start.emit("clicked"))
    else:
        window.start.emit("clicked")
    seen, asked, built = 0, 0, 0
    while p.step:
        step, item = p.step, p.step.item
        if step.kind == "show":
            seen += 1
            check_sound(p)
            if seen == 1:
                shot(window, "2-new")
                if SOUND:
                    normal, slow = sound_buttons(p.body)
                    first = hear(lambda: press(normal))
                    assert first == first_word
                    slower = hear(lambda: press(slow))
                    assert slower.stat().st_size > 1.2 * first.stat().st_size
                    r, ctrl = ui.Gdk.KEY_r, ui.Gdk.ModifierType.CONTROL_MASK
                    shift = ui.Gdk.ModifierType.SHIFT_MASK
                    assert hear(lambda: p._replay_pressed(None, r, 0, ctrl)) == first
                    assert hear(lambda: p._replay_pressed(
                        None, ui.Gdk.KEY_R, 0, ctrl | shift)) == slower
                    assert not p._replay_pressed(None, r, 0, ui.Gdk.ModifierType(0))
                    assert p.main.has_focus() or window.get_focus() is p.main
                    said.clear()
            p.main.emit("clicked")
            continue
        if step.kind == "ask":
            asked += 1
            check_sound(p)
            p.main.emit("clicked")
            assert p.pending is None, "an empty answer must not count"
            if item.is_noun and not step.again and item.forms[0] == "Wasser":
                p.entry.set_text("Wasser")
                p.entry.emit("activate")
                assert p.pending is None and "Artikeliyle" in feedback(p)[1]
                shot(window, "3-retry")
                p._put_article("die")
                assert p.entry.get_text() == "die Wasser"
                p.entry.emit("activate")
                assert p.pending is False and "artikel yanlış" in feedback(p)[1]
                shot(window, "4-wrong")
            else:
                slip = item.forms[0] == "Milch"
                p.entry.set_text("die Milhc" if slip else item.german)
                p.entry.emit("activate")
                assert p.pending is True, item
                if slip:
                    assert feedback(p)[:2] == ["✓ Doğru sayıldı",
                                               "Ufak bir yazım hatası: Milhc değil, Milch."]
                    shot(window, "5-typo")
                if step.again:
                    shot(window, "5-right")
            check_sound(p)
            if SOUND and asked == 1:  # the answer really gets to the player
                text = speakable(p.heard)
                clip = str(window.speaker.recording(text, False) or window.speaker.clip(text, False))
                for _ in range(100):
                    if clip in played():
                        break
                    wait(50)
                assert played()[-1] == clip
            p.main.emit("clicked")
            continue
        built += 1
        check_sound(p)
        if built == 3 and SOUND:  # switched off: only the buttons speak
            window.sound_switch.set_active(False)
            assert window.store.setting("otomatik_okuma") == "0" and not p.auto_read
        words = check.tiles(item, p.nouns)
        if built == 1:
            build(p, words[:1])
            p.main.emit("clicked")
            assert p.pending is None, "unused tiles left"
            shot(window, "6-tiles")
            build(p, words[1:])
        elif built == 2:
            build(p, words[::-1])
        else:
            build(p, words)
        p.main.emit("clicked")
        check_sound(p)
        if built == 2:
            assert p.pending is False and p.accept.get_visible()
            shot(window, "7-sentence-wrong")
            p.accept.emit("clicked")
            continue
        assert p.pending is True, item
        p.main.emit("clicked")
    assert (seen, asked, built) == (5, 6, 4), (seen, asked, built)
    shot(window, "8-done")
    window.show_home()
    assert window.streak_number.get_label() == "4"
    assert "4 gün" in window.longest.get_label()
    assert not window.start.get_visible()
    shot(window, "9-home-done")
    window.home.get_ancestor(Gtk.ScrolledWindow).get_vadjustment().set_value(10_000)
    shot(window, "9-home-settings")

    # Letter buttons: at the cursor, capital at the start of a noun
    p.step = Step(ASK, next(w for w in window.words if w.is_noun))
    p._ask_word()
    p.entry.set_text("die bung")
    p.entry.set_position(4)
    p._put_letter("ü")
    assert p.entry.get_text() == "die Übung", p.entry.get_text()
    p.entry.set_text("T r")
    p.entry.set_position(1)
    p._put_letter("ü")
    assert p.entry.get_text() == "Tü r"
    p.step = None
    if SOUND:
        # The setting lasts; a failure stops only the automatic reading, until the next start
        again = ui.Window(window.get_application())
        assert not again.sound_switch.get_active() and not again.lesson_page.auto_read
        again.sound_switch.set_active(True)
        assert again.lesson_page.auto_read
        told = []
        again.alert = lambda *text: told.append(text)
        again.sound_failed("Deneme")
        assert told == [("Ses çalınamadı", "Deneme")]
        assert not again.lesson_page.auto_read and again.sound_switch.get_active()
        again.on_close(None)  # close() does nothing for a window never shown
        again.destroy()
    window.close()
    print("arayüz testi tamam (günlük ders)")


def activate(app):
    def run():
        try:
            run_part = drive_practice if "--serbest" in sys.argv else drive
            run_part(app.get_active_window())
        except BaseException:
            import traceback
            traceback.print_exc()
            os._exit(1)
        return False
    GLib.timeout_add(500, run)


if "--dark" in sys.argv:
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
application = ui.App()
application.connect_after("activate", activate)
sys.exit(application.run([]))
