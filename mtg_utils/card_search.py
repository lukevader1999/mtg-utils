"""Freie Scryfall-Suche nach Karten, die in das Deck eines Commanders passen.

An Scryfall gehen nur der Suchausdruck und die Einschränkungen (Farbidentität, Format, Papier).
"""

from collections.abc import Callable
from typing import Any
from urllib.parse import urlencode

from . import scryfall
from .cards import Card, _card
from .deck_search import NO_MATCH, SEARCH_URL, check_query
from .errors import MtgUtilsError

MAX_PAGE = 1000
COLORLESS = "c"


def build_query(query: str, colors: str) -> str:
    """Ausdruck des Nutzers, eingeschränkt auf Farbidentität, Commander-Format und Papierkarten."""
    return f"({query}) id<={colors.lower() or COLORLESS} f:commander game:paper"


def search(
    query: str, colors: str, page: int = 1, request: Callable[..., Any] | None = None,
) -> tuple[list[Card], bool]:
    """(Karten einer Seite nach EDHREC-Rang, gibt es weitere Seiten?). Ohne Ausdruck keine Anfrage."""
    query = check_query(query)
    if not 1 <= page <= MAX_PAGE:
        raise MtgUtilsError("Ungültige Seite.")
    if not query:
        return [], False
    url = SEARCH_URL + "?" + urlencode(
        {"q": build_query(query, colors), "unique": "cards", "order": "edhrec", "page": page})
    try:
        response = (request or scryfall.request_json)(url, not_found=NO_MATCH)
    except MtgUtilsError as error:
        if str(error) == NO_MATCH:
            return [], False
        raise
    if not isinstance(response, dict) or not isinstance(response.get("data"), list):
        raise MtgUtilsError("Scryfall: unerwartete Antwort.")
    # Klammern im Ausdruck („a) or (b“) könnten die Einschränkungen aushebeln, darum hier noch einmal prüfen
    cards = [c for c in map(_card, response["data"])
             if set(c.color_identity) <= set(colors) and c.commander_legality in ("", "legal")]
    return cards, bool(response.get("has_more"))
