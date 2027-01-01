"""Reads the word and sentence CSV files the user edits by hand.

A bad row never stops the app: it is skipped and reported with its line number.
"""

import csv
import re
from dataclasses import dataclass, replace

ARTICLES = ("der", "die", "das")
LEVELS = ("A1", "A2", "B1", "B2")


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
    def keys(self) -> set[str]:
        """How sentences name this word: a reflexive verb without "sich"."""
        return {form.removeprefix("sich ") for form in self.forms}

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


GAP = "___"


@dataclass(frozen=True)
class Gap:
    """A sentence with a gap; belongs to a grammar topic."""
    id: str
    topic: str
    question: str
    answers: tuple[str, ...]
    wrong: tuple[str, ...]
    turkish: str
    note: str

    @property
    def solution(self) -> str:
        """The full sentence, without the hint in parentheses at the end."""
        return re.sub(r"\s*\([^)]*\)$", "", self.question).replace(GAP, self.answers[0])


@dataclass(frozen=True)
class Line:
    """One line of a dialogue. The learner speaks the lines of "ben"."""
    id: str
    dialogue: str
    speaker: str
    answers: tuple[str, ...]
    turkish: str
    wrong: tuple[str, ...]
    note: str

    @property
    def mine(self) -> bool:
        return self.speaker.casefold() == "ben"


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


def load_grammar(path):
    """Gaps, and the explanation of each topic: rows without a question."""
    gaps, topics, problems, used = [], {}, [], set()
    for line, row in _rows(path, ("konu",), problems):
        where = f"{path.name}, satır {line}"
        explanation = topics.setdefault(row["konu"], [])
        question = row.get("soru", "")
        if not question:
            explanation.append(row.get("aciklama", ""))
            continue
        answers, wrong = _split(row.get("cevap", ""), "|"), _split(row.get("yanlis", ""), "|")
        key = row.get("numara") or question
        if question.count(GAP) != 1:
            problems.append(f"{where}: soruda bir tane {GAP} olmalı")
        elif not answers or not wrong:
            problems.append(f"{where}: {'yanlis' if answers else 'cevap'} boş")
        elif key in used:
            problems.append(f"{where}: {key} numarası ikinci kez kullanılmış")
        else:
            used.add(key)
            gaps.append(Gap(key, row["konu"], question, answers, wrong,
                            row.get("turkce", ""), row.get("aciklama", "")))
    return gaps, {t: "\n\n".join(lines) for t, lines in topics.items()}, problems


def load_dialogues(path):
    """{title: lines}, in file order."""
    dialogues, problems = {}, []
    for number, key, answers, row in _numbered(
            path, ("diyalog", "kisi", "almanca", "turkce"), "almanca", problems):
        line = Line(key, row["diyalog"], row["kisi"], answers, row["turkce"],
                    _split(row.get("yanlis", ""), "|"), row.get("aciklama", ""))
        if line.mine and not line.wrong:
            problems.append(f"{path.name}, satır {number}: yanlis boş")
            continue
        dialogues.setdefault(line.dialogue, []).append(line)
    return dialogues, problems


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


@dataclass
class Level:
    """Everything from one level's five files."""
    name: str
    words: list
    sentences: list
    phrases: list
    gaps: list
    grammar: dict
    dialogues: dict
    problems: list


def load_level(name, file) -> Level:
    """file: list name -> path. Every level numbers its rows from 1, so the
    cards of A2 and up carry the level: a2-17. A1 keeps the bare number."""
    def own(items):
        if name == "A1":
            return items
        return [replace(item, id=f"{name.lower()}-{item.id}") for item in items]

    words, p1 = load_words(file("kelimeler"))
    sentences, p2 = load_sentences(file("cumleler"))
    phrases, p3 = load_phrases(file("tabirler"))
    gaps, grammar, p4 = load_grammar(file("dilbilgisi"))
    dialogues, p5 = load_dialogues(file("diyaloglar"))
    return Level(name, own(words), own(sentences), own(phrases), own(gaps), grammar,
                 {title: own(lines) for title, lines in dialogues.items()},
                 p1 + p2 + p3 + p4 + p5)
