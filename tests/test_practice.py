import random
import unittest
from datetime import date, timedelta

from almanca import check, paths
from almanca.content import load_phrases, load_sentences, load_words
from almanca.lesson import Lesson
from almanca.practice import PHRASE, Studio
from almanca.store import SENTENCE, WORD, Store

WORDS = load_words(paths.SEED / "kelimeler.csv")[0]
SENTENCES = load_sentences(paths.SEED / "cumleler.csv")[0]
PHRASES, PHRASE_PROBLEMS = load_phrases(paths.SEED / "tabirler.csv")
TODAY = date.today()
TOMORROW = TODAY + timedelta(1)


def play(round_, answer=lambda step: True):
    steps = []
    while step := round_.next():
        steps.append(step)
        round_.complete_step(answer(step), 5)
    return steps


class Base(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)
        self.studio = Studio(self.store, random.Random(3))
        self.studio.words, self.studio.sentences = WORDS, SENTENCES
        self.studio.phrases = PHRASES

    def know(self, count, box=1, last=TODAY - timedelta(1)):
        for w in WORDS[:count]:
            for _ in range(box):
                self.store.grade(WORD, w.id, True, last)


class Words(Base):
    def test_right_answers_change_nothing(self):
        self.know(30, box=2)
        before = self.store.cards(WORD)
        play(self.studio.word_round())
        play(self.studio.article_round())
        self.assertEqual(self.store.cards(WORD), before)

    def test_wrong_answer_comes_back_tomorrow_and_once_in_the_round(self):
        self.know(5, box=4)
        steps = play(self.studio.word_round(), lambda s: s.item.id != "1")
        self.assertEqual([s.again for s in steps if s.item.id == "1"], [False, True])
        card = self.store.cards(WORD)["1"]
        self.assertEqual((card.box, card.due, card.wrong), (0, TOMORROW, 1))
        self.assertEqual([w.id for w in self.studio.hard_words()], ["1"])
        self.assertEqual(self.store.cards(WORD)["2"].box, 4)

    def test_a_word_due_today_stays_due_today(self):
        self.know(5)
        play(self.studio.article_round(), lambda s: False)
        lesson = Lesson(self.store, WORDS, SENTENCES, TODAY)
        self.assertEqual(len(lesson.reviews), 5)

    def test_rounds_change(self):
        self.know(40)
        first = {s.item.id for s in play(self.studio.word_round())}
        second = {s.item.id for s in play(self.studio.word_round())}
        self.assertEqual((len(first), first & second), (10, set()))

    def test_extra_words_leave_the_daily_ones_alone(self):
        steps = play(self.studio.new_word_round())
        self.assertEqual([s.kind for s in steps], ["show"] * 5 + ["ask"] * 5)
        self.assertEqual(set(self.store.cards(WORD)), {w.id for w in WORDS[:5]})
        daily = Lesson(self.store, WORDS, SENTENCES, TODAY)
        self.assertEqual([w.id for w in daily.new], [w.id for w in WORDS[5:10]])
        self.assertEqual(self.store.extra_words(TOMORROW), 0)

    def test_streak_and_daily_lesson_untouched(self):
        self.know(20)
        play(self.studio.word_round())
        play(self.studio.sentence_round())
        self.assertEqual(self.store.finished_days(), set())
        self.assertEqual(self.store.day(TODAY).seconds, 0)

    def test_sentences(self):
        self.know(5)
        steps = play(self.studio.sentence_round())
        self.assertEqual(len(steps), 8)
        known = {f for w in WORDS[:5] for f in w.forms}
        self.assertLessEqual(set(steps[0].item.words), known)
        self.assertEqual(len(self.store.cards(SENTENCE)), 8)

    def test_nothing_seen_yet(self):
        self.assertEqual(play(self.studio.word_round()), [])
        self.assertEqual(play(self.studio.article_round()), [])


class Phrases(Base):
    def test_starter_file(self):
        self.assertEqual(PHRASE_PROBLEMS, [])
        self.assertGreaterEqual(len(PHRASES), 80)
        self.assertEqual(len({p.turkish for p in PHRASES}), len(PHRASES))
        for p in PHRASES:
            for a in p.answers:
                self.assertEqual(check.check_sentence(p, a).status, "right")
            built = " ".join(check.tiles(p, set()))
            self.assertEqual(check.check_sentence(p, built, typed=False).status, "right", p)

    def test_first_round(self):
        steps = play(self.studio.phrase_round())
        self.assertEqual([s.kind for s in steps], ["show"] * 4 + ["question"] * 4)
        for s in steps[4:]:
            self.assertEqual(len(set(s.item.options)), 4)
            self.assertEqual(s.item.options[0], s.item.answers[0])
        self.assertEqual(len(self.store.cards(PHRASE)), 4)
        self.assertEqual(self.store.cards(WORD), {})

    def test_from_choosing_to_typing(self):
        phrase = next(p for p in PHRASES if p.answers[0].startswith("Ich drücke"))
        self.studio.phrases = [phrase]
        seen = []
        for box in (1, 2, 3):
            self.store.grade(PHRASE, phrase.id, True, TODAY - timedelta(60))
            self.assertEqual(self.store.cards(PHRASE)[phrase.id].box, box)
            step = self.studio.phrase_round().next()
            seen.append((step.kind, step.typed))
        self.assertEqual(seen, [("build", False), ("build", False), ("build", True)])

    def test_same_day_repeats_do_not_lengthen(self):
        self.studio.phrases = PHRASES[:4]
        play(self.studio.phrase_round())
        for _ in range(3):
            steps = play(self.studio.phrase_round())
            self.assertEqual(len(steps), 4)
        self.assertEqual({c.box for c in self.store.cards(PHRASE).values()}, {1})

    def test_topic(self):
        steps = play(self.studio.phrase_round("Deyimler"))
        ids = {s.item.id for s in steps if s.kind == "question"}
        self.assertEqual({p.topic for p in PHRASES if p.id in ids}, {"Deyimler"})


if __name__ == "__main__":
    unittest.main()
