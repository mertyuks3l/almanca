"""One day's lesson: what to ask, in which order, and when to stop.

Order: new words are shown, then asked; then reviews; then sentences.
Every answer is saved at once, so a lesson closed halfway goes on from there.
"""

import random
from collections import deque
from dataclasses import dataclass

from .store import SENTENCE, WORD

NEW_WORDS = 5
REVIEWS = 20
SENTENCES = 4
WORDS_UNTIL = 8 * 60   # seconds; then straight to the sentences
LESSON_UNTIL = 10 * 60  # seconds; the lesson is complete
STEP_LIMIT = 60        # one step counts at most this long (you left the desk)

SHOW, ASK, BUILD = "show", "ask", "build"


@dataclass(frozen=True)
class Step:
    kind: str
    item: object
    new: bool = False
    again: bool = False  # second try of a word missed in this lesson
    typed: bool = True   # typed, or built from tiles / chosen from options
    deck: str = ""       # free practice: which cards the answer belongs to


def new_word_count(due: int) -> int:
    """Fewer new words while reviews pile up, so the pile can shrink."""
    return NEW_WORDS if due <= REVIEWS else 2 if due <= 2 * REVIEWS else 0


class Lesson:
    def __init__(self, store, words, sentences, today, rng=random,
                 other_words=(), other_sentences=()):
        """New words and sentences come from the chosen level. The other
        levels only bring back what was learned there before."""
        self.store, self.sentences, self.today, self.rng = store, sentences, today, rng
        self.other_sentences = other_sentences
        day = store.day(today)
        self.seconds, self.sentences_done = day.seconds, day.sentences
        self.finished = day.done
        self.steps_done = 0
        self.missed = []
        self.right = self.asked = 0

        cards = store.cards(WORD)
        every_word = [*words, *other_words]
        self.words = {w.id: w for w in every_word}
        # Words a sentence borrows from another level don't hold it back
        self.borrowed = {key for w in other_words for key in w.keys}
        due = [w for w in every_word if w.id in cards and cards[w.id].due <= today]
        reviewed = sum(c.last == today != c.first for c in cards.values())
        # Extra words from free practice don't use up the daily ones
        introduced = sum(c.first == today for c in cards.values()) - store.extra_words(today)
        room = max(0, REVIEWS - reviewed)
        # Longest overdue first; among equals the weakest
        due.sort(key=lambda w: (cards[w.id].due, cards[w.id].box))
        self.reviews = due[:room]
        rng.shuffle(self.reviews)
        count = max(0, new_word_count(len(due) + reviewed) - introduced)
        self.new = [w for w in words if w.id not in cards][:count]

        asked_new = self.new[:]
        rng.shuffle(asked_new)
        self.queue = deque(
            [Step(SHOW, w, new=True) for w in self.new]
            + [Step(ASK, w, new=True) for w in asked_new]
            + [Step(ASK, w) for w in self.reviews])
        self.sentence_count = min(len(sentences), max(0, SENTENCES - self.sentences_done))
        self.sentence_queue = None
        self.current = None

    @property
    def is_empty(self):
        return not self.queue and not self.sentence_count

    @property
    def steps_left(self):
        left = self.sentence_count if self.sentence_queue is None else len(self.sentence_queue)
        return len(self.queue) + left

    @property
    def progress(self):
        total = self.steps_done + self.steps_left + (self.current is not None)
        return self.steps_done / total if total else 1.0

    def next(self):
        """The next step, or None when the lesson is complete."""
        if self.finished:
            return None
        if self.seconds >= WORDS_UNTIL:
            self.queue.clear()
        if self.seconds < LESSON_UNTIL:
            if self.queue:
                self.current = self.queue.popleft()
                return self.current
            if self.sentence_queue is None:
                self.sentence_queue = deque(self._pick_sentences())
            if self.sentence_queue:
                self.current = self.sentence_queue.popleft()
                return self.current
        self.current = None
        self.finished = True
        self._save()
        return None

    def complete_step(self, right=True, seconds=0.0):
        """Saves the answer to the current step."""
        step, self.current = self.current, None
        self.steps_done += 1
        self.seconds += min(max(seconds, 0), STEP_LIMIT)
        if step.kind == ASK and not step.again:
            self.store.grade(WORD, step.item.id, right, self.today)
            if not right:
                self.queue.append(Step(ASK, step.item, step.new, again=True))
        elif step.kind == BUILD:
            self.store.grade(SENTENCE, step.item.id, right, self.today)
            self.sentences_done += 1
        if step.kind != SHOW and not step.again:
            self.asked += 1
            self.right += right
            if not right:
                self.missed.append(step.item)
        self._save()

    def _save(self):
        self.store.save_day(self.today, self.seconds, self.sentences_done, self.finished)

    def _pick_sentences(self):
        """Sentences made of words already seen: half reviews, half new ones.
        If there aren't enough, those with the fewest unknown words fill in."""
        cards = self.store.cards(SENTENCE)
        seen = set(self.borrowed)
        for id in self.store.cards(WORD):
            if id in self.words:
                seen.update(self.words[id].keys)

        def unknown(s):
            return sum(w not in seen for w in s.words)

        rest = [s for s in self.sentences
                if s.id not in cards or cards[s.id].last != self.today]
        known = [s for s in rest if not unknown(s)]
        due = sorted((s for s in [*known, *self.other_sentences]
                      if s.id in cards and cards[s.id].due <= self.today),
                     key=lambda s: cards[s.id].due)
        fresh = [s for s in known if s.id not in cards]
        half = self.sentence_count // 2
        picked = due[:half] + fresh[:self.sentence_count - min(half, len(due))]
        for s in due + sorted(rest, key=lambda s: (unknown(s), s.id in cards)):
            if len(picked) >= self.sentence_count:
                break
            if s not in picked:
                picked.append(s)
        return [Step(BUILD, s, new=s.id not in cards,
                     typed=s.id in cards and cards[s.id].box > 0) for s in picked]
