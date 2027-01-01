"""The lists that come with the app, level by level, and how levels mix."""

import random
import unittest
from collections import Counter
from datetime import date, timedelta

from almanca import check, paths
from almanca.content import LEVELS, load_level
from almanca.lesson import BUILD, Lesson
from almanca.practice import Studio
from almanca.store import SENTENCE, WORD, Store

ALL = {name: load_level(name, lambda file, name=name:
                        paths.SEED / paths.list_file(file, name).name) for name in LEVELS}
EVERY_WORD = [w for level in ALL.values() for w in level.words]
KNOWN = check.known_words(EVERY_WORD, *(
    items for level in ALL.values()
    for items in (level.sentences, level.phrases, *level.dialogues.values())))
DAY = date(2027, 1, 1)


def sentence(item, answer, **options):
    return check.check_sentence(item, answer, known=KNOWN, **options).status


class Lists(unittest.TestCase):
    def each(self):
        for name, level in ALL.items():
            with self.subTest(level=name):
                yield level

    def test_no_bad_rows_and_enough_of_everything(self):
        for level in self.each():
            self.assertEqual(level.problems, [])
            self.assertGreaterEqual(len(level.words), 250)
            self.assertGreaterEqual(len(level.sentences), 79)
            self.assertGreaterEqual(len(level.phrases), 50)
            self.assertEqual(len(level.grammar), 10)
            self.assertGreaterEqual(len(level.dialogues), 10)

    def test_nothing_comes_twice(self):
        forms = Counter(key for w in EVERY_WORD for key in w.keys)
        self.assertEqual([f for f, n in forms.items() if n > 1], [])
        phrases = Counter(a for level in ALL.values() for p in level.phrases
                          for a in {check.fold(a) for a in p.answers})
        self.assertEqual([p for p, n in phrases.items() if n > 1], [])
        ids = [w.id for w in EVERY_WORD]
        self.assertEqual(len(ids), len(set(ids)))

    def test_words(self):
        for level in self.each():
            for w in level.words:
                self.assertTrue(w.kind and w.english, w)
                self.assertEqual(w.is_noun, w.kind == "isim", w)
                self.assertEqual(check.check_word(w, w.german, EVERY_WORD).status, "right", w)
                if w.is_noun:
                    self.assertTrue(w.forms[0][0].isupper(), w)

    def test_sentences(self):
        nouns = {f for w in EVERY_WORD if w.is_noun for f in (*w.forms, w.plural)}
        keys = set()
        for level in self.each():  # may use words of its own level and the ones below
            keys |= {key for w in level.words for key in w.keys}
            self.assertEqual(len({s.turkish for s in level.sentences}), len(level.sentences))
            for s in level.sentences:
                self.assertTrue(s.words, s)
                self.assertLessEqual(set(s.words), keys, s)
                for a in s.answers:
                    self.assertEqual(sentence(s, a), "right", s)
                built = " ".join(check.tiles(s, nouns))
                self.assertEqual(sentence(s, built, typed=False), "right", s)

    def test_phrases(self):
        for level in self.each():
            self.assertEqual(len({p.turkish for p in level.phrases}), len(level.phrases))
            for p in level.phrases:
                for a in p.answers:
                    self.assertEqual(sentence(p, a), "right")
                built = " ".join(check.tiles(p, set()))
                self.assertEqual(sentence(p, built, typed=False), "right", p)

    def test_grammar(self):
        for level in self.each():
            for topic, text in level.grammar.items():
                self.assertTrue(text, topic)
                self.assertEqual(sum(g.topic == topic for g in level.gaps), 8, topic)
            for g in level.gaps:
                self.assertNotIn("___", g.solution)
                self.assertNotIn("(", g.solution)
                self.assertTrue(g.turkish and g.note, g)
                # Typed, every wrong option must really count as wrong
                for w in g.wrong:
                    self.assertNotEqual(sentence(g, w, strict=True), "right", g)
                self.assertEqual(len({g.answers[0], *g.wrong}), 1 + len(g.wrong), g)

    def test_dialogues(self):
        for level in self.each():
            for title, lines in level.dialogues.items():
                self.assertTrue(3 <= sum(l.mine for l in lines) <= 4, title)
                for before, line in zip(lines, lines[1:]):
                    self.assertNotEqual(before.mine, line.mine, line)
                for line in lines:
                    for a in line.answers:
                        self.assertEqual(sentence(line, a), "right")
                    for w in line.wrong:
                        self.assertNotEqual(sentence(line, w), "right", line)


class Mixing(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)
        self.a1, self.a2 = ALL["A1"], ALL["A2"]

    def lesson(self, level, other, day=DAY):
        return Lesson(self.store, level.words, level.sentences, day, random.Random(1),
                      other_words=other.words, other_sentences=other.sentences)

    def test_new_from_the_level_reviews_from_all(self):
        for w in self.a1.words[:8]:
            self.store.grade(WORD, w.id, True, DAY - timedelta(1))
        for s in self.a1.sentences[:3]:
            self.store.grade(SENTENCE, s.id, True, DAY - timedelta(1))
        l = self.lesson(self.a2, self.a1)
        self.assertEqual(l.new, self.a2.words[:5])
        self.assertEqual(set(l.reviews), set(self.a1.words[:8]))
        built = []
        while step := l.next():
            if step.kind == BUILD:
                built.append(step.item.id)
            l.complete_step(True, 5)
        self.assertEqual(len(built), 4)
        self.assertEqual(sum(id.startswith("a2-") for id in built), 2)
        # Back in A1 the daily five are used up, and A2 cards wait their turn
        self.assertEqual(self.lesson(self.a1, self.a2).new, [])
        tomorrow = self.lesson(self.a1, self.a2, DAY + timedelta(1))
        self.assertEqual(tomorrow.new, self.a1.words[8:13])
        self.assertLessEqual(set(self.a2.words[:5]), set(tomorrow.reviews))

    def test_cards_from_the_shorter_schedule_go_on(self):
        """Box 6 used to be the last one; such a card moves on to 120 days."""
        day = DAY
        for _ in range(6):
            self.store.grade(WORD, "1", True, day)
            day = self.store.cards(WORD)["1"].due
        self.assertEqual(self.store.cards(WORD)["1"].box, 6)
        self.store.grade(WORD, "1", True, day)
        card = self.store.cards(WORD)["1"]
        self.assertEqual((card.box, (card.due - day).days), (7, 120))

    def test_borrowed_words_dont_hold_a_sentence_back(self):
        """Starting with A2, a sentence made of A1 words can come at once."""
        a1 = {key for w in self.a1.words for key in w.keys}
        l = self.lesson(self.a2, self.a1)
        while step := l.next():
            if step.kind == BUILD:
                self.assertLessEqual(set(step.item.words) - a1,
                                     {key for w in self.a2.words[:5] for key in w.keys})
            l.complete_step(True, 5)

    def test_practice(self):
        studio = Studio(self.store, random.Random(1))
        studio.use(self.a2, self.a1.words)
        self.store.grade(WORD, self.a1.words[0].id, False, DAY)
        self.assertEqual(studio.hard_words(), [self.a1.words[0]])
        self.assertEqual(studio.unseen_words(), self.a2.words)
        self.assertEqual(len(studio.phrases), len(self.a2.phrases))

    def test_reflexive_verbs(self):
        verb = next(w for w in EVERY_WORD if w.forms[0] == "sich freuen")
        self.assertEqual(check.check_word(verb, "sich freuen", EVERY_WORD).status, "right")
        r = check.check_word(verb, "freuen", EVERY_WORD)
        self.assertEqual(r.status, "retry")
        self.assertIn("sich", r.message)


if __name__ == "__main__":
    unittest.main()
