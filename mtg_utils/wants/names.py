"""Kartennamen vergleichbar machen."""

import re
import unicodedata

_VERSION = re.compile(r"\s*\(V\.\s*\d+\)")
_FACES = re.compile(r"\s+//?\s+")


def query_name(name: str) -> str:
    """Vorderseitenname ohne Versionszusatz wie `(V.1)`."""
    return _FACES.split(_VERSION.sub("", name).strip())[0]


def match_key(name: str) -> str:
    """Schlüssel je Karte, unabhängig von Schreibweise, Akzenten und Rückseite."""
    decomposed = unicodedata.normalize("NFKD", query_name(name))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
