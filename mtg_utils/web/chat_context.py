"""Deck-Kontext für den KI-Chat als Text: alles, was die Oberfläche selbst über das Deck weiß."""

import re
from collections.abc import Iterable
from fnmatch import fnmatchcase
from typing import Any

from ..cards import Card
from ..names import match_key

MAX_COLLECTION_NAMES = 300
MAX_VIEW_FIELD = 200

TABS = {
    "deck": "Tags (Karten des Decks nach Tag)", "collection": "Tags (Sammlung ohne Deck)",
    "alltag": "Tags (alle Karten eines Tags)", "cards": "Sammlung durchsuchen", "tag": "Sammlung durchsuchen (Tag)",
    "overview": "Deck-Analyse", "edhrec": "EDHREC-Tipps", "treatments": "Treatments", "lands": "Land-Base",
    "build": "Deckbau",
}


def _word(word: str, text: str) -> bool:
    return re.search(r"\b" + re.escape(word) + r"\b", text, re.IGNORECASE) is not None


def _faces(type_line: str) -> list[str]:
    return [face.split(" — ")[0] for face in type_line.split(" // ")]


def _hidden(slug: str, patterns: Iterable[str]) -> bool:
    return any(fnmatchcase(slug, p) for p in patterns)


def clean_view(value: Any) -> dict[str, Any]:
    """Was der Nutzer gerade sieht, aus dem Browser; nur kurze Texte."""
    if not isinstance(value, dict):
        return {}
    def text(key: str) -> str:
        item = value.get(key)
        return item.strip()[:MAX_VIEW_FIELD] if isinstance(item, str) else ""
    opened = value.get("open")
    return {
        "tab": text("tab"), "tag": text("tag"), "query": text("query"),
        "open": [o.strip()[:MAX_VIEW_FIELD] for o in opened[:20] if isinstance(o, str)] if isinstance(opened, list) else [],
    }


def _card_lines(data: dict[str, Any], found: dict[str, Card], hidden_tags: list[str], in_deck: set[str] | None = None) -> list[str]:
    """Eine Zeile je Karte (Anzahl Name | Manakosten | Typ | Preis | Tags | Regeltext); `in_deck`: Namen (`match_key`) fürs Sideboard."""
    tags_of: dict[int, list[str]] = {}
    for tag in data["tags"]:
        if tag["kind"] == "direct" and not _hidden(tag["slug"], hidden_tags):
            for item in tag["cards"]:
                tags_of.setdefault(item["id"], []).append(tag["slug"])
    lines = []
    for c in sorted(data["cards"], key=lambda c: (c["type_line"].startswith("Land"), c["cmc"], c["name"])):
        card = found.get(match_key(c["name"]))
        price = f"{c['price']:.2f} €" if c.get("price") else "-"
        mark = " [auch im Deck]" if in_deck is not None and match_key(c["name"]) in in_deck else ""
        lines.append(
            f"{c['copies']} {c['name']}{mark} | {c['mana_cost'] or '-'} | {c['type_line']} | {price} | "
            f"{', '.join(tags_of.get(c['id'], [])) or '-'} | {(card.oracle_text if card else '').replace(chr(10), ' / ') or '-'}")
    return lines


def deck_context(
    deck: dict[str, Any], data: dict[str, Any], found: dict[str, Card], categories: list[dict[str, Any]],
    hidden_tags: Iterable[str], view: dict[str, Any], commander: Card | None = None,
    collection: list[dict[str, Any]] | None = None, sideboard: tuple[dict[str, Any], dict[str, Card]] | None = None,
) -> str:
    """`data`: Ergebnis von `api.build`; `collection`: Karten der Sammlung außerhalb des Decks (`api.assemble`-Karten);
    `sideboard`: (`api.build`-Ergebnis, Karten) der Sideboard-Liste des Decks."""
    cards = data["cards"]
    hidden_tags = list(hidden_tags)

    total = data["total"]
    lines = [f"Deck „{deck['name']}“: {total} Karten, Farben {data['colors'] or 'farblos'}."]
    if deck.get("commander"):
        text = f"Commander: {deck['commander']}"
        if commander is not None:
            text += f" ({commander.type_line}; {commander.mana_cost}; Farbidentität {commander.color_identity or 'farblos'}) — {commander.oracle_text}"
        lines.append(text)
    priced = [c for c in cards if c.get("price")]
    if priced:
        lines.append(f"Geschätzter Wert (günstigste Cardmarket-Trendpreise): {sum(c['price'] * c['copies'] for c in priced):.0f} €")

    spells = [c for c in cards if not any(_word("Land", f) for f in _faces(c["type_line"])[:1])]
    curve: dict[int, int] = {}
    for c in spells:
        curve[min(7, int(c["cmc"]))] = curve.get(min(7, int(c["cmc"])), 0) + c["copies"]
    count = sum(c["copies"] for c in spells)
    if count:
        average = sum(c["cmc"] * c["copies"] for c in spells) / count
        lines.append(
            f"Manakurve (ohne Länder, 7 = 7+): " + ", ".join(f"{k}: {curve[k]}" for k in sorted(curve))
            + f"; Ø {average:.2f}; Länder {total - count}.")

    lines.append("\nKategorien (Anzahl Karten):")
    for cat in categories:
        slugs, ids = set(cat.get("tags") or []), set()
        for tag in data["tags"]:
            if tag["slug"] in slugs:
                ids.update(item["id"] for item in tag["cards"])
        if cat.get("type"):
            ids.update(c["id"] for c in cards if any(_word(cat["type"], f) for f in _faces(c["type_line"])))
        lines.append(f"- {cat['name']}: {sum(cards[i]['copies'] for i in ids)}")

    lines.append("\nKarten (Anzahl Name | Manakosten | Typ | Preis | Scryfall-Tags | Regeltext):")
    lines.extend(_card_lines(data, found, hidden_tags))
    if data.get("unknown"):
        lines.append(f"\nNicht gefunden bei Scryfall: {', '.join(data['unknown'])}")

    if sideboard is not None:
        side, side_found = sideboard
        lines.append(
            f"\nSideboard ({side['total']} Karten; Karten, die mal im Deck waren oder noch hinein sollen; zählt nicht zu den "
            f"{total} Karten des Decks). Spalten wie oben:")
        lines.extend(_card_lines(side, side_found, hidden_tags, {match_key(c["name"]) for c in cards}))
        if side.get("unknown"):
            lines.append(f"Im Sideboard nicht gefunden bei Scryfall: {', '.join(side['unknown'])}")

    if collection is not None:
        names = sorted(collection, key=lambda c: c.get("edhrec_rank") or 10**9)[:MAX_COLLECTION_NAMES]
        lines.append(
            f"\nSammlung des Nutzers (Karten in der Farbidentität, die nicht im Deck sind; {len(names)} von {len(collection)}, "
            "nach EDHREC-Beliebtheit):")
        lines.extend(f"- {c['name']} | {c['type_line']}" for c in names)

    shown = TABS.get(view.get("tab", ""), "")
    if shown:
        lines.append(f"\nDer Nutzer sieht gerade den Reiter „{shown}“.")
        if view.get("open"):
            lines.append("Geöffnete Tags: " + ", ".join(view["open"]))
        if view.get("tag"):
            lines.append(f"Betrachteter Tag: {view['tag']}")
        if view.get("query"):
            lines.append(f"Suche in der Deck-Analyse: {view['query']}")
    return "\n".join(lines)
