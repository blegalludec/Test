"""Lecture de listes de mots saisies ou importées (texte, CSV, TSV)."""

import csv
from dataclasses import dataclass, field

from .quiz import strip_accents

_HEADER = {
    "en": {"anglais", "english", "en", "eng", "mot anglais", "mots anglais"},
    "fr": {"francais", "french", "fr", "fra", "mot francais", "mots francais"},
}
# Séparateurs essayés dans l'ordre. Ceux de type CSV gèrent les guillemets.
_CSV_SEPARATORS = ("\t", ";")
_PAIR_SEPARATORS = ("=", " : ", ":", " – ", " - ")


@dataclass
class ParseResult:
    pairs: list = field(default_factory=list)  # [(anglais, français)]
    ignored: list = field(default_factory=list)  # numéros des lignes non comprises
    detected_first: str = None  # "en" ou "fr" si une ligne d'en-tête a été vue


def decode(data):
    """Décode un fichier texte (UTF-8, ou Windows-1252 pour les CSV Excel)."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            pass
    return data.decode("latin-1")


def _clean(cell, unquote=True):
    if unquote:
        cell = cell.strip().strip('"')
    return " ".join(cell.split())


def split_line(line):
    for sep in _CSV_SEPARATORS + (",",):
        if sep in line:
            if sep == "," and any(s.strip() and s in line for s in _PAIR_SEPARATORS):
                break
            cells = [_clean(c, unquote=False) for c in next(csv.reader([line], delimiter=sep))]
            cells = [c for c in cells if c]
            if len(cells) >= 2:
                return cells[0], cells[1]
            return None
    for sep in _PAIR_SEPARATORS:
        if sep in line:
            left, right = (_clean(c) for c in line.split(sep, 1))
            if left and right:
                return left, right
            return None
    return None


def _header_lang(cell):
    key = strip_accents(cell.casefold()).strip()
    for lang, names in _HEADER.items():
        if key in names:
            return lang
    return None


def parse_text(text, first="en"):
    """Analyse une ligne par mot : « cat ; chat ». `first` : langue de la 1re colonne."""
    result = ParseResult()
    seen_content = False
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        pair = split_line(line)
        if pair is None:
            result.ignored.append(number)
            continue
        if not seen_content:
            seen_content = True
            a, b = _header_lang(pair[0]), _header_lang(pair[1])
            if a and b and a != b:
                result.detected_first = a
                first = a
                continue
        result.pairs.append(pair if first == "en" else (pair[1], pair[0]))
    return result


def export_text(words):
    lines = ["anglais;français"]
    for w in words:
        lines.append(f"{_quote(w.en)};{_quote(w.fr)}")
    return "\n".join(lines) + "\n"


def _quote(cell):
    if ";" in cell or '"' in cell:
        return '"' + cell.replace('"', '""') + '"'
    return cell
