"""Reads German aloud, offline: a clip prepared in advance if there is one for
the text, else Piper. Piper is optional: without it `available` is False and the
app shows no sound buttons."""

import hashlib
import json
import os
import re
import shutil

from gi.repository import Gio, GLib

from . import paths

PLAYERS = ("pw-play", "paplay", "aplay")
CACHE_LIMIT = 100_000_000  # bytes
CENTURIES = {"18": "achtzehnten", "19": "neunzehnten", "20": "zwanzigsten",
             "21": "einundzwanzigsten"}


def speakable(text: str) -> str:
    """Spells out what the voice would read wrongly."""
    text = re.sub(r"\b(\d{1,2}):(\d\d) Uhr", lambda m: f"{m[1]} Uhr" + (
        f" {int(m[2])}" if int(m[2]) else ""), text)
    # Years: neunzehnhundertneunzig. Amounts stay as they are.
    text = re.sub(r"\b(1[1-9])(\d\d)\b(?! (?:Euro|Meter|Kilometer|Gramm|Kilo|Menschen))",
                  lambda m: f"{m[1]} hundert" + (f" {int(m[2])}" if int(m[2]) else ""), text)
    text = re.sub(r"\b(18|19|20|21)\. (?=Jahrhundert)", lambda m: CENTURIES[m[1]] + " ", text)
    text = text.replace(" = ", " ").strip()
    # Without a full stop a lone short word is swallowed
    return text if text.endswith((".", "!", "?")) else text + "."


def word_text(word) -> str:
    return ", ".join(f"{word.article} {form}".strip() for form in word.forms)


class Speaker:
    def __init__(self, on_error=lambda text: None):
        self.on_error = on_error
        home = paths.voice_dir()
        self.python = home / "venv/bin/python"
        self.model = next(iter(sorted(home.glob("*.onnx"))), None)
        self.player = next(filter(None, map(shutil.which, PLAYERS)), None)
        self.available = bool(self.model and self.python.exists() and self.player)
        self.cache = paths.sound_dir()
        self.recorded = self._recorded_clips()
        self.worker = self.playing = self.wanted = None

    def _recorded_clips(self):
        if self.player is None or self.player.endswith("aplay"):
            return {}  # aplay would play the compressed clips as noise
        try:
            return json.loads((paths.recorded_dir() / "liste.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def recording(self, text, slow):
        """The prepared clip for this text, or None."""
        if text not in self.recorded:
            return None
        path = paths.recorded_dir() / ("yavas" if slow else "") / self.recorded[text]
        return path if path.is_file() else None

    def clip(self, text, slow):
        name = hashlib.sha256(f"{self.model.name}\n{slow}\n{text}".encode()).hexdigest()
        return self.cache / f"{name}.wav"

    def warm_up(self):
        """Loading the voice takes a moment; do it before the first click."""
        if self.available and self.worker is None:
            self._start_worker()

    def say(self, text, slow=False):
        if not self.available:
            return
        self.stop()
        text = speakable(text)
        recording = self.recording(text, slow)
        if recording:
            self._play(recording)
            return
        path = self.clip(text, slow)
        if path.exists():
            os.utime(path)  # recently used clips are kept longest
            self._play(path)
            return
        self.warm_up()
        if self.worker is None:
            return
        self.wanted = path
        request = json.dumps({"text": text, "slow": slow, "path": str(path)}) + "\n"
        try:
            self.worker.get_stdin_pipe().write_all(request.encode(), None)
        except GLib.Error as error:
            self._failed(error.message)

    def stop(self):
        self.wanted = None
        if self.playing:
            self.playing.force_exit()
            self.playing = None

    def close(self):
        self.stop()
        if self.worker:
            worker, self.worker = self.worker, None
            worker.force_exit()
        if self.available:
            self._trim_cache()

    def _start_worker(self):
        try:
            self.cache.mkdir(parents=True, exist_ok=True)
            # -P: this folder's modules must not shadow Piper's
            self.worker = Gio.Subprocess.new(
                [str(self.python), "-P", str(paths.PACKAGE / "piper_worker.py"), str(self.model)],
                Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE)
        except (GLib.Error, OSError) as error:
            self._failed(str(error))
            return
        replies = Gio.DataInputStream.new(self.worker.get_stdout_pipe())
        self._listen(self.worker, replies)

    def _listen(self, worker, replies):
        def received(stream, result):
            try:
                line, _ = stream.read_line_finish_utf8(result)
            except GLib.Error:
                line = None
            if worker is not self.worker:
                return  # closed meanwhile
            if line is None:
                self.worker = None  # the next click starts a new one
                if self.wanted:
                    self._failed("Piper beklenmedik şekilde kapandı.")
                return
            reply = json.loads(line)
            if self.wanted and reply["path"] == str(self.wanted):
                path, self.wanted = self.wanted, None
                if "error" in reply:
                    self._failed(reply["error"])
                else:
                    self._play(path)
            self._listen(worker, replies)
        replies.read_line_async(GLib.PRIORITY_DEFAULT, None, received)

    def _play(self, path):
        try:
            self.playing = Gio.Subprocess.new([self.player, str(path)],
                                              Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error as error:
            self._failed(error.message)
            return

        def ended(player, result):
            player.wait_finish(result)
            if player is not self.playing:
                return  # stopped, or something else plays by now
            self.playing = None
            if not player.get_successful():
                self._failed(f"{os.path.basename(self.player)} sesi çalamadı.")
        self.playing.wait_async(None, ended)

    def _failed(self, text):
        self.wanted = None
        self.on_error(text)

    def _trim_cache(self):
        clips = sorted(((c.stat().st_mtime, c.stat().st_size, c)
                        for c in self.cache.glob("*.wav")), reverse=True)
        total = 0
        for _, size, clip in clips:
            total += size
            if total > CACHE_LIMIT:
                clip.unlink(missing_ok=True)
