"""Deck-Auswertung als JSON für die Web-Oberfläche (ohne HTTP)."""

import re
import threading
from collections.abc import Callable, Iterable
from typing import Any

from .. import cards as card_search
from ..cards import Card
from ..collection import config as collection_config
from ..collection import moxfield
from ..collection.models import Collection
from ..deck import config as deck_config
from ..deck.count import count_tags
from ..errors import MtgUtilsError
from ..names import match_key
from ..tags.index import TagIndex
from . import config

Fetch = Callable[[Iterable[str]], dict[str, Card]]

_LINE = re.compile(r"^(?:(\d+)\s*x?\s+)?(.+?)\s*$", re.IGNORECASE)
_PRINTING = re.compile(r"\s+\([A-Za-z0-9]{2,6}\)(?:\s+\S+)*(?:\s+\*\w\*)?$")


class CardLookup:
    """Scryfall-Abfrage mit Zwischenspeicher im Speicher: gleiche Karten nur einmal."""

    def __init__(self, fetch: Fetch = card_search.fetch) -> None:
        self._fetch = fetch
        self._known: dict[str, Card] = {}
        self._lock = threading.Lock()

    def __call__(self, names: Iterable[str]) -> dict[str, Card]:
        names = list(names)
        with self._lock:
            missing = [n for n in names if match_key(n) not in self._known]
            if missing:
                self._known.update(self._fetch(missing))
            return {k: c for n in names if (k := match_key(n)) in self._known for c in [self._known[k]]}


def parse_deck(text: str) -> Collection:
    """Moxfield-CSV (Kopfzeile `Count,Name`) oder einfache Textliste."""
    first = next((line for line in text.splitlines() if line.strip()), "")
    if collection_config.MOXFIELD_COUNT in first and collection_config.MOXFIELD_NAME in first:
        return moxfield.parse(text, include_proxies=True)
    deck = Collection()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(config.LIST_IGNORED_PREFIXES):
            continue
        match = _LINE.match(_PRINTING.sub("", line))
        if match:
            deck.add(match.group(2), int(match.group(1) or 1))
    return deck


def build(text: str, index: TagIndex, lookup: Fetch, colors: str | None = None) -> dict[str, Any]:
    """Alles, was der Browser zum Filtern braucht, in einer Antwort."""
    deck = parse_deck(text)
    if not deck.counts:
        raise MtgUtilsError("Das Deck enthält keine Karten.")
    if len(deck.counts) > config.MAX_CARDS:
        raise MtgUtilsError(f"Zu viele Karten (höchstens {config.MAX_CARDS}).")
    found = lookup(deck.names.values())
    stats = count_tags(deck, found, index)

    cards: list[dict[str, Any]] = []
    members: dict[tuple[str, str], list[dict[str, Any]]] = {}
    untagged: list[int] = []
    for key, amount in deck.counts.items():
        card = found.get(key) or found.get(match_key(deck.names.get(key, key)))
        if card is None or not card.oracle_id:
            continue
        number = len(cards)
        images = {"small": card.image_small, "normal": card.image_normal}
        back = {"small": card.image_back_small, "normal": card.image_back_normal}
        cards.append(
            {
                "id": number,
                "name": card.name,
                "copies": amount,
                "scryfall_uri": card.url,
                "type_line": card.type_line,
                "mana_cost": card.mana_cost,
                "cmc": card.cmc,
                "images": images if images["normal"] else None,
                "images_back": back if back["normal"] else None,
            }
        )
        own = index.tags_of(card.oracle_id)
        if not own:
            untagged.append(number)
        for tag in index.tags_of(card.oracle_id, include_ancestors=True):
            kind = "direct" if tag in own else "inherited"
            members.setdefault((kind, tag.id), []).append({"id": number, "direct": tag in own})

    colors = stats.colors if colors is None else "".join(c for c in "WUBRG" if c in colors.upper())
    tags: list[dict[str, Any]] = []
    for kind, ranked in (("direct", stats.direct), ("inherited", stats.inherited)):
        for item in ranked:
            tag = item.tag
            tags.append(
                {
                    "slug": tag.slug,
                    "label": tag.label,
                    "kind": kind,
                    "count": item.cards,
                    "share": round(item.cards / stats.total, 4),
                    "search_uri": deck_config.TAG_URL_TEMPLATE.format(
                        slug=tag.slug, colors=colors.lower() or deck_config.COLORLESS
                    ),
                    "cards": members.get((kind, tag.id), []),
                }
            )
    return {
        "total": stats.total,
        "tagged": stats.tagged,
        "colors": colors,
        "cards": cards,
        "tags": tags,
        "unknown": stats.unknown,
        "untagged": untagged,
    }
