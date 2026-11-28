"""Logique de l'interrogation : correction des réponses et déroulement."""

import random
import re
import unicodedata
from dataclasses import dataclass
from enum import Enum

# Sens d'interrogation : (identifiant, libellé)
DIRECTIONS = (
    ("en-fr", "Anglais → Français"),
    ("fr-en", "Français → Anglais"),
    ("mixed", "Les deux, au hasard"),
)

# Articles que l'on peut omettre quand l'option « articles facultatifs » est
# active. Les formes longues doivent précéder les courtes.
_ARTICLES = {
    "fr": ("de la ", "de l'", "le ", "la ", "les ", "l'", "un ", "une ", "des ", "du "),
    "en": ("the ", "an ", "a ", "to "),
}

_ALT_SEP = re.compile(r"\s*[/|]\s*")
_SPACES = re.compile(r"\s+")


class Verdict(Enum):
    CORRECT = "correct"
    ACCENTS = "accents"  # juste, à l'exception des accents
    WRONG = "wrong"


def alternatives(cell):
    """Traductions acceptées d'une case : « car / automobile » → 2 réponses."""
    alts = [a.strip() for a in _ALT_SEP.split(cell) if a.strip()]
    return alts or [cell.strip()]


def display(cell):
    return " / ".join(alternatives(cell))


def normalize(text):
    text = unicodedata.normalize("NFC", text).casefold()
    text = text.replace("’", "'").replace("‘", "'").replace("`", "'")
    text = _SPACES.sub(" ", text).strip()
    text = text.strip(" .!?;:,\"«»")
    text = re.sub(r"\s*'\s*", "'", text)
    text = re.sub(r"\s*-\s*", "-", text)
    return text


def strip_accents(text):
    text = text.replace("œ", "oe").replace("æ", "ae")
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def strip_article(text, lang):
    for article in _ARTICLES.get(lang, ()):
        if text.startswith(article) and len(text) > len(article):
            return text[len(article):]
    return text


def _accepted(answer, expected, lang, optional_articles):
    if answer == expected:
        return True
    if not optional_articles:
        return False
    bare = strip_article(expected, lang)
    if bare != expected:
        # La réponse attendue a un article : on peut l'omettre, mais un
        # article donné doit être le bon (« la chat » est refusé).
        return answer == bare
    # Réponse attendue sans article : on tolère que l'enfant en ajoute un.
    return strip_article(answer, lang) == expected


def check(answer, expected_cell, lang, strict_accents=False, optional_articles=True):
    """Corrige une réponse. Renvoie (verdict, réponse attendue à afficher)."""
    del strict_accents  # le verdict ACCENTS est interprété par l'appelant
    given = normalize(answer)
    alts = alternatives(expected_cell)
    if not given:
        return Verdict.WRONG, display(expected_cell)
    for alt in alts:
        if _accepted(given, normalize(alt), lang, optional_articles):
            return Verdict.CORRECT, alt
    plain = strip_accents(given)
    for alt in alts:
        if _accepted(plain, strip_accents(normalize(alt)), lang, optional_articles):
            return Verdict.ACCENTS, alt
    return Verdict.WRONG, display(expected_cell)


@dataclass
class Question:
    prompt: str
    expected: str
    target_lang: str  # "en" ou "fr"
    en: str
    fr: str


@dataclass
class Answer:
    question: Question
    given: str
    verdict: Verdict
    correct: bool  # compté juste dans le score
    shown: str  # réponse attendue à afficher


def _key(question):
    return (question.en, question.fr, question.target_lang)


def shuffle(questions, rng=random, avoid=None):
    """Mélange les questions, sans reprendre l'ordre `avoid` de la série précédente."""
    questions = list(questions)
    previous = [_key(q) for q in avoid] if avoid else None
    for _ in range(20):
        rng.shuffle(questions)
        if len(questions) < 2 or [_key(q) for q in questions] != previous:
            break
    return questions


def make_questions(words, direction, rng=random, avoid=None):
    """Questions d'une nouvelle série, dans le désordre."""
    questions = []
    for word in words:
        target = direction
        if direction == "mixed":
            target = rng.choice(("en-fr", "fr-en"))
        if target == "en-fr":
            questions.append(Question(display(word.en), word.fr, "fr", word.en, word.fr))
        else:
            questions.append(Question(display(word.fr), word.en, "en", word.en, word.fr))
    return shuffle(questions, rng, avoid)


class Quiz:
    def __init__(self, questions, strict_accents=False, optional_articles=True):
        self.questions = list(questions)
        self.strict_accents = strict_accents
        self.optional_articles = optional_articles
        self.index = 0
        self.answers = []

    @property
    def total(self):
        return len(self.questions)

    @property
    def finished(self):
        return self.index >= self.total

    @property
    def current(self):
        return None if self.finished else self.questions[self.index]

    @property
    def score(self):
        return sum(1 for a in self.answers if a.correct)

    @property
    def answered(self):
        return len(self.answers) > self.index

    def submit(self, given):
        if self.finished or self.answered:
            raise RuntimeError("la question courante a déjà une réponse")
        q = self.current
        verdict, shown = check(
            given, q.expected, q.target_lang, self.strict_accents, self.optional_articles
        )
        correct = verdict is Verdict.CORRECT or (
            verdict is Verdict.ACCENTS and not self.strict_accents
        )
        answer = Answer(q, given.strip(), verdict, correct, shown)
        self.answers.append(answer)
        return answer

    def advance(self):
        if not self.answered:
            raise RuntimeError("répondre avant de passer à la suite")
        self.index += 1

    def mistakes(self):
        return [a for a in self.answers if not a.correct]

    def retry(self, rng=random):
        """Nouvelle interrogation limitée aux erreurs, dans le même sens."""
        questions = shuffle([a.question for a in self.mistakes()], rng, self.questions)
        return Quiz(questions, self.strict_accents, self.optional_articles)

    @property
    def percent(self):
        return round(100 * self.score / self.total) if self.total else 100
