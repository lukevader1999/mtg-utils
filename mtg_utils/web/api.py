"""Deck-Auswertung als JSON für die Web-Oberfläche (ohne HTTP)."""

import re
from collections.abc import Iterable
from typing import Any

from .. import edhrec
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
from .lookup import Fetch

_LINE = re.compile(r"^(?:(\d+)\s*x?\s+)?(.+?)\s*$", re.IGNORECASE)
_PRINTING = re.compile(r"\s+\([A-Za-z0-9]{2,6}\)(?:\s+\S+)*(?:\s+\*\w\*)?$")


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
    return assemble(deck, lookup(deck.names.values()), index, colors)


def card_json(card: Card) -> dict[str, Any]:
    images = {"small": card.image_small, "normal": card.image_normal}
    back = {"small": card.image_back_small, "normal": card.image_back_normal}
    return {
        "name": card.name,
        "scryfall_uri": card.url,
        "type_line": card.type_line,
        "mana_cost": card.mana_cost,
        "cmc": card.cmc,
        "edhrec_rank": card.edhrec_rank or None,
        "images": images if images["normal"] else None,
        "images_back": back if back["normal"] else None,
    }


def card_info(card: Card, index: TagIndex) -> dict[str, Any]:
    """Eine beliebige Karte mit ihren Tags (direkt und über Eltern-Tags)."""
    own = index.tags_of(card.oracle_id) if card.oracle_id else frozenset()
    everything = index.tags_of(card.oracle_id, include_ancestors=True) if card.oracle_id else own

    def listed(tags: Iterable[Any]) -> list[dict[str, str]]:
        ordered = sorted(tags, key=lambda t: (t.label.casefold(), t.slug))
        return [{"slug": t.slug, "label": t.label} for t in ordered]

    return {**card_json(card), "direct": listed(own), "inherited": listed(everything - own)}


def assemble(
    deck: Collection, found: dict[str, Card], index: TagIndex, colors: str | None = None
) -> dict[str, Any]:
    stats = count_tags(deck, found, index)

    cards: list[dict[str, Any]] = []
    members: dict[tuple[str, str], list[dict[str, Any]]] = {}
    untagged: list[int] = []
    for key, amount in deck.counts.items():
        card = found.get(key) or found.get(match_key(deck.names.get(key, key)))
        if card is None or not card.oracle_id:
            continue
        number = len(cards)
        cards.append({"id": number, "copies": amount, **card_json(card)})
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


def _empty(colors: str, unknown: list[str]) -> dict[str, Any]:
    return {"total": 0, "tagged": 0, "colors": colors, "cards": [], "tags": [],
            "unknown": unknown, "untagged": []}


def build_candidates(
    owned: Collection, deck_text: str, index: TagIndex, lookup: Fetch, restrict: bool = True
) -> dict[str, Any]:
    """Karten der Sammlung, die nicht im Deck stehen, im selben Format wie `build`.

    Basic Lands zählen nicht. Mit `restrict` bleiben nur Karten in der Farbidentität des Decks.
    """
    deck = parse_deck(deck_text)
    deck_colors = build(deck_text, index, lookup)["colors"]
    rest = Collection()
    for key, amount in owned.counts.items():
        if key not in deck.counts:
            rest.add(owned.names[key], amount)
    found = lookup(rest.names.values())
    keep = Collection()
    for key, amount in rest.counts.items():
        card = found.get(key)
        if card is not None:
            if card.type_line.startswith("Basic"):
                continue
            if restrict and not set(card.color_identity) <= set(deck_colors):
                continue
        keep.add(rest.names[key], amount)
    unknown = sorted(n for k, n in keep.names.items() if k not in found)
    if not any(k in found for k in keep.counts):
        return _empty(deck_colors, unknown)
    return assemble(keep, found, index, deck_colors)


_TYPE_ORDER = ("land", "creature", "planeswalker", "battle", "instant", "sorcery", "artifact", "enchantment")


def type_group(type_line: str) -> str:
    """Hauptart einer Karte (Vorderseite) als EDHREC-Gruppe, `other` sonst."""
    front = type_line.split(" // ")[0].split(" — ")[0].lower().split()
    return next((t for t in _TYPE_ORDER if t in front), edhrec.OTHER)


def build_edhrec(
    page: edhrec.Page, deck: Collection, owned: Collection | None, index: TagIndex, lookup: Fetch
) -> dict[str, Any]:
    """EDHREC-Karten eines Commanders im Format von `build`, mit Lift, Gruppe und Besitzstatus."""
    wanted = Collection()
    for card in page.cards:
        wanted.add(card.name, 1)
    data = assemble(wanted, lookup(wanted.names.values()), index)
    by_key = {match_key(c.name): c for c in page.cards}
    for card in data["cards"]:
        info = by_key[match_key(card["name"])]
        card.update(
            group=info.group or type_group(card["type_line"]),
            lift=round(info.lift, 2),
            synergy=round(info.synergy, 4),
            inclusion=round(info.inclusion, 4),
            num_decks=info.num_decks,
            in_deck=match_key(card["name"]) in deck.counts,
            owned=None if owned is None else owned.amount(card["name"]),
        )
    return data
