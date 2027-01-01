"""Decides whether a typed answer is right."""

import re
import unicodedata
from dataclasses import dataclass

from .content import ARTICLES

RIGHT, WRONG, RETRY = "right", "wrong", "retry"

# Turkish keyboards: I/ı and İ/i are separate keys
_TURKISH_I = str.maketrans({"İ": "I", "ı": "i"})
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


@dataclass(frozen=True)
class Result:
    status: str
    message: str = ""


def fold(text: str) -> str:
    """Makes ä/ae, ö/oe, ü/ue and ß/ss equal; ignores case and punctuation."""
    text = unicodedata.normalize("NFC", text).translate(_TURKISH_I)
    text = text.lower().translate(_UMLAUTS)
    text = re.sub(r"[^\w\s]", "", text)
    return " ".join(text.split())


def one_typo_apart(a: str, b: str) -> bool:
    """One letter added, missing or changed, or two neighbours swapped."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    if len(a) < len(b):
        return a[i:] == b[i + 1:]
    if a[i + 1:] == b[i + 1:]:
        return True
    return a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:]


def _umlaut_missing(given: str, target: str) -> bool:
    """schon for schön: the dots were left out."""
    bare = target.lower().translate(str.maketrans("äöü", "aou"))
    return fold(bare) == given != fold(target)


def check_word(word, answer: str, all_words=()) -> Result:
    parts = answer.split()
    article = ""
    if word.is_noun and parts and fold(parts[0]) in ARTICLES:
        article, parts = fold(parts[0]), parts[1:]
    given = fold(" ".join(parts))
    targets = [fold(f) for f in word.forms]

    if given in targets:
        if not word.is_noun:
            return Result(RIGHT)
        if not article:
            return Result(RETRY, "Kelime doğru. Artikeliyle birlikte yaz: der, die ya da das?")
        if article != word.article:
            return Result(WRONG, f"Kelime doğru, artikel yanlış: {article} değil, {word.article}.")
        if parts[0][0].islower():
            return Result(RIGHT, "Küçük not: isimler büyük harfle başlar.")
        return Result(RIGHT)

    if not given:
        return Result(RETRY, "Artikelden sonra kelimeyi de yaz." if article else "")

    others = [w for w in all_words if w.id != word.id
              and given in [fold(f) for f in w.forms]]
    if any(w.meanings & word.meanings for w in others):
        return Result(RETRY, "Bu da benzer anlama geliyor ama başka bir kelime arıyoruz.")
    if any(_umlaut_missing(given, f) for f in word.forms):
        return Result(RETRY, "Çok yakın: bir harfin üstünde noktalar olmalı (ä ö ü).")
    if not others and any(len(t) >= 5 and one_typo_apart(given, t) for t in targets):
        return Result(RETRY, "Çok yakın: bir harf hatası var, bir daha bak.")
    return Result(WRONG)


def check_sentence(sentence, answer: str, typed=True) -> Result:
    given = fold(answer)
    if not given:
        return Result(RETRY)
    targets = [fold(a) for a in sentence.answers]
    if given in targets:
        return Result(RIGHT)
    if typed and any(_umlaut_missing(given, a) for a in sentence.answers):
        return Result(RETRY, "Çok yakın: bir harfin üstünde noktalar olmalı (ä ö ü).")
    if typed and any(len(t) >= 8 and one_typo_apart(given, t) for t in targets):
        return Result(RETRY, "Çok yakın: bir harf hatası var, bir daha bak.")
    return Result(WRONG)


def tiles(sentence, nouns) -> list[str]:
    """Words of the first answer. The first one loses its capital letter
    unless it is a noun, so that it doesn't give its place away."""
    words = [w for w in (re.sub(r"[.,!?;:]", "", p)
                         for p in sentence.answers[0].split()) if w]
    if words and words[0] not in nouns and not getattr(sentence, "keep_case", False):
        words[0] = words[0][0].lower() + words[0][1:]
    return words
