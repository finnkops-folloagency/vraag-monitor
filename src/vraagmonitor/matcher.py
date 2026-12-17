"""Zoekopdrachten uit Search Console koppelen aan de vragen in de lijst.

Een zoekopdracht hoort bij een vraag als beide na normalisatie dezelfde set woorden hebben:
kleine letters, zonder leestekens en zonder lidwoorden en vulwoorden. Zo tellen
"Wat is een goede bellyboat?" en "wat is goede bellyboat" als dezelfde vraag, maar
"hoe oud wordt een karper" en "hoe oud worden karpers" niet. Dat is bewust streng:
liever een vraag zonder data dan cijfers van een andere vraag.
"""

from __future__ import annotations

import re
import unicodedata

STOPWOORDEN = {"de", "het", "een", "t", "je", "u", "ik", "mijn", "te", "er", "the", "a", "an"}


def tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text or "").lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return text.split()


def key(text: str) -> str:
    """Matchsleutel: gesorteerde unieke woorden zonder stopwoorden."""
    return " ".join(sorted({t for t in tokens(text) if t not in STOPWOORDEN}))


def query_regex(questions: list[str]) -> str:
    """RE2-filter voor de Search Console API: alleen zoekopdrachten die beginnen met een
    beginwoord uit de lijst. Dat houdt de API-antwoorden klein, ook bij een grote site."""
    first = sorted({tokens(q)[0] for q in questions if tokens(q)})
    return "^(" + "|".join(re.escape(w) for w in first) + ")( |$)"


class Matcher:
    def __init__(self, vragen: dict[str, str]):
        """vragen: Vraag-ID -> vraagtekst."""
        self.by_key: dict[str, list[str]] = {}
        for vid, tekst in vragen.items():
            k = key(tekst)
            if k:
                self.by_key.setdefault(k, []).append(vid)

    def ids(self, query: str) -> list[str]:
        return self.by_key.get(key(query), [])
