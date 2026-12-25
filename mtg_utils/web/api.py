"""Deck-Auswertung als JSON für die Web-Oberfläche (ohne HTTP)."""

from collections.abc import Callable, Iterable
from urllib.parse import quote
from typing import Any

from .. import edhrec, lands as land_catalog, treatments
from ..cards import Card
from ..collection import moxfield
from ..collection.models import Collection
from ..deck import config as deck_config
from ..deck.count import count_tags
from ..deck.text import FOIL_MARK, LINE, PRINTING, PRINTING_PARTS, is_moxfield_csv, parse_deck
from ..deck.usage import Usage
from ..errors import MtgUtilsError
from ..names import match_key
from ..prices import pricing
from ..prices.catalog import Catalog
from ..prices.models import PriceGuide
from ..sets import Print, SetInfo
from ..tags.index import TagIndex
from . import config
from .lookup import Fetch

PrintKey = tuple[str, str]
PrintFetch = Callable[[list[PrintKey]], dict[PrintKey, dict[str, Any]]]
OwnFetch = Callable[[Iterable[str]], dict[str, dict[str, Any]]]
"""Namen -> eigener Druck je Karte (`own_prints.OwnPrints`)."""


def deck_printings(text: str) -> dict[str, tuple[str, str, bool]]:
    """`(Set, Sammlernummer, Foil)` je Karte (`match_key`), soweit das Deck den Druck nennt.

    Textliste: `3x Wrath (C21) 263 *F*` (`*F*` Foil, `*E*` Etched); Moxfield-CSV: Spalten `Edition`,
    `Collector Number` und `Foil`. Steht dieselbe Karte in mehreren Drucken im Deck, gilt der erste.
    """
    found: dict[str, tuple[str, str, bool]] = {}
    if is_moxfield_csv(text):
        for row in moxfield.parse_rows(text, include_proxies=True):
            if row.set and row.number:
                found.setdefault(match_key(row.name), (row.set, row.number.strip().lower(), bool(row.finish)))
        return found
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(deck_config.LIST_IGNORED_PREFIXES):
            continue
        printing = PRINTING_PARTS.search(line)
        match = LINE.match(PRINTING.sub("", line))
        if printing and printing.group(2) and match:
            found.setdefault(match_key(match.group(2)), (
                printing.group(1).lower(), printing.group(2).lower(), bool(FOIL_MARK.search(line))))
    return found


def shown_prints(
    text: str, deck: Collection, print_lookup: PrintFetch | None, own: OwnFetch | None,
) -> dict[str, dict[str, Any]]:
    """Druck je Karte eines Decks: der im Deck genannte, sonst der eigene; fehlt beides, gilt der Standarddruck."""
    named = deck_printings(text)
    result = own(n for k, n in deck.names.items() if k not in named) if own else {}
    return {**result, **printing_cards(text, print_lookup)}


def printing_cards(text: str, print_lookup: PrintFetch | None) -> dict[str, dict[str, Any]]:
    """Karten der im Deck genannten Drucke, je Karte (`match_key`), mit `foil`; leer, wenn nichts zu holen ist.

    Ein Fehler bei Scryfall lässt die Bilder des Standarddrucks stehen, er bricht das Deck nicht ab.
    """
    wanted = deck_printings(text)
    if not wanted or print_lookup is None:
        return {}
    try:
        got = print_lookup(list(dict.fromkeys((s, n) for s, n, _ in wanted.values())))
    except MtgUtilsError:
        return {}
    return {key: {**got[(s, n)], "foil": foil} for key, (s, n, foil) in wanted.items() if (s, n) in got}


def build(
    text: str, index: TagIndex, lookup: Fetch, colors: str | None = None,
    prices: tuple[Catalog, PriceGuide] | None = None, print_lookup: PrintFetch | None = None,
    own: OwnFetch | None = None,
) -> dict[str, Any]:
    """Alles, was der Browser zum Filtern braucht, in einer Antwort (mit `prices`: Preis je Karte).

    Mit `print_lookup` zeigen die Bilder den Druck, den das Deck nennt, mit `own` sonst den eigenen (`shown_prints`).
    """
    deck = parse_deck(text)
    if not deck.counts:
        raise MtgUtilsError("Das Deck enthält keine Karten.")
    if len(deck.counts) > config.MAX_CARDS:
        raise MtgUtilsError(f"Zu viele Karten (höchstens {config.MAX_CARDS}).")
    return assemble(deck, lookup(deck.names.values()), index, colors, prices,
                    shown_prints(text, deck, print_lookup, own))


def card_json(card: Card) -> dict[str, Any]:
    images = {"small": card.image_small, "normal": card.image_normal}
    back = {"small": card.image_back_small, "normal": card.image_back_normal}
    return {
        "name": card.name,
        "scryfall_uri": card.url,
        "type_line": card.type_line,
        "mana_cost": card.mana_cost,
        "cmc": card.cmc,
        "color_identity": card.color_identity,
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


def printed_entry(
    entry: dict[str, Any], printed: dict[str, Any] | None, prices: tuple[Catalog, PriceGuide] | None = None,
) -> dict[str, Any]:
    """Bilder und Preis des Drucks (aus dem Deck oder der eigene) statt der Standardwerte (ohne Druck bleibt `entry` unverändert).

    Der Preis ist der Cardmarket-Trend genau dieses Drucks, bei Foil der Foil-Trend (`null`, wenn es dafür
    keinen gibt). Kennt der Druck keine `cardmarket_id`, bleibt der günstigste Preis über alle Drucke.
    """
    if not printed:
        return entry
    if printed.get("images"):
        entry["images"], entry["images_back"] = printed["images"], printed.get("images_back")
    if printed.get("scryfall_uri"):
        entry["scryfall_uri"] = printed["scryfall_uri"]
    if printed.get("set"):
        entry["print"] = {"set": printed["set"], "number": printed.get("number", ""), "own": bool(printed.get("own"))}
    if printed.get("foil"):
        entry["foil"] = True
    if prices and printed.get("cardmarket_id"):
        product = prices[1].prices.get(int(printed["cardmarket_id"]))
        if product is not None:
            entry["price"] = _money(product.trend_foil if printed.get("foil") else product.trend)
        else:
            entry["price"] = None
    return entry


def assemble(
    deck: Collection, found: dict[str, Card], index: TagIndex, colors: str | None = None,
    prices: tuple[Catalog, PriceGuide] | None = None,
    printings: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """`printings`: Karte (`match_key`) -> Druck aus `browse.PrintLookup`; seine Bilder ersetzen die Standardbilder."""
    stats = count_tags(deck, found, index)

    cards: list[dict[str, Any]] = []
    members: dict[tuple[str, str], list[dict[str, Any]]] = {}
    untagged: list[int] = []
    for key, amount in deck.counts.items():
        card = found.get(key) or found.get(match_key(deck.names.get(key, key)))
        if card is None or not card.oracle_id:
            continue
        number = len(cards)
        entry = {"id": number, "copies": amount, **card_json(card), "oracle_text": card.oracle_text,
                 "price": _cheapest(card.name, *prices) if prices else None}
        cards.append(printed_entry(entry, (printings or {}).get(key), prices))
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


def empty(colors: str, unknown: list[str]) -> dict[str, Any]:
    return {"total": 0, "tagged": 0, "colors": colors, "cards": [], "tags": [],
            "unknown": unknown, "untagged": []}


def build_candidates(
    owned: Collection, deck_text: str, index: TagIndex, lookup: Fetch, restrict: bool = True,
    prices: tuple[Catalog, PriceGuide] | None = None, with_deck: bool = False, colors: str | None = None,
    own: OwnFetch | None = None,
) -> dict[str, Any]:
    """Karten der Sammlung, die nicht im Deck stehen, im selben Format wie `build`.

    Basic Lands zählen nicht. Mit `restrict` bleiben nur Karten in der Farbidentität `colors`
    (Standard: Farben des Decks). Mit `with_deck` bleiben auch die Karten, die im Deck stehen.
    Mit `prices` trägt jede Karte ihren kleinsten Cardmarket-Trend (`price`).
    """
    deck = parse_deck(deck_text)
    deck_colors = build(deck_text, index, lookup)["colors"] if colors is None else colors
    rest = Collection()
    for key, amount in owned.counts.items():
        if with_deck or key not in deck.counts:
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
        return empty(deck_colors, unknown)
    return assemble(keep, found, index, deck_colors, prices, own(keep.names.values()) if own else None)


def annotate(
    data: dict[str, Any], owned: Collection | None, usage: Usage, prints: Callable[[str], list[dict[str, Any]]],
) -> dict[str, Any]:
    """Besitz (`owned`, `None` = unbekannt), eigene Drucke (`owned_prints`) und Belegung durch andere Decks (`used_in`) je Karte eintragen.

    Basic Lands werden nicht auf Belegung geprüft.
    """
    for card in data["cards"]:
        basic = card["type_line"].startswith("Basic")
        card["owned"] = None if owned is None else owned.amount(card["name"])
        card["owned_prints"] = prints(card["name"])
        card["used_in"] = [] if basic else usage.get(match_key(card["name"]), [])
    return data


_TYPE_ORDER = ("land", "creature", "planeswalker", "battle", "instant", "sorcery", "artifact", "enchantment")


def type_group(type_line: str) -> str:
    """Hauptart einer Karte (Vorderseite) als EDHREC-Gruppe, `other` sonst."""
    front = type_line.split(" // ")[0].split(" — ")[0].lower().split()
    return next((t for t in _TYPE_ORDER if t in front), edhrec.OTHER)


def build_edhrec(
    page: edhrec.Page, deck: Collection, owned: Collection | None, index: TagIndex, lookup: Fetch,
    precon: Iterable[str] = (),
    prices: tuple[Catalog, PriceGuide] | None = None, own: OwnFetch | None = None,
) -> dict[str, Any]:
    """EDHREC-Karten eines Commanders im Format von `build`, mit Lift, Gruppe, Besitzstatus und Preis.

    `price` ist der Trend des eigenen Drucks (`own`), sonst der kleinste aller Drucke (`null` ohne Preis).
    """
    wanted = Collection()
    for card in page.cards:
        wanted.add(card.name, 1)
    data = assemble(wanted, lookup(wanted.names.values()), index, None, prices, own(wanted.names.values()) if own else None)
    by_key = {match_key(c.name): c for c in page.cards}
    in_precon = {match_key(name) for name in precon}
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
            in_precon=match_key(card["name"]) in in_precon,
        )
    return data


def _cheapest(name: str, catalog: Catalog, guide: PriceGuide) -> float | None:
    match = catalog.find(name)
    found = [guide.prices[i] for i in match.product_ids if i in guide.prices] if match else []
    return pricing.minimum(p.trend for p in found)


def _money(value: object) -> float | None:
    """Gültiger Preis; fehlend, null und <= 0 zählen nicht (Cardmarket-Price-Guide)."""
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
    return float(value) if ok else None  # type: ignore[arg-type]


def _prices(card: Print, guide: PriceGuide) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """(Preis der Hauptausführung, Foil-Preis zusätzlich). Foil-only: Foil ist die Hauptausführung."""
    entry = guide.prices.get(card.cardmarket_id)
    if entry is None:
        return None, None
    plain = {"low": _money(entry.low), "trend": _money(entry.trend), "foil": False}
    foil = {"low": _money(entry.low_foil), "trend": _money(entry.trend_foil), "foil": True}
    has_foil, has_plain = "foil" in card.finishes or "etched" in card.finishes, "nonfoil" in card.finishes
    if has_foil and not has_plain:
        return foil, None
    return plain, foil if has_foil else None


def build_treatments(
    info: SetInfo | None,
    code: str,
    fetched: float,
    prints: list[Print],
    guide: PriceGuide,
    owned_prints: dict[tuple[str, str], int] | None = None,
    owned_names: Collection | None = None,
) -> dict[str, Any]:
    """Drucke eines Sets mit Treatments und Cardmarket-Preisen, im Format von `build` (`cards`).

    Mit `owned_*` steht je Karte dabei, wie oft genau dieser Druck (`print`) und die Karte in
    irgendeinem Druck (`any`) in der Sammlung liegt.
    """
    cards: list[dict[str, Any]] = []
    for number, card in enumerate(prints):
        images = {"small": card.image_small, "normal": card.image_normal}
        back = {"small": card.image_back_small, "normal": card.image_back_normal}
        price, foil = _prices(card, guide)
        entry: dict[str, Any] = {
            "id": number,
            "copies": 1,
            "name": card.name,
            "scryfall_uri": card.url,
            "cardmarket_uri": config.CARDMARKET_PRODUCT_URL.format(id=card.cardmarket_id) if card.cardmarket_id else None,
            "type_line": card.type_line,
            "mana_cost": card.mana_cost,
            "cmc": card.cmc,
            "edhrec_rank": None,
            "images": images if images["normal"] else None,
            "images_back": back if back["normal"] else None,
            "number": card.number,
            "rarity": card.rarity,
            "treatments": list(treatments.keys_of(card)),
            "finishes": list(card.finishes),
            "price": price,
            "price_foil": foil,
        }
        if owned_prints is not None and owned_names is not None:
            entry["owned"] = {
                "print": owned_prints.get((card.set, moxfield.print_number(card.number)), 0),
                "any": owned_names.amount(card.name),
            }
        cards.append(entry)
    return {
        "set": {"code": code, "name": info.name if info else code.upper(),
                "released": info.released if info else ""},
        "fetched": fetched,
        "price_date": guide.created.isoformat(),
        "owned_known": owned_prints is not None,
        "treatments": treatments.overview(prints),
        "cards": cards,
    }


def _cardmarket(land: land_catalog.LandCard) -> str:
    if land.cardmarket_id:
        return config.CARDMARKET_PRODUCT_URL.format(id=land.cardmarket_id)
    return config.CARDMARKET_SEARCH_URL.format(name=quote(land.card.name.split(" // ")[0]))


def build_lands(
    catalog: list[land_catalog.LandCard], prices: tuple[Catalog, PriceGuide] | None = None,
    deck: dict[str, Any] | None = None, own: OwnFetch | None = None,
) -> dict[str, Any]:
    """Landkatalog (alle Familien, je Karte einmal, mit Preis) und optional die Auswertung eines Decks.

    Mit `own` zeigen Bilder den eigenen Druck. Der Preis bleibt der günstigste, weil Budget und Familien danach vergleichen.
    """
    prints = own(land.card.name for land in catalog) if own else {}
    cards = [printed_entry({
        **card_json(land.card),
        "family": land.family,
        "colors": land.colors,
        "legal": None if land.legal is None else list(land.legal),
        "price": _cheapest(land.card.name, *prices) if prices else None,
        "cardmarket_uri": _cardmarket(land),
    }, prints.get(match_key(land.card.name))) for land in catalog if land.family in land_catalog.FAMILY_BY_KEY]
    return {
        "formats": [{"key": k, "label": v} for k, v in land_catalog.FORMATS],
        "families": [{"key": f.key, "label": f.label, "condition": f.condition, "size": f.size}
                     for f in land_catalog.FAMILIES],
        "legality_known": any(land.legal is not None for land in catalog if land.family in land_catalog.FAMILY_BY_KEY),
        "prices_known": prices is not None,
        "cards": cards,
        "deck": deck,
    }


def lands_of_deck(
    deck: Collection, found: dict[str, Card], catalog: list[land_catalog.LandCard],
    colors: str, colors_source: str, printings: dict[str, dict[str, Any]] | None = None,
    index: TagIndex | None = None, prices: tuple[Catalog, PriceGuide] | None = None,
) -> dict[str, Any]:
    """Länder des Decks: Familie und Farben (soweit im Katalog), Landanzahl und Manaquellen je Farbe.

    Fetchlands zählen nicht als Quelle, sie erzeugen selbst kein Mana. Mit `index` stammen die
    Überblicks-Kategorien (`fixing`, `utility`, `fetch`) aus den Scryfall-Tags (`lands.categories`).
    Mit `prices` trägt jedes Land (auch Basics und Länder ohne Familie) seinen kleinsten Cardmarket-Trend (`price`).
    """
    known = {match_key(land.card.name): land for land in catalog}
    sources = dict.fromkeys(land_catalog.WUBRG, 0)
    lands = 0
    listed: list[dict[str, Any]] = []
    every: list[dict[str, Any]] = []
    for key, amount in deck.counts.items():
        name = deck.names.get(key, key)
        card = found.get(key) or found.get(match_key(name))
        land = known.get(match_key(name))
        if land is None and (card is None or type_group(card.type_line) != "land"):
            continue
        lands += amount
        produced = land.produced if land else card.color_identity  # type: ignore[union-attr]
        if colors:  # Farben außerhalb des Decks sind keine Quellen (Command Tower, Mana Confluence …)
            produced = "".join(c for c in produced if c in colors)
        for color in produced:
            if color in sources:
                sources[color] += amount
        kind = land.family if land else "basic" if card and card.type_line.startswith("Basic") else land_catalog.OTHER
        shown = land.card if land else card
        slugs = frozenset(t.slug for t in index.tags_of(shown.oracle_id, include_ancestors=True)) \
            if index and shown and shown.oracle_id else None
        every.append(printed_entry({**(card_json(shown) if shown else {"name": name}), "copies": amount, "kind": kind,
                               "produced": "".join(c for c in produced if c in sources),
                               "reach": land.colors if land and land.family == "fetch" else "",
                               "price": _cheapest(shown.name if shown else name, *prices) if prices else None,
                               **land_catalog.categories(kind, "".join(c for c in produced if c in sources), slugs)},
                              (printings or {}).get(key), prices))
        if land is not None and land.family != land_catalog.OTHER:
            listed.append({"name": land.card.name, "copies": amount, "family": land.family, "colors": land.colors})
    listed.sort(key=lambda c: (c["family"], c["colors"], c["name"]))
    return {"colors": colors, "colors_source": colors_source, "lands": lands, "sources": sources, "cards": listed,
            "lands_all": every}
