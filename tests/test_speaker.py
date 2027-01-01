"""The voice with a pretend Piper and a pretend player: makes no sound."""

import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gi.repository import GLib

from almanca import paths, speaker
from almanca.content import load_level
from almanca.speaker import Speaker, speakable, word_text

PIPER = """
from types import SimpleNamespace
class SynthesisConfig:
    def __init__(self, length_scale): self.length_scale = length_scale
class PiperConfig:
    def from_dict(values): return SimpleNamespace(**values)
class PiperVoice:
    def __init__(self, config, session): self.config = config
    def synthesize(self, text, syn_config):
        if "kaputt" in text: raise ValueError("geht nicht")
        if "Absturz" in text: raise SystemExit(1)
        yield SimpleNamespace(audio_int16_bytes=bytes(int(200 * syn_config.length_scale) * 2))
"""

ONNX = """
class SessionOptions:
    def add_session_config_entry(self, name, value): pass
def InferenceSession(model, sess_options, providers): return None
"""


def until(condition, seconds=10):
    context, end = GLib.MainContext.default(), time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        context.iteration(False)
        time.sleep(0.005)
    return condition()


class Text(unittest.TestCase):
    def test_what_the_voice_reads_wrongly(self):
        for text, spoken in (
                ("ich", "ich."), ("Wie geht's?", "Wie geht's?"),
                ("Ja, um 15:20 Uhr von Gleis 7.", "Ja, um 15 Uhr 20 von Gleis 7."),
                ("um 9:00 Uhr", "um 9 Uhr."), ("um 9:05 Uhr", "um 9 Uhr 5."),
                ("Die Häuser wurden 1990 gebaut.", "Die Häuser wurden 19 hundert 90 gebaut."),
                ("Das kostet 1500 Euro.", "Das kostet 1500 Euro."),
                ("Im 19. Jahrhundert war es so.", "Im neunzehnten Jahrhundert war es so."),
                ("800 Euro, bitte.", "800 Euro, bitte."),
                ("Er kam. = Er ist gekommen.", "Er kam. Er ist gekommen.")):
            self.assertEqual(speakable(text), spoken)

    def test_words(self):
        words = {w.forms[0]: w for w in load_level(
            "A1", lambda name: paths.SEED / f"{name}.csv").words}
        self.assertEqual(word_text(words["Wasser"]), "das Wasser")
        self.assertEqual(word_text(words["bezahlen"]), "bezahlen, zahlen")


class Speaking(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        bin = self.home / "ses/venv/bin"
        bin.mkdir(parents=True)
        (self.home / "ses/piper_tts.py").write_text(PIPER)
        (self.home / "ses/onnxruntime.py").write_text(ONNX)
        (self.home / "ses/test.onnx").write_text("")
        (self.home / "ses/test.onnx.json").write_text('{"sample_rate": 1000}')
        self.script(bin / "python", f'PYTHONPATH="{self.home}/ses" exec python3 "$@"')
        self.script(self.home / "pw-play", f'echo "$1" >>"{self.home}/played"')
        environment = mock.patch.dict(os.environ, {
            "ALMANCA_VERI": str(self.home), "ALMANCA_SES": str(self.home / "ses"),
            "PATH": f"{self.home}:{os.environ['PATH']}"})
        environment.start()
        self.addCleanup(environment.stop)
        self.errors = []
        self.speaker = Speaker(self.errors.append)
        self.addCleanup(self.speaker.close)

    def script(self, path, command):
        path.write_text(f"#!/bin/sh\n{command}\n")
        path.chmod(0o755)

    def played(self):
        log = self.home / "played"
        return log.read_text().split() if log.exists() else []

    def hear(self, text, slow=False):
        before = len(self.played())
        self.speaker.say(text, slow)
        self.assertTrue(until(lambda: len(self.played()) > before), self.errors)
        until(lambda: not self.speaker.playing)
        return Path(self.played()[-1])

    def test_speaks_and_keeps_the_clip(self):
        first = self.hear("das Wasser")
        slow = self.hear("das Wasser", slow=True)
        self.assertGreater(slow.stat().st_size, first.stat().st_size)
        made = first.stat().st_ino
        self.assertEqual(self.hear("das Wasser"), first)
        self.assertEqual(first.stat().st_ino, made)
        self.assertEqual(self.errors, [])

    def test_only_the_last_click_counts(self):
        self.speaker.say("eins")
        self.speaker.say("zwei")
        last = self.hear("drei")
        until(lambda: False, 0.2)
        self.assertEqual(self.played(), [str(last)])

    def test_stop_before_the_clip_is_ready(self):
        self.speaker.say("eins")
        self.speaker.stop()
        until(lambda: self.speaker.clip("eins.", False).exists())
        until(lambda: False, 0.2)
        self.assertEqual(self.played(), [])

    def test_errors_are_told_and_the_next_one_works(self):
        for text in ("kaputt", "Absturz"):
            self.errors.clear()
            self.speaker.say(text)
            self.assertTrue(until(lambda: self.errors))
            self.hear("gut " + text[:3])
            self.assertEqual(len(self.errors), 1)

    def test_broken_player(self):
        self.script(self.home / "pw-play", "exit 1")
        self.speaker.say("eins")
        self.assertTrue(until(lambda: self.errors))

    def test_cache_stays_small(self):
        old, new = self.hear("eins"), self.hear("zwei")
        os.utime(old, (1, 1))
        with mock.patch.object(speaker, "CACHE_LIMIT", new.stat().st_size):
            self.speaker.close()
        self.assertEqual((old.exists(), new.exists()), (False, True))

    def record(self, *texts, slow=True):
        folder = self.home / "sesler"
        (folder / "yavas").mkdir(parents=True)
        for i, text in enumerate(texts):
            (folder / f"{i}.ogg").write_text("")
            if slow:
                (folder / "yavas" / f"{i}.ogg").write_text("")
        (folder / "liste.json").write_text(json.dumps({t: f"{i}.ogg" for i, t in enumerate(texts)}))
        self.speaker = Speaker(self.errors.append)
        self.addCleanup(self.speaker.close)
        return folder

    def test_a_prepared_clip_comes_first(self):
        folder = self.record("das Wasser.")
        self.assertEqual(self.hear("das Wasser"), folder / "0.ogg")
        self.assertEqual(self.hear("das Wasser", slow=True), folder / "yavas/0.ogg")
        self.assertIsNone(self.speaker.worker)  # Piper was not needed
        self.assertEqual(self.hear("das Brot").parent, self.home / "ses-onbellek")

    def test_a_missing_clip_is_read_by_piper(self):
        folder = self.record("eins.", "zwei.", slow=False)
        (folder / "1.ogg").unlink()
        self.assertEqual(self.hear("eins"), folder / "0.ogg")
        for text, slow in (("eins", True), ("zwei", False)):
            self.assertEqual(self.hear(text, slow).parent, self.home / "ses-onbellek")
        self.assertEqual(self.errors, [])

    def test_a_prepared_clip_silences_the_wanted_one(self):
        folder = self.record("zwei.")
        self.speaker.say("eins")
        self.hear("zwei")
        until(lambda: self.speaker.clip("eins.", False).exists())
        until(lambda: False, 0.2)
        self.assertEqual(self.played(), [str(folder / "0.ogg")])

    def test_unusable_clips(self):
        folder = self.record("eins.")
        with mock.patch.object(speaker.shutil, "which",
                               lambda name: f"/usr/bin/{name}" if name == "aplay" else None):
            self.assertEqual(Speaker().recorded, {})
        (folder / "liste.json").write_text("{")
        self.assertEqual(Speaker().recorded, {})

    def test_without_a_voice(self):
        with mock.patch.dict(os.environ, {"ALMANCA_SES": str(self.home / "leer")}):
            silent = Speaker(self.errors.append)
        self.assertFalse(silent.available)
        silent.warm_up()
        silent.say("eins")
        silent.close()
        self.assertEqual((self.errors, self.played()), ([], []))


if __name__ == "__main__":
    unittest.main()
