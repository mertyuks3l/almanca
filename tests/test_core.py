import random
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from almanca import check, lesson, paths, reminder
from almanca.content import load_sentences, load_words
from almanca.store import SENTENCE, WORD, Store
from almanca.streak import streak

WORDS, WORD_PROBLEMS = load_words(paths.SEED / "kelimeler.csv")
SENTENCES, SENTENCE_PROBLEMS = load_sentences(paths.SEED / "cumleler.csv")
BY_FORM = {w.forms[0]: w for w in WORDS}
DAY = date(2027, 1, 1)


def ask(form, answer):
    return check.check_word(BY_FORM[form], answer, WORDS).status


class Content(unittest.TestCase):
    def test_starter_files_are_clean(self):
        self.assertEqual(WORD_PROBLEMS + SENTENCE_PROBLEMS, [])
        self.assertGreaterEqual(len(WORDS), 300)
        self.assertGreaterEqual(len(SENTENCES), 80)
        forms = {f for w in WORDS for f in w.forms}
        for s in SENTENCES:
            self.assertTrue(s.words, s)
            self.assertLessEqual(set(s.words), forms, s)

    def load(self, text, loader=load_words):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "x.csv")
            file.write_bytes(text)
            return loader(file)

    def test_bad_rows_are_reported_not_fatal(self):
        words, problems = self.load(
            "numara,tur,artikel,almanca,turkce\n1,isim,das,Haus,ev\n2,isim,,Hund,köpek\n"
            "3,isim,dem,Hut,şapka\n1,sayı,,eins,bir\n5,fiil,,gehen,\n,fiil,,gehen,gitmek\n"
            "7,fiil,,a,b,c\n\n".encode())
        self.assertEqual([w.id for w in words], ["1", "gehen"])
        self.assertEqual(len(problems), 5)
        self.assertIn("satır 3", problems[0])

    def test_libreoffice_semicolons_and_bom(self):
        words, problems = self.load(
            "\ufeffnumara;tur;artikel;almanca;turkce\r\n1;isim;das;Haus;ev\r\n".encode())
        self.assertEqual((len(words), problems), (1, []))

    def test_missing_column_and_file(self):
        self.assertIn("turkce", self.load(b"numara,almanca\n1,gut\n")[1][0])
        self.assertEqual(len(load_words(Path("/yok/x.csv"))[1]), 1)
        self.assertEqual(len(self.load(b"almanca,turkce\n\xff\xfe,x\n")[1]), 1)


class Check(unittest.TestCase):
    def test_every_word_and_sentence_accepts_itself(self):
        for w in WORDS:
            for form in w.forms:
                full = f"{w.article} {form}".strip()
                self.assertEqual(check.check_word(w, full, WORDS), check.Result("right"), w)
        for s in SENTENCES:
            for a in s.answers:
                self.assertEqual(check.check_sentence(s, a).status, "right", a)
            nouns = {w.forms[0] for w in WORDS if w.is_noun}
            built = " ".join(check.tiles(s, nouns))
            self.assertEqual(check.check_sentence(s, built, typed=False).status, "right", s)

    def test_umlauts(self):
        for answer in ("die Tür", "die Tuer", "DIE TUER", "die Tu\u0308r"):
            self.assertEqual(ask("Tür", answer), "right", answer)
        for answer in ("weiß", "weiss", "WEISS", "WEIẞ"):
            self.assertEqual(ask("weiß", answer), "right", answer)
        self.assertEqual(ask("schön", "schoen"), "right")
        self.assertEqual(ask("schön", "schon"), "retry")
        self.assertEqual(ask("trinken", "trınken"), "right")

    def test_article_is_required(self):
        self.assertEqual(ask("Wasser", "das Wasser"), "right")
        self.assertEqual(ask("Wasser", "das wasser"), "right")
        self.assertEqual(ask("Wasser", "Wasser"), "retry")
        self.assertEqual(ask("Wasser", "das"), "retry")
        self.assertEqual(ask("Wasser", "die Wasser"), "wrong")
        self.assertIn("artikel yanlış",
                      check.check_word(BY_FORM["Wasser"], "die Wasser").message)

    def test_near_misses(self):
        self.assertEqual(ask("Hund", "der Hunt"), "retry")     # short: another chance
        self.assertEqual(ask("Hut", "der Hat"), "wrong")       # too short to forgive
        self.assertEqual(ask("bekommen", "nehmen"), "retry")   # also "almak"
        self.assertEqual(ask("Mutter", "die Butter"), "wrong")  # another real word
        self.assertEqual(ask("Wasser", "xyz"), "wrong")
        self.assertEqual(ask("gut", "  "), "retry")


class Typos(unittest.TestCase):
    KNOWN = check.known_words(WORDS, SENTENCES)

    def word(self, form, answer):
        r = check.check_word(BY_FORM[form], answer, WORDS)
        return r.status, r.typo

    def sentence(self, target, answer, **options):
        s = next(s for s in SENTENCES if target in s.answers)
        r = check.check_sentence(s, answer, known=self.KNOWN, **options)
        return r.status, r.typo

    def test_slips_are_accepted_and_shown(self):
        for form, answer in (("Wasser", "das Waser"), ("Wasser", "das Wassre"),
                             ("Wasser", "das Wassser"), ("Milch", "die Milhc"),
                             ("Milch", "dei Milch"), ("trinken", "trnken"),
                             ("sprechen", "sprehcen"), ("Mädchen", "das Maedhcen")):
            self.assertEqual(self.word(form, answer), ("right", True), answer)
        self.assertEqual(check.check_word(BY_FORM["Wasser"], "das Waser", WORDS).message,
                         "Ufak bir yazım hatası: Waser değil, Wasser.")
        for answer in ("Ich tirnke Wasser", "Ihc trinke Wasser.", "ich trinke Waser"):
            self.assertEqual(self.sentence("Ich trinke Wasser.", answer), ("right", True), answer)

    def test_german_mistakes_are_not_typos(self):
        for form, answer, status in (
                ("Wasser", "die Waser", "wrong"),      # article
                ("Wasser", "Waser", "retry"),          # article missing
                ("trinken", "trinke", "retry"),        # conjugated
                ("Katze", "die Katzen", "retry"),      # plural
                ("schön", "schon", "retry"),           # another word
                ("Mutter", "die Butter", "wrong"),
                ("gehen", "sehen", "wrong"),
                ("Wasser", "das Wsaer", "wrong")):     # two slips
            self.assertEqual(self.word(form, answer), (status, False), answer)
        for target, answer in (("Ich trinke Wasser.", "Ich trinkt Wasser"),
                               ("Ich trinke Wasser.", "Ich trinken Wasser"),
                               ("Ich habe einen Hund.", "Ich habe einem Hund"),
                               ("Ich habe einen Hund.", "Ich habe eine Hund"),
                               ("Meine Mutter ist hier.", "Deine Mutter ist hier"),
                               ("Meine Mutter ist hier.", "Keine Mutter ist hier"),
                               ("Ich trinke Wasser.", "Ihc tirnke Wasser")):
            self.assertNotEqual(self.sentence(target, answer)[0], "right", answer)
        self.assertNotEqual(self.sentence("Ich trinke Wasser.", "Ich tirnke Wasser",
                                          strict=True)[0], "right")

    def test_no_listed_word_passes_for_another(self):
        # Only spellings one edit apart could be confused at all
        folded = [(w, check.fold(w.forms[0])) for w in WORDS]
        close = [(a, b) for a, x in folded for b, y in folded if check.one_typo_apart(x, y)]
        self.assertGreater(len(close), 20)
        for a, b in close:
            typed = f"{a.article} {b.forms[0]}".strip()
            self.assertNotEqual(check.check_word(a, typed, WORDS).status, "right", (a, b))

    def test_other_vowel_in_a_sentence(self):
        for target, answer in (("Mein Chef spricht Deutsch.", "Mein Chef sprecht Deutsch"),
                               ("Mein Chef spricht Deutsch.", "Mein Chef sprichst Deutsch")):
            self.assertNotEqual(self.sentence(target, answer)[0], "right", answer)
        self.assertEqual(self.sentence("Mein Chef spricht Deutsch.", "Mein Chef spircht Deutsch"),
                         ("right", True))


class Lessons(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)

    def start(self, day=DAY, words=WORDS, sentences=SENTENCES):
        return lesson.Lesson(self.store, words, sentences, day, random.Random(1))

    def run_all(self, lesson_, answer=lambda s: True, seconds=10):
        steps = []
        while step := lesson_.next():
            steps.append(step)
            lesson_.complete_step(answer(step), seconds)
        return steps

    def test_first_day(self):
        l = self.start()
        steps = self.run_all(l)
        self.assertEqual([s.kind for s in steps], ["show"] * 5 + ["ask"] * 5 + ["build"] * 4)
        known = {w.forms[0] for w in WORDS[:5]}
        for s in steps[-4:]:
            self.assertLessEqual(set(s.item.words), known)
            self.assertFalse(s.typed)
        self.assertTrue(self.store.day(DAY).done)
        self.assertIsNone(self.start().next())

    def test_missed_word_comes_back_once_and_tomorrow(self):
        l = self.start()
        target = WORDS[0].id
        steps = self.run_all(l, lambda s: s.item.id != target or s.kind == "show")
        asks = [s for s in steps if s.kind == "ask" and s.item.id == target]
        self.assertEqual([s.again for s in asks], [False, True])
        card = self.store.cards(WORD)[target]
        self.assertEqual((card.box, card.due), (0, DAY + timedelta(1)))

    def test_intervals(self):
        day, gaps = DAY, []
        for _ in range(7):
            self.store.grade(WORD, "1", True, day)
            due = self.store.cards(WORD)["1"].due
            gaps.append((due - day).days)
            day = due
        self.assertEqual(gaps, [1, 3, 7, 14, 30, 60, 60])
        self.store.grade(WORD, "1", False, day)
        self.assertEqual(self.store.cards(WORD)["1"].box, 0)

    def test_closed_halfway_goes_on(self):
        l = self.start()
        for _ in range(7):  # 5 shown, 2 asked
            l.next()
            l.complete_step(True, 10)
        again = self.start()
        self.assertEqual(again.seconds, 70)
        self.assertFalse(self.store.day(DAY).done)
        steps = self.run_all(again)
        self.assertEqual(sum(s.kind == "ask" for s in steps), 3)
        self.assertEqual(len(self.store.cards(WORD)), 5)
        self.assertEqual(len(self.store.cards(SENTENCE)), 4)

    def test_time_limits(self):
        for w in WORDS[:60]:
            self.store.grade(WORD, w.id, True, DAY - timedelta(5))
        l = self.start()
        steps = self.run_all(l, lambda s: False, seconds=50)
        self.assertEqual([s.kind for s in steps], ["ask"] * 10 + ["build"] * 2)
        self.assertEqual(l.seconds, 600)
        self.assertTrue(self.store.day(DAY).done)

    def test_leaving_the_desk_is_not_counted(self):
        l = self.start()
        l.next()
        l.complete_step(True, 9999)
        self.assertEqual(l.seconds, 60)

    def test_empty_lists(self):
        self.assertTrue(self.start(words=[], sentences=[]).is_empty)

    def test_a_year_of_lessons(self):
        """80 % right answers, realistic pace: stays under 10 minutes and the
        review pile doesn't grow without end."""
        rng = random.Random(7)
        pace = {"show": 7, "ask": 11, "build": 28}
        worst = worst_due = 0
        finished = None
        for n in range(365):
            day = DAY + timedelta(n)
            l = self.start(day)
            while step := l.next():
                l.complete_step(rng.random() < 0.8, pace[step.kind])
            worst = max(worst, l.seconds)
            cards = self.store.cards(WORD)
            worst_due = max(worst_due, sum(c.due <= day for c in cards.values()))
            if finished is None and len(cards) == len(WORDS):
                finished = n + 1
        print(f"\n  en uzun ders {worst / 60:.1f} dk, en çok birikme {worst_due}, "
              f"liste {finished}. günde bitti")
        self.assertLess(worst, 10 * 60 + 30)
        self.assertLess(worst_due, 60)
        self.assertIsNotNone(finished)


class Streak(unittest.TestCase):
    def days(self, *back):
        return {DAY - timedelta(n) for n in back}

    def test_counting(self):
        for back, expected in (
            ((), (0, 0)),
            ((0,), (1, 1)),
            ((1,), (1, 1)),             # today is still open
            ((2,), (0, 1)),             # yesterday was missed
            ((0, 1, 2), (3, 3)),        # crosses the new year
            ((1, 2, 3), (3, 3)),
            ((0, 2, 3, 4, 5), (1, 4)),  # the longest lies in the past
        ):
            self.assertEqual(streak(self.days(*back), DAY), expected, back)

    def test_only_finished_lessons_count(self):
        store = Store(":memory:")
        self.addCleanup(store.close)
        store.save_day(DAY - timedelta(1), 300, 4, True)
        store.save_day(DAY, 120, 0, False)
        self.assertEqual(streak(store.finished_days(), DAY), (1, 1))
        store.save_day(DAY, 400, 4, True)
        store.save_day(DAY, 400, 4, False)  # finished stays finished
        self.assertEqual(streak(store.finished_days(), DAY), (2, 2))


class Reminder(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)
        self.store.set_setting("hatirlatma_saati", "19:00")

    def at(self, hour, minute=0, **options):
        now = datetime(DAY.year, DAY.month, DAY.day, hour, minute)
        return reminder.message(self.store, now, **options)

    def test_when_to_remind(self):
        self.assertIsNotNone(self.at(19))
        self.assertIsNotNone(self.at(23, 59))   # switched on late in the evening
        self.assertIsNone(self.at(8))           # yesterday's missed reminder
        self.assertIsNotNone(self.at(8, force=True))
        self.store.save_day(DAY, 100, 1, False)
        self.assertIsNotNone(self.at(19))       # half a lesson isn't enough
        self.store.save_day(DAY, 400, 4, True)
        self.assertIsNone(self.at(19))
        self.assertIsNone(self.at(19, force=True))

    def test_mentions_the_streak(self):
        self.assertNotIn("serin", self.at(19)[1])
        self.store.save_day(DAY - timedelta(1), 400, 4, True)
        self.assertIn("1 günlük serin", self.at(19)[1])

    def test_without_systemd_nothing_is_written(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(reminder, "has_systemd", return_value=False), \
                mock.patch.object(reminder, "unit_dir", return_value=Path(folder)):
            self.assertIn("systemd", reminder.problem())
            self.assertRaises(RuntimeError, reminder.schedule, self.store, True, "19:00")
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_times(self):
        self.assertEqual(reminder.read_time("7:05"), "07:05")
        for bad in ("25:00", "19", "", "19:00; rm"):
            self.assertRaises(ValueError, reminder.read_time, bad)


if __name__ == "__main__":
    unittest.main()
