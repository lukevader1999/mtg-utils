"""Scryfall-Suchsyntax auf die Karten eines Decks anwenden.

Die Suche läuft bei Scryfall, eingeschränkt auf die Kartennamen des Decks (gesendet werden nur diese
Namen und der Suchausdruck). Scryfall erlaubt höchstens 1000 Zeichen je Ausdruck, darum geht es in Teilen.
"""

import time
from collections.abc import Callable, Iterable
from typing import Any
from urllib.parse import urlencode

from . import scryfall
from .errors import MtgUtilsError

SEARCH_URL = "https://api.scryfall.com/cards/search"
MAX_QUERY_LENGTH = 300  # Suchausdruck des Nutzers
MAX_EXPRESSION = 950  # Scryfall: 1000 Zeichen
NO_MATCH = "Keine Treffer."


def check_query(text: str) -> str:
    text = " ".join(text.split())
    if len(text) > MAX_QUERY_LENGTH or any(ord(c) < 32 for c in text):
        raise MtgUtilsError("Ungültiger Suchausdruck.")
    return text


def _chunks(names: Iterable[str], reserved: int) -> list[list[str]]:
    """Namen in Gruppen, deren `!"Name" or …`-Ausdruck samt Nutzerausdruck unter dem Limit bleibt."""
    groups: list[list[str]] = [[]]
    size = reserved + 8
    for name in sorted(set(names)):
        part = len(name) + 8
        if groups[-1] and size + part > MAX_EXPRESSION:
            groups.append([])
            size = reserved + 8
        groups[-1].append(name)
        size += part
    return groups if groups[0] else []


def matching_names(
    names: Iterable[str], query: str, delay: float = scryfall.DELAY_SECONDS,
    request: Callable[..., Any] | None = None,
) -> list[str]:
    """Namen (wie Scryfall sie schreibt) der Karten aus `names`, die auf `query` passen."""
    query = check_query(query)
    if not query:
        return []
    request = request or scryfall.request_json
    found: list[str] = []
    for number, group in enumerate(_chunks(names, len(query))):
        if number:
            time.sleep(delay)
        alternatives = " or ".join('!"' + n.replace('"', "") + '"' for n in group)
        url: str | None = SEARCH_URL + "?" + urlencode({"q": f"({alternatives}) ({query})", "unique": "cards"})
        while url:
            try:
                response = request(url, not_found=NO_MATCH)
            except MtgUtilsError as error:
                if str(error) == NO_MATCH:
                    break
                raise
            found.extend(str(card["name"]) for card in response.get("data", []))
            url = response.get("next_page") if response.get("has_more") else None
            if url:
                time.sleep(delay)
    return found
