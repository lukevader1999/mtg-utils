"""Belegung von Karten durch andere gespeicherte Decks (ohne Netzwerk und Dateizugriff)."""

from collections.abc import Iterable
from typing import Any

from ..errors import MtgUtilsError
from .text import parse_deck

Usage = dict[str, list[dict[str, Any]]]


def used_in(decks: Iterable[dict[str, Any]], exclude: str = "") -> Usage:
    """Karte (`match_key`) -> `[{deck, name, list, copies}]` über alle Decks außer `exclude` (ID).

    `list` ist `main` oder `side`. Proxys belegen kein Exemplar, unlesbare Decks zählen nicht.
    """
    usage: Usage = {}
    for deck in decks:
        if deck.get("id") == exclude:
            continue
        for kind, text in (("main", deck.get("text")), ("side", deck.get("sideboard"))):
            if not text:
                continue
            try:
                cards = parse_deck(text, include_proxies=False)
            except MtgUtilsError:
                continue
            for key, copies in cards.counts.items():
                if copies:
                    usage.setdefault(key, []).append(
                        {"deck": deck.get("id"), "name": deck.get("name"), "list": kind, "copies": copies})
    return usage
