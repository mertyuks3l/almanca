"""Reads the word and sentence CSV files the user edits by hand.

A bad row never stops the app: it is skipped and reported with its line number.
"""

import csv
import re
from dataclasses import dataclass

ARTICLES = ("der", "die", "das")


@dataclass(frozen=True)
class Word:
    id: str
    kind: str
    article: str
    forms: tuple[str, ...]  # accepted spellings, the first one is shown
    plural: str
    turkish: str
    english: str
    cognate: str
    warning: str  # misleading lookalike

    @property
    def is_noun(self) -> bool:
        return bool(self.article)

    @property
    def german(self) -> str:
        return f"{self.article} {self.forms[0]}".strip()

    @property
    def meanings(self) -> set[str]:
        """Turkish meanings without the notes in parentheses."""
        plain = re.sub(r"\([^)]*\)", "", self.turkish)
        return {m.strip().casefold() for m in plain.split("/") if m.strip()}


@dataclass(frozen=True)
class Sentence:
    id: str
    turkish: str
    answers: tuple[str, ...]
    words: tuple[str, ...]
    note: str


@dataclass(frozen=True)
class Phrase:
    id: str
    topic: str
    answers: tuple[str, ...]
    literal: str
    turkish: str
    cognate: str
    extra: str

    keep_case = True  # see check.tiles

    @property
    def note(self) -> str:
        return "\n".join(line for line in (
            self.literal and f"Kelimesi kelimesine: {self.literal}",
            self.cognate and f"İngilizce benzeri: {self.cognate}",
            self.extra) if line)


def _rows(path, required, problems):
    try:
        # utf-8-sig: LibreOffice and Excel may add a BOM
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        problems.append(f"{path.name} okunamadı: {error}")
        return
    header = text.split("\n", 1)[0]
    # A Turkish locale makes LibreOffice save with semicolons
    delimiter = max(",;\t", key=header.count)
    reader = csv.DictReader(text.splitlines(keepends=True), delimiter=delimiter)
    missing = [c for c in required if c not in (reader.fieldnames or [])]
    if missing:
        problems.append(f"{path.name}: şu sütun eksik: {', '.join(missing)}")
        return
    try:
        for row in reader:
            clean = {k: (v or "").strip() for k, v in row.items() if isinstance(k, str)}
            if not any(clean.values()):
                continue
            if None in row:
                problems.append(
                    f"{path.name}, satır {reader.line_num}: fazla sütun var "
                    "(virgül içeren metni tırnak içine al)")
                continue
            empty = [c for c in required if not clean[c]]
            if empty:
                problems.append(f"{path.name}, satır {reader.line_num}: {empty[0]} boş")
                continue
            yield reader.line_num, clean
    except csv.Error as error:
        problems.append(f"{path.name}, satır {reader.line_num}: {error}")


def _split(text, separator=None):
    return tuple(p.strip() for p in text.split(separator) if p.strip())


def _numbered(path, required, answer, problems):
    """Rows with a key and accepted answers; repeats and empty ones reported."""
    used = set()
    for line, row in _rows(path, required, problems):
        answers = _split(row[answer], "|")
        key = row.get("numara") or row[answer]
        where = f"{path.name}, satır {line}"
        if key in used:
            problems.append(f"{where}: {key} numarası ikinci kez kullanılmış")
        elif not answers:
            problems.append(f"{where}: {answer} boş")
        else:
            used.add(key)
            yield line, key, answers, row


def load_phrases(path):
    problems = []
    phrases = [Phrase(key, row["konu"], answers, row.get("kelimesi", ""), row["turkce"],
                      row.get("benzer", ""), row.get("aciklama", ""))
               for _, key, answers, row in
               _numbered(path, ("konu", "almanca", "turkce"), "almanca", problems)]
    return phrases, problems


def load_words(path):
    words, problems, used = [], [], set()
    for line, row in _rows(path, ("almanca", "turkce"), problems):
        article = row.get("artikel", "").lower()
        kind = row.get("tur", "")
        where = f"{path.name}, satır {line}"
        if article and article not in ARTICLES:
            problems.append(f"{where}: artikel der, die ya da das olmalı")
            continue
        if kind == "isim" and not article:
            problems.append(f"{where}: {row['almanca']} için artikel eksik")
            continue
        # Without a number the word itself is the key
        key = row.get("numara") or row["almanca"]
        if key in used:
            problems.append(f"{where}: {key} numarası ikinci kez kullanılmış")
            continue
        forms = _split(row["almanca"], "|")
        if not forms:
            problems.append(f"{where}: almanca boş")
            continue
        used.add(key)
        words.append(Word(key, kind, article, forms, row.get("cogul", ""),
                          row["turkce"], row.get("ingilizce", ""),
                          row.get("benzer", ""), row.get("yaniltici", "")))
    return words, problems


def load_sentences(path):
    sentences, problems, used = [], [], set()
    for line, row in _rows(path, ("turkce", "almanca"), problems):
        key = row.get("numara") or row["turkce"]
        answers = _split(row["almanca"], "|")
        where = f"{path.name}, satır {line}"
        if key in used:
            problems.append(f"{where}: {key} numarası ikinci kez kullanılmış")
            continue
        if not answers:
            problems.append(f"{where}: almanca boş")
            continue
        used.add(key)
        sentences.append(Sentence(key, row["turkce"], answers,
                                  _split(row.get("kelimeler", "")),
                                  row.get("aciklama", "")))
    return sentences, problems
