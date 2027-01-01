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
    typo: bool = False  # right, but with a slip of the finger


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


# Endings that carry grammar: trinke/trinkst, ein/eine, den/dem
_ENDINGS = {"", "e", "n", "m", "r", "s", "t", "en", "em", "er", "es", "et", "st", "est"}
_OWNERS = {owner + ending for owner in ("mein", "dein", "sein", "kein", "ihr", "unser")
           for ending in ("", "e", "en", "em", "er", "es")}


def _other_form(a: str, b: str) -> bool:
    """Same stem, different ending: a grammar mistake, not a typo."""
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return i >= 2 and a[i:] in _ENDINGS and b[i:] in _ENDINGS


def _other_vowel(a: str, b: str) -> bool:
    """sprecht/spricht, lest/liest: a wrong verb form more often than a typo."""
    return re.sub("[aeiou]+", "-", a) == re.sub("[aeiou]+", "-", b)


def is_typo(given: str, target: str) -> bool:
    """A slip of the finger. Both are folded. In short words only swapped
    letters count (ihc): one other letter soon makes another word."""
    if not one_typo_apart(given, target):
        return False
    swapped = len(given) == len(target) and sorted(given) == sorted(target)
    return len(target) >= 5 or (swapped and len(target) >= 3)


def known_words(words, *texts) -> frozenset[str]:
    """Real German words, so that one of them is never taken for a typo."""
    found = set(_OWNERS)
    for word in words:
        for text in (*word.forms, word.plural):
            found.update(fold(text).split())
    for items in texts:
        for item in items:
            for answer in item.answers:
                found.update(fold(answer).split())
    return frozenset(found)


def _typo_note(pairs) -> str:
    return "Ufak bir yazım hatası: " + ", ".join(f"{a} değil, {b}" for a, b in pairs) + "."


def _tokens(text):
    return re.sub(r"[^\w\s]", "", unicodedata.normalize("NFC", text)).split()


def _sentence_typos(answer: str, target: str, known):
    """[(typed, right)] if only typos separate the two, otherwise None."""
    given, wanted = _tokens(answer), _tokens(target)
    if len(given) != len(wanted):
        return None
    pairs = []
    for a, b in zip(given, wanted):
        x, y = fold(a), fold(b)
        if x == y:
            continue
        if (x in known or _other_form(x, y) or _other_vowel(x, y)
                or _umlaut_missing(x, b) or not is_typo(x, y)):
            return None
        pairs.append((a, b))
    return pairs if len(pairs) <= max(1, len(wanted) // 4) else None


def _umlaut_missing(given: str, target: str) -> bool:
    """schon for schön: the dots were left out."""
    bare = target.lower().translate(str.maketrans("äöü", "aou"))
    return fold(bare) == given != fold(target)


def _read_article(text: str) -> str:
    """der, die, das; also with two letters swapped (dei)."""
    given = fold(text)
    return next((a for a in ARTICLES if given == a or is_typo(given, a)), "")


def check_word(word, answer: str, all_words=()) -> Result:
    parts = answer.split()
    article = typed_article = ""
    if word.is_noun and parts and (article := _read_article(parts[0])):
        typed_article, parts = parts[0], parts[1:]
    typed = " ".join(parts)
    given = fold(typed)
    targets = [fold(f) for f in word.forms]
    if not given:
        return Result(RETRY, "Artikelden sonra kelimeyi de yaz." if article else "")

    slips = []
    if article and fold(typed_article) != article:
        slips.append((typed_article, article))
    if given not in targets:
        others = [w for w in all_words if w.id != word.id
                  and given in [fold(f) for f in w.forms]]
        if any(w.meanings & word.meanings for w in others):
            return Result(RETRY, "Bu da benzer anlama geliyor ama başka bir kelime arıyoruz.")
        # Before the next rule: schon for schön is a word of its own
        if any(_umlaut_missing(given, f) for f in word.forms):
            return Result(RETRY, "Çok yakın: bir harfin üstünde noktalar olmalı (ä ö ü).")
        if others:
            return Result(WRONG)
        if word.plural and given == fold(word.plural):
            return Result(RETRY, "Bu çoğul hali. Tekilini yaz.")
        if word.kind == "fiil" and any(_other_form(given, t) for t in targets):
            return Result(RETRY, "Çok yakın: fiilin mastar halini yaz (-en).")
        if f"sich {given}" in targets:
            return Result(RETRY, "Fiil doğru. Bu fiil dönüşlü, başına sich ekle.")
        form = next((f for f in word.forms if is_typo(given, fold(f))), None)
        if form is None:
            if any(len(t) == 4 and one_typo_apart(given, t) for t in targets):
                return Result(RETRY, "Çok yakın: bir harf farklı, bir daha bak.")
            return Result(WRONG)
        slips.append((typed, form))

    if word.is_noun and not article:
        return Result(RETRY, "Kelime doğru. Artikeliyle birlikte yaz: der, die ya da das?")
    if word.is_noun and article != word.article:
        return Result(WRONG, f"Kelime doğru, artikel yanlış: {article} değil, {word.article}.")
    if slips:
        return Result(RIGHT, _typo_note(slips), typo=True)
    if word.is_noun and parts[0][0].islower():
        return Result(RIGHT, "Küçük not: isimler büyük harfle başlar.")
    return Result(RIGHT)


def check_sentence(sentence, answer: str, typed=True, known=frozenset(), strict=False) -> Result:
    """strict: the form itself is asked (grammar gaps), so typos don't pass."""
    given = fold(answer)
    if not given:
        return Result(RETRY)
    targets = [fold(a) for a in sentence.answers]
    if given in targets:
        return Result(RIGHT)
    if not typed:
        return Result(WRONG)
    if not strict:
        for target in sentence.answers:
            if pairs := _sentence_typos(answer, target, known):
                return Result(RIGHT, _typo_note(pairs), typo=True)
    if any(_umlaut_missing(given, a) for a in sentence.answers):
        return Result(RETRY, "Çok yakın: bir harfin üstünde noktalar olmalı (ä ö ü).")
    if any(len(t) >= 8 and one_typo_apart(given, t) for t in targets):
        return Result(RETRY, "Çok yakın: bir harf farklı. Eklere ve kelimelere bir daha bak.")
    return Result(WRONG)


def tiles(sentence, nouns) -> list[str]:
    """Words of the first answer. The first one loses its capital letter
    unless it is a noun, so that it doesn't give its place away."""
    words = [w for w in (re.sub(r"[.,!?;:]", "", p)
                         for p in sentence.answers[0].split()) if w]
    if words and words[0] not in nouns and not getattr(sentence, "keep_case", False):
        words[0] = words[0][0].lower() + words[0][1:]
    return words
