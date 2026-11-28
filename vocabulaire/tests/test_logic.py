import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from vocabulaire.importer import export_text, parse_text  # noqa: E402
from vocabulaire.quiz import Quiz, Verdict, check, make_questions  # noqa: E402
from vocabulaire.storage import Store, Word  # noqa: E402


class CheckTest(unittest.TestCase):
    def test_exact_and_case(self):
        self.assertIs(check("  Le  Chat. ", "le chat", "fr")[0], Verdict.CORRECT)

    def test_wrong(self):
        self.assertIs(check("le chien", "le chat", "fr")[0], Verdict.WRONG)
        self.assertIs(check("", "le chat", "fr")[0], Verdict.WRONG)

    def test_optional_articles(self):
        self.assertIs(check("chat", "le chat", "fr")[0], Verdict.CORRECT)
        self.assertIs(check("oiseau", "l'oiseau", "fr")[0], Verdict.CORRECT)
        self.assertIs(check("l’oiseau", "l'oiseau", "fr")[0], Verdict.CORRECT)
        self.assertIs(check("eat", "to eat", "en")[0], Verdict.CORRECT)
        self.assertIs(check("the cat", "cat", "en")[0], Verdict.CORRECT)
        # un article donné doit être le bon
        self.assertIs(check("la chat", "le chat", "fr")[0], Verdict.WRONG)
        self.assertIs(check("chat", "le chat", "fr", optional_articles=False)[0], Verdict.WRONG)

    def test_accents(self):
        self.assertIs(check("l'elephant", "l'éléphant", "fr")[0], Verdict.ACCENTS)
        self.assertIs(check("coeur", "le cœur", "fr")[0], Verdict.ACCENTS)
        self.assertIs(check("le cœur", "le cœur", "fr")[0], Verdict.CORRECT)

    def test_alternatives(self):
        self.assertIs(check("automobile", "car / automobile", "en")[0], Verdict.CORRECT)
        self.assertEqual(check("bus", "car / automobile", "en")[1], "car / automobile")


class QuizTest(unittest.TestCase):
    def words(self):
        return [Word("the cat", "le chat"), Word("the elephant", "l'éléphant"), Word("red", "rouge")]

    def test_flow_and_retry(self):
        rng = random.Random(1)
        quiz = Quiz(make_questions(self.words(), "en-fr", rng), strict_accents=True)
        answers = {"the cat": "chat", "the elephant": "elephant", "red": "bleu"}
        while not quiz.finished:
            quiz.submit(answers[quiz.current.en])
            quiz.advance()
        self.assertEqual((quiz.score, quiz.total), (1, 3))
        retry = quiz.retry(rng)
        self.assertEqual(sorted(q.en for q in retry.questions), ["red", "the elephant"])

    def test_accents_tolerated(self):
        quiz = Quiz(make_questions([Word("the elephant", "l'éléphant")], "en-fr"))
        self.assertTrue(quiz.submit("elephant").correct)

    def test_reverse_direction(self):
        q = make_questions([Word("the cat", "le chat")], "fr-en")[0]
        self.assertEqual((q.prompt, q.target_lang), ("le chat", "en"))

    def test_new_series_is_shuffled_differently(self):
        words = [Word(f"w{i}", f"m{i}") for i in range(3)]
        rng = random.Random(0)
        previous = make_questions(words, "en-fr", rng)
        for _ in range(50):
            again = make_questions(words, "en-fr", rng, avoid=previous)
            self.assertNotEqual([q.en for q in again], [q.en for q in previous])
            self.assertEqual(sorted(q.en for q in again), ["w0", "w1", "w2"])
            previous = again

    def test_single_word_series(self):
        words = [Word("cat", "chat")]
        first = make_questions(words, "en-fr")
        self.assertEqual(len(make_questions(words, "en-fr", avoid=first)), 1)

    def test_percent(self):
        quiz = Quiz(make_questions(self.words(), "en-fr"))
        for _ in range(3):
            quiz.submit("chat" if quiz.current.en == "the cat" else "x")
            quiz.advance()
        self.assertEqual((quiz.score, quiz.total, quiz.percent), (1, 3, 33))

    def test_double_submit(self):
        quiz = Quiz(make_questions(self.words(), "mixed"))
        quiz.submit("x")
        with self.assertRaises(RuntimeError):
            quiz.submit("y")


class ImportTest(unittest.TestCase):
    def test_separators(self):
        text = "cat ; chat\ndog\tchien\nbird = oiseau\nhorse : cheval\ncow - vache\nmouse,souris\n# note\n\nnimporte quoi\n"
        r = parse_text(text)
        self.assertEqual(
            r.pairs,
            [("cat", "chat"), ("dog", "chien"), ("bird", "oiseau"), ("horse", "cheval"),
             ("cow", "vache"), ("mouse", "souris")],
        )
        self.assertEqual(r.ignored, [9])

    def test_header_sets_order(self):
        r = parse_text("Français;Anglais\nle chat;the cat\n")
        self.assertEqual((r.detected_first, r.pairs), ("fr", [("the cat", "le chat")]))

    def test_french_first(self):
        self.assertEqual(parse_text("chat;cat", first="fr").pairs, [("cat", "chat")])

    def test_quoted_csv_and_extra_columns(self):
        self.assertEqual(parse_text('"car, auto";voiture;note').pairs, [("car, auto", "voiture")])

    def test_export_roundtrip(self):
        words = [Word("a; b", 'le "x"'), Word("cat", "chat")]
        r = parse_text(export_text(words))
        self.assertEqual(r.pairs, [("a; b", 'le "x"'), ("cat", "chat")])


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = os.path.join(self.tmp.name, "data")
        self.conf = os.path.join(self.tmp.name, "conf")

    def tearDown(self):
        self.tmp.cleanup()

    def test_sample_then_persistence(self):
        store = Store(self.data, self.conf)
        self.assertEqual(len(store.lists), 1)
        wl = store.add_list("Couleurs", [("red", "rouge"), ("Red", "Rouge"), ("blue", "bleu")])
        self.assertEqual(len(wl.words), 2)
        store.record_score(wl, "en-fr", 1, 2)
        store.delete_list(store.lists[0])
        again = Store(self.data, self.conf)
        self.assertEqual([l.name for l in again.lists], ["Couleurs"])
        self.assertEqual(again.lists[0].best, {"en-fr": [1, 2]})

    def test_password(self):
        store = Store(self.data, self.conf)
        self.assertFalse(store.has_password())
        with self.assertRaises(ValueError):
            store.set_password("abc")
        store.set_password("secret")
        again = Store(self.data, self.conf)
        self.assertTrue(again.check_password("secret"))
        self.assertFalse(again.check_password("Secret"))
        self.assertNotIn("secret", open(again.config_path, encoding="utf-8").read())

    def test_corrupt_file_is_kept_aside(self):
        os.makedirs(self.data)
        with open(os.path.join(self.data, "lists.json"), "w") as f:
            f.write("{pas du json")
        store = Store(self.data, self.conf)
        self.assertEqual(store.lists, [])
        self.assertTrue(store.warnings)
        self.assertTrue(any(n.startswith("lists.json.illisible") for n in os.listdir(self.data)))


if __name__ == "__main__":
    unittest.main()
