"""Progress in a local SQLite file."""

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

# Days until the next review after 1, 2, 3... right answers in a row
# (the long ones keep room for new words under the daily review limit)
INTERVALS = (1, 3, 7, 14, 30, 60, 120, 240)

WORD, SENTENCE = "kelime", "cumle"

SCHEMA = """
CREATE TABLE IF NOT EXISTS kartlar (
    tur     TEXT NOT NULL,            -- kelime / cumle
    numara  TEXT NOT NULL,            -- the number in the CSV file
    kutu    INTEGER NOT NULL,         -- 0..8, see INTERVALS
    sonraki TEXT NOT NULL,            -- next review, YYYY-MM-DD
    ilk     TEXT NOT NULL,
    son     TEXT NOT NULL,
    dogru   INTEGER NOT NULL DEFAULT 0,
    yanlis  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (tur, numara)
);
CREATE TABLE IF NOT EXISTS dersler (
    gun   TEXT PRIMARY KEY,           -- YYYY-MM-DD
    sure  REAL NOT NULL DEFAULT 0,    -- seconds
    cumle INTEGER NOT NULL DEFAULT 0, -- sentences done
    tamam INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS ayarlar (ad TEXT PRIMARY KEY, deger TEXT NOT NULL);
"""


@dataclass(frozen=True)
class Card:
    id: str
    box: int
    due: date
    first: date
    last: date
    wrong: int = 0


@dataclass(frozen=True)
class Day:
    seconds: float = 0
    sentences: int = 0
    done: bool = False


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def cards(self, kind) -> dict[str, Card]:
        rows = self.db.execute(
            "SELECT numara, kutu, sonraki, ilk, son, yanlis FROM kartlar WHERE tur = ?", (kind,))
        return {r[0]: Card(r[0], r[1], *map(date.fromisoformat, r[2:5]), r[5]) for r in rows}

    def grade(self, kind, id, right: bool, today: date):
        row = self.db.execute("SELECT kutu FROM kartlar WHERE tur = ? AND numara = ?",
                              (kind, id)).fetchone()
        box = min((row[0] if row else 0) + 1, len(INTERVALS)) if right else 0
        due = today + timedelta(days=INTERVALS[box - 1] if box else 1)
        with self.db:
            self.db.execute(
                """INSERT INTO kartlar VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (tur, numara) DO UPDATE SET
                       kutu = excluded.kutu, sonraki = excluded.sonraki, son = excluded.son,
                       dogru = dogru + excluded.dogru, yanlis = yanlis + excluded.yanlis""",
                (kind, id, box, due.isoformat(), today.isoformat(), today.isoformat(),
                 int(right), int(not right)))

    def miss(self, kind, id, today: date):
        """A mistake in free practice: back to the start, due tomorrow at the latest."""
        tomorrow = (today + timedelta(days=1)).isoformat()
        with self.db:
            self.db.execute(
                """UPDATE kartlar SET kutu = 0, yanlis = yanlis + 1,
                       sonraki = min(sonraki, ?) WHERE tur = ? AND numara = ?""",
                (tomorrow, kind, id))

    def extra_words(self, today: date) -> int:
        """New words learned today in free practice."""
        day, _, count = self.setting("ek_kelime").partition(" ")
        return int(count) if day == today.isoformat() else 0

    def add_extra_word(self, today: date):
        self.set_setting("ek_kelime", f"{today.isoformat()} {self.extra_words(today) + 1}")

    def day(self, day: date) -> Day:
        row = self.db.execute("SELECT sure, cumle, tamam FROM dersler WHERE gun = ?",
                              (day.isoformat(),)).fetchone()
        return Day(row[0], row[1], bool(row[2])) if row else Day()

    def setting(self, name, default=""):
        row = self.db.execute("SELECT deger FROM ayarlar WHERE ad = ?", (name,)).fetchone()
        return row[0] if row else default

    def set_setting(self, name, value):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO ayarlar VALUES (?, ?)", (name, value))

    def finished_days(self) -> set[date]:
        rows = self.db.execute("SELECT gun FROM dersler WHERE tamam = 1")
        return {date.fromisoformat(r[0]) for r in rows}

    def save_day(self, day: date, seconds, sentences, done):
        with self.db:
            # A finished day stays finished
            self.db.execute(
                """INSERT INTO dersler VALUES (?, ?, ?, ?)
                   ON CONFLICT (gun) DO UPDATE SET sure = excluded.sure,
                       cumle = excluded.cumle, tamam = max(tamam, excluded.tamam)""",
                (day.isoformat(), seconds, sentences, int(done)))
