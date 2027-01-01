"""Free practice: as many short rounds as you like, next to the daily lesson.

It never touches the streak. A right answer given before a card is due doesn't
lengthen its interval (that would hide the word for too long); a wrong one
brings the card back tomorrow.
"""

import random
from collections import Counter, deque
from dataclasses import dataclass
from datetime import date

from .content import ARTICLES
from .lesson import ASK, BUILD, SHOW, STEP_LIMIT, Step
from .store import SENTENCE, WORD

QUESTION = "question"
PHRASE = "tabir"
GRAMMAR = "dilbilgisi"
DIALOGUE = "diyalog"
ROUND = 10
NEW_WORDS = 5


@dataclass(frozen=True)
class Question:
    """One answer to choose or to type."""
    id: str
    title: str
    prompt: str
    answers: tuple[str, ...]        # accepted when typed, the first one is shown
    options: tuple[str, ...] = ()   # to choose from, the right one first
    hint: str = ""
    note: str = ""
    solution: str = ""              # shown afterwards instead of the bare answer
    turkish: str = ""
    word: object = None             # shows this word's details afterwards
    shuffle: bool = True
    open_answer: bool = False       # "my answer is right too" makes sense
    context: tuple = ()             # the dialogue lines before it


@dataclass(frozen=True)
class Info:
    """Something to read before the questions."""
    title: str
    heading: str
    text: str = ""
    note: str = ""
    context: tuple = ()


class Round:
    """Same face as Lesson, so the lesson screen can show both."""

    def __init__(self, title, steps, store, today, repeat=True):
        self.title, self.store, self.today = title, store, today
        self.repeat = repeat  # ask a missed one again at the end
        self.queue = deque(steps)
        self.current = None
        self.seconds = self.steps_done = self.asked = self.right = 0
        self.missed = []

    @property
    def progress(self):
        total = self.steps_done + len(self.queue) + (self.current is not None)
        return self.steps_done / total if total else 1.0

    def next(self):
        self.current = self.queue.popleft() if self.queue else None
        return self.current

    def complete_step(self, right=True, seconds=0.0):
        step, self.current = self.current, None
        self.steps_done += 1
        self.seconds += min(max(seconds, 0), STEP_LIMIT)
        if step.kind == SHOW or step.again:
            return
        self.asked += 1
        self.right += right
        self._record(step, right)
        if not right:
            self.missed.append(step.item)
        if not right and self.repeat:
            self.queue.append(Step(step.kind, step.item, step.new, again=True,
                                   typed=step.typed, deck=step.deck))

    def _record(self, step, right):
        id = step.item.word.id if getattr(step.item, "word", None) else step.item.id
        card = self.store.cards(step.deck).get(id)
        if card is None:
            self.store.grade(step.deck, id, right, self.today)
            if step.deck == WORD:
                self.store.add_extra_word(self.today)
        elif step.deck != WORD and card.due <= self.today:
            self.store.grade(step.deck, id, right, self.today)
        elif not right:
            self.store.miss(step.deck, id, self.today)


class Studio:
    """Puts rounds together. Remembers what was asked since the app started,
    so the next round brings something else."""

    def __init__(self, store, rng=random):
        self.store, self.rng = store, rng
        self.asked = Counter()
        self.words, self.sentences, self.phrases = [], [], []
        self.other_words = []  # of the other levels: only those already seen matter
        self.dialogues = {}
        self.gaps, self.grammar = [], {}  # questions, and the text of each topic

    def use(self, level, other_words):
        self.words, self.sentences, self.phrases = level.words, level.sentences, level.phrases
        self.gaps, self.grammar = level.gaps, level.grammar
        self.dialogues, self.other_words = level.dialogues, other_words

    def _round(self, title, steps, repeat=True):
        for step in steps:
            if step.kind != SHOW:
                item = getattr(step.item, "word", None) or step.item
                self.asked[step.deck, item.id] += 1
        return Round(title, steps, self.store, date.today(), repeat)

    def _pick(self, deck, items, count, key=lambda item: 0):
        """Least asked first, then by key, otherwise at random."""
        items = list(items)
        self.rng.shuffle(items)
        items.sort(key=lambda i: (self.asked[deck, i.id], key(i)))
        return items[:count]

    def _due_and_new(self, deck, items, due_count, new_count, total):
        """Due cards, then new ones in file order, then others to fill up."""
        cards, today = self.store.cards(deck), date.today()
        due = sorted((i for i in items if i.id in cards and cards[i.id].due <= today),
                     key=lambda i: cards[i.id].due)[:due_count]
        new = [i for i in items if i.id not in cards][:new_count]
        rest = [i for i in items if i.id in cards and i not in due]
        # A mostly new round stays short; old cards only fill an empty one
        missing = total - len(due) - 2 * len(new)
        return due + self._pick(deck, rest, max(0, missing)), new

    def counts(self, deck, items):
        """(seen, due) for the lists."""
        cards, today = self.store.cards(deck), date.today()
        seen = [cards[i.id] for i in items if i.id in cards]
        return len(seen), sum(c.due <= today for c in seen)

    # --- words and sentences ---

    def seen_words(self):
        cards = self.store.cards(WORD)
        return [w for w in [*self.words, *self.other_words] if w.id in cards]

    def hard_words(self):
        cards = self.store.cards(WORD)
        return [w for w in self.seen_words() if cards[w.id].wrong and cards[w.id].box <= 2]

    def word_round(self):
        """Missed words first, then the least settled ones."""
        cards = self.store.cards(WORD)
        hard = {w.id for w in self.hard_words()}
        picked = self._pick(WORD, self.seen_words(), ROUND,
                            lambda w: (w.id not in hard, cards[w.id].box))
        self.rng.shuffle(picked)
        return self._round("Zorlandığın kelimeler", [Step(ASK, w, deck=WORD) for w in picked])

    def seen_nouns(self):
        return [w for w in self.seen_words() if w.is_noun]

    def article_round(self):
        cards = self.store.cards(WORD)
        picked = self._pick(WORD, self.seen_nouns(), 2 * ROUND,
                            lambda w: -cards[w.id].wrong)
        return self._round("der, die, das", [
            Step(QUESTION, Question(
                id=w.id, title="der, die ya da das?", prompt=w.forms[0], hint=w.turkish,
                answers=(w.article,), options=(w.article, *(a for a in ARTICLES if a != w.article)),
                word=w, turkish=w.turkish, shuffle=False), typed=False, deck=WORD)
            for w in picked])

    def sentence_round(self):
        # Words of the other levels count as known, as in the daily lesson
        seen = {key for w in [*self.seen_words(), *self.other_words] for key in w.keys}
        cards = self.store.cards(SENTENCE)
        picked = self._pick(SENTENCE, self.sentences, 8,
                            lambda s: (sum(w not in seen for w in s.words), s.id in cards))
        return self._round("Ek cümleler", [
            Step(BUILD, s, new=s.id not in cards, deck=SENTENCE,
                 typed=s.id in cards and cards[s.id].box > 0) for s in picked])

    def unseen_words(self):
        cards = self.store.cards(WORD)
        return [w for w in self.words if w.id not in cards]

    def new_word_round(self):
        new = self.unseen_words()[:NEW_WORDS]
        asked = new[:]
        self.rng.shuffle(asked)
        return self._round("Yeni kelimeler", [Step(SHOW, w, new=True, deck=WORD) for w in new]
                           + [Step(ASK, w, new=True, deck=WORD) for w in asked])

    # --- phrases ---

    def phrase_topics(self):
        return list(dict.fromkeys(p.topic for p in self.phrases))

    def phrase_round(self, topic=None):
        """New phrases are shown and then recognised; later they are put
        together from tiles and in the end typed."""
        items = [p for p in self.phrases if topic in (None, p.topic)]
        old, new = self._due_and_new(PHRASE, items, 6, 4, ROUND)
        cards = self.store.cards(PHRASE)
        asked = old + new
        self.rng.shuffle(asked)
        steps = [Step(SHOW, Info("Yeni tabir", p.answers[0], p.turkish, p.note), deck=PHRASE)
                 for p in new]
        for phrase in asked:
            box = cards[phrase.id].box if phrase.id in cards else 0
            if box == 0:
                steps.append(Step(QUESTION, self._phrase_question(phrase), typed=False,
                                  new=phrase in new, deck=PHRASE))
            else:
                short = len(phrase.answers[0].split()) <= 2
                steps.append(Step(BUILD, phrase, typed=short or box >= 3, deck=PHRASE))
        return self._round(topic or "Tabirler", steps)

    def _phrase_question(self, phrase):
        others = [p for p in self.phrases if p.turkish != phrase.turkish]
        near = [p for p in others if p.topic == phrase.topic]
        pool = near if len(near) >= 3 else others
        wrong = self.rng.sample(pool, min(3, len(pool)))
        return Question(
            id=phrase.id, title="Almancası hangisi?", prompt=phrase.turkish,
            answers=phrase.answers, options=(phrase.answers[0], *(p.answers[0] for p in wrong)),
            note=phrase.note, turkish=phrase.turkish)

    # --- grammar ---

    def grammar_round(self, topic):
        """The explanation, then gaps: chosen the first time, typed later."""
        items = [g for g in self.gaps if g.topic == topic]
        old, new = self._due_and_new(GRAMMAR, items, ROUND, ROUND, ROUND)
        cards = self.store.cards(GRAMMAR)
        asked = (old + new)[:ROUND]
        self.rng.shuffle(asked)
        steps = [Step(SHOW, Info("Konu", topic, note=self.grammar[topic]), deck=GRAMMAR)] \
            if self.grammar.get(topic) else []
        for gap in asked:
            typed = gap.id in cards and cards[gap.id].box > 0
            steps.append(Step(QUESTION, Question(
                id=gap.id, title="Boşluğa ne gelir? Yaz" if typed else "Boşluğa ne gelir?",
                prompt=gap.question, hint=gap.turkish, answers=gap.answers,
                options=(gap.answers[0], *gap.wrong), note=gap.note,
                solution=gap.solution, turkish=gap.turkish),
                typed=typed, new=gap in new, deck=GRAMMAR))
        return self._round(topic, steps)

    # --- dialogues ---

    def dialogue_round(self, title):
        """Your lines in order: chosen the first time, typed later. Ends with
        the whole conversation."""
        lines = self.dialogues[title]
        cards = self.store.cards(DIALOGUE)
        steps = []
        for number, line in enumerate(lines):
            if not line.mine:
                continue
            typed = line.id in cards and cards[line.id].box > 0
            steps.append(Step(QUESTION, Question(
                id=line.id, title="Almancasını yaz" if typed else "Ne dersin?",
                prompt=line.turkish if typed else "", answers=line.answers,
                options=(line.answers[0], *line.wrong), note=line.note, turkish=line.turkish,
                open_answer=True, context=tuple(lines[max(0, number - 3):number])),
                typed=typed, new=line.id not in cards, deck=DIALOGUE))
        steps.append(Step(SHOW, Info("Konuşmanın tamamı", title, context=tuple(lines)),
                          deck=DIALOGUE))
        return self._round(title, steps, repeat=False)
