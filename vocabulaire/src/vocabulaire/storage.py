"""Enregistrement des listes de mots, des réglages et du mot de passe parent.

Dans le Flatpak, les fichiers sont dans ~/.var/app/<id>/data et
~/.var/app/<id>/config.
"""

import hashlib
import hmac
import json
import os
import secrets
import time
import uuid
from dataclasses import dataclass, field

from .quiz import normalize

PBKDF2_ITERATIONS = 200_000
MIN_PASSWORD_LENGTH = 4

DEFAULT_CONFIG = {
    "strict_accents": False,
    "optional_articles": True,
}

SAMPLE = (
    "Exemple : les animaux",
    [
        ("the cat", "le chat"),
        ("the dog", "le chien"),
        ("the bird", "l'oiseau"),
        ("the horse", "le cheval"),
        ("the cow", "la vache"),
        ("the fish", "le poisson"),
        ("the mouse", "la souris"),
        ("the rabbit", "le lapin"),
    ],
)


@dataclass
class Word:
    en: str
    fr: str


@dataclass
class WordList:
    name: str
    words: list = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    best: dict = field(default_factory=dict)  # sens → [score, total]

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "words": [{"en": w.en, "fr": w.fr} for w in self.words],
            "best": self.best,
        }

    @classmethod
    def from_dict(cls, d):
        words = [Word(str(w["en"]), str(w["fr"])) for w in d.get("words", [])]
        return cls(str(d["name"]), words, str(d.get("id") or uuid.uuid4().hex), dict(d.get("best", {})))


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _hash(password, salt, iterations):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)


class Store:
    def __init__(self, data_dir, config_dir):
        self.lists_path = os.path.join(data_dir, "lists.json")
        self.config_path = os.path.join(config_dir, "config.json")
        self.lists = []
        self.config = dict(DEFAULT_CONFIG)
        self.warnings = []
        self._load()

    # Chargement ----------------------------------------------------------

    def _read(self, path):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            backup = f"{path}.illisible-{time.strftime('%Y%m%d-%H%M%S')}"
            try:
                os.replace(path, backup)
            except OSError:
                pass
            self.warnings.append(f"Fichier illisible mis de côté : {os.path.basename(backup)}")
            return None

    def _load(self):
        data = self._read(self.lists_path)
        if data is None and not os.path.exists(self.lists_path) and not self.warnings:
            self.lists = [WordList(SAMPLE[0], [Word(*p) for p in SAMPLE[1]])]
            self.save_lists()
        elif data is not None:
            self.lists = [WordList.from_dict(d) for d in data.get("lists", [])]
        config = self._read(self.config_path)
        if isinstance(config, dict):
            self.config.update(config)

    def save_lists(self):
        _write_json(self.lists_path, {"version": 1, "lists": [l.to_dict() for l in self.lists]})

    def save_config(self):
        _write_json(self.config_path, self.config)

    # Listes --------------------------------------------------------------

    def get(self, list_id):
        return next((l for l in self.lists if l.id == list_id), None)

    def add_list(self, name, pairs=()):
        wlist = WordList(name.strip())
        self.lists.append(wlist)
        self.add_words(wlist, pairs)  # enregistre
        return wlist

    def delete_list(self, wlist):
        self.lists.remove(wlist)
        self.save_lists()

    def rename_list(self, wlist, name):
        wlist.name = name.strip()
        self.save_lists()

    def add_words(self, wlist, pairs):
        """Ajoute des mots en ignorant les doublons. Renvoie le nombre ajouté."""
        known = {(normalize(w.en), normalize(w.fr)) for w in wlist.words}
        added = 0
        for en, fr in pairs:
            en, fr = en.strip(), fr.strip()
            key = (normalize(en), normalize(fr))
            if not key[0] or not key[1] or key in known:
                continue
            known.add(key)
            wlist.words.append(Word(en, fr))
            added += 1
        if added:
            wlist.best = {}
        self.save_lists()
        return added

    def update_word(self, wlist, word, en, fr):
        word.en, word.fr = en.strip(), fr.strip()
        self.save_lists()

    def remove_word(self, wlist, word):
        index = wlist.words.index(word)
        del wlist.words[index]
        self.save_lists()
        return index

    def insert_word(self, wlist, index, word):
        wlist.words.insert(index, word)
        self.save_lists()

    def record_score(self, wlist, direction, score, total):
        """Garde le meilleur score obtenu sur la liste complète."""
        best = wlist.best.get(direction)
        if not best or best[1] != total or score > best[0]:
            wlist.best[direction] = [score, total]
            self.save_lists()
            return True
        return False

    # Réglages ------------------------------------------------------------

    def setting(self, key):
        return bool(self.config.get(key, DEFAULT_CONFIG[key]))

    def set_setting(self, key, value):
        self.config[key] = bool(value)
        self.save_config()

    # Mot de passe parent -------------------------------------------------

    def has_password(self):
        return isinstance(self.config.get("password"), dict)

    def set_password(self, password):
        if len(password) < MIN_PASSWORD_LENGTH:
            raise ValueError("mot de passe trop court")
        salt = secrets.token_bytes(16)
        self.config["password"] = {
            "algorithm": "pbkdf2-sha256",
            "iterations": PBKDF2_ITERATIONS,
            "salt": salt.hex(),
            "hash": _hash(password, salt, PBKDF2_ITERATIONS).hex(),
        }
        self.save_config()

    def check_password(self, password):
        p = self.config.get("password")
        if not isinstance(p, dict):
            return False
        try:
            digest = _hash(password, bytes.fromhex(p["salt"]), int(p["iterations"]))
            return hmac.compare_digest(digest.hex(), p["hash"])
        except (KeyError, ValueError, TypeError):
            return False
