"""Unterbefehle, Argumente, Ausgabe."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from . import cache, files, links
from . import cards as card_search
from .collection import config as collection_config
from .collection import moxfield
from .collection import textlist
from .collection.models import Collection
from .deck import config as deck_config
from .deck import count as deck_count
from .deck import note as deck_note
from .edhrec import EdhrecStore
from .precons import PreconStore
from .web.browse import PrintLookup, fetch_oracles
from .errors import MtgUtilsError
from .markdown import frontmatter_value
from .names import match_key
from .missing import compare as missing_compare
from .missing import config as missing_config
from .missing import note as missing_note
from .missing import search as missing_search
from .prices import config as prices_config
from .prices import pricing, table
from .prices.catalog import Catalog, parse_catalog, parse_price_guide
from .prices.models import PriceGuide
from .prices.models import Stats as PriceStats
from .tags import bulk as tags_bulk
from .web.app import App as WebApp
from .web.lookup import CardLookup
from .sets import SetStore
from .web.source import CollectionSource, PriceSource
from .web.store import Store
from .web import config as web_config
from .web.server import WebServer
from .wants import config as wants_config
from .wants import note as wants_note
from .wants import parser as wants_parser


def load_catalog(refresh: bool) -> Catalog:
    return cache.load(
        prices_config.CATALOG_URL, prices_config.CATALOG_FILE, parse_catalog, refresh
    )


def load_data(refresh: bool) -> tuple[Catalog, PriceGuide]:
    catalog = load_catalog(refresh)
    guide = cache.load(
        prices_config.PRICE_GUIDE_URL,
        prices_config.PRICE_GUIDE_FILE,
        parse_price_guide,
        refresh,
    )
    return catalog, guide


def _apply(path: Path, original: bytes | None, old: str, new: str, dry_run: bool) -> None:
    if dry_run:
        print(files.diff(old, new, path.name) or "Keine Änderungen.")
    elif new != old:
        files.write(path, original, new.encode("utf-8"))


def _add_prices(
    text: str,
    catalog: Catalog,
    guide: PriceGuide,
    remarks: bool = False,
    sort: bool = False,
) -> tuple[str, PriceStats]:
    return table.transform(
        text, lambda name: pricing.lookup(name, catalog, guide),
        guide.created,
        remarks,
        sort,
    )


def _print_prices(stats: PriceStats) -> None:
    print(f"Tabellen: {stats.tables}, gefundene Karten: {stats.found}")
    if stats.not_found:
        print(f"Ohne Preis, nicht gefunden: {', '.join(stats.not_found)}")


def _print_total(total: str | None) -> None:
    if total:
        print(f"Trend-Summe: {total}")


def _add_links(text: str, catalog: Catalog) -> tuple[str, list[str], list[str]]:
    """Text mit Scryfall-Links, verlinkte und bei Scryfall unbekannte Namen."""
    found: dict[str, str] = {}

    def collect(name: str) -> None:
        plain = name.replace("’", "'")
        # Nur Namen aus dem Katalog gehen an Scryfall, sonstiger Text bleibt lokal.
        if catalog.find(plain):
            found[name] = plain

    links.transform(text, collect)
    cards = card_search.fetch(found.values()) if found else {}
    linked: list[str] = []

    def replace(name: str) -> str | None:
        card = cards.get(match_key(found[name])) if name in found else None
        if card is None:
            return None
        linked.append(name)
        return links.link(name, card.url)

    new = links.transform(text, replace)
    unknown = [n for n, plain in found.items() if match_key(plain) not in cards]
    return new, linked, unknown


def _print_links(linked: list[str], unknown: list[str]) -> None:
    print(f"Neu verlinkt: {len(linked)}")
    if unknown:
        print(f"Ohne Link, nicht gefunden: {', '.join(unknown)}")


def run_links(args: argparse.Namespace) -> None:
    path = args.note.resolve()
    original, text = files.read_text(path)
    new, linked, unknown = _add_links(text, load_catalog(args.refresh))
    _apply(path, original, text, new, args.dry_run)
    _print_links(linked, unknown)


def run_prices(args: argparse.Namespace) -> None:
    path = args.note.resolve()
    original, text = files.read_text(path)
    catalog, guide = load_data(args.refresh)
    new, link_result = text, None
    if not args.no_links:
        new, *link_result = _add_links(new, catalog)
    new, stats = _add_prices(new, catalog, guide, remarks=True, sort=not args.no_sort)
    # Eine vorhandene Trend-Summe der Wishlist bleibt so aktuell.
    new, total = wants_note.set_total(new, add=False)
    _apply(path, original, text, new, args.dry_run)
    _print_prices(stats)
    if link_result:
        _print_links(*link_result)
    _print_total(total)


def _wishlist_page(option: Path | None, note: Path, text: str) -> Path:
    """`--page`, sonst der Pfad aus dem Frontmatter (relativ zum Ordner der Notiz)."""
    if option:
        return option
    value = frontmatter_value(text, wants_config.PAGE_PROPERTY)
    if not value:
        raise MtgUtilsError(
            f"Kein Pfad zur Wishlist-Seite. Im Frontmatter der Notiz "
            f"'{wants_config.PAGE_PROPERTY}: <Pfad>' eintragen oder --page angeben."
        )
    return note.parent / Path(value).expanduser()


def run_wants(args: argparse.Namespace) -> None:
    path = args.note.resolve()
    original, text = files.read_text(path) if path.exists() else (None, "")
    _, html = files.read_text(_wishlist_page(args.page, path, text), "Wishlist-Seite")
    wishlist = wants_parser.parse(html)
    cards = card_search.fetch(entry.name for entry in wishlist.entries)
    new, stats = wants_note.update(text, wishlist, cards)
    price_stats = None
    if not args.no_prices:
        new, price_stats = _add_prices(new, *load_data(args.refresh))
    new, total = wants_note.set_total(new)
    _apply(path, original, text, new, args.dry_run)
    print(
        f"Karten: {stats.cards}, neu: {len(stats.added)}, entfernt: {len(stats.removed)}"
    )
    if stats.removed:
        print(f"Entfernt: {', '.join(stats.removed)}")
    if stats.unknown:
        print(f"Nicht gefunden: {', '.join(stats.unknown)}")
    if price_stats:
        _print_prices(price_stats)
    _print_total(total)


def _collection_file(option: Path | None, note: Path, text: str) -> Path:
    """`--collection`, sonst Frontmatter, sonst der neueste CSV-Export in `data/`."""
    if option:
        return option
    value = frontmatter_value(text, missing_config.COLLECTION_PROPERTY)
    if value:
        return note.parent / Path(value).expanduser()
    exports = sorted(
        collection_config.DATA_DIR.glob("*.csv"), key=lambda p: p.stat().st_mtime
    )
    if not exports:
        raise MtgUtilsError(
            f"Keine Sammlung gefunden. CSV in '{collection_config.DATA_DIR}' ablegen, "
            f"im Frontmatter '{missing_config.COLLECTION_PROPERTY}: <Pfad>' eintragen "
            "oder --collection angeben."
        )
    return exports[-1]


def _load_collection(path: Path) -> Collection:
    _, text = files.read_text(path, "Sammlung")
    return moxfield.parse(text)


def run_missing(args: argparse.Namespace) -> None:
    path = args.note.resolve()
    original, text = files.read_text(path) if path.exists() else (None, "")
    if args.export:
        names = missing_note.marked_names(text)
        if not names:
            raise MtgUtilsError(
                f"Keine Karte markiert (Spalte '{missing_config.BUY_COLUMN}' ausfüllen)."
            )
        target = path.with_name(path.stem + missing_config.EXPORT_SUFFIX)
        content = "".join(f"1 {name}\n" for name in names)
        if args.dry_run:
            print(content, end="")
        else:
            old = target.read_bytes() if target.exists() else None
            files.write(target, old, content.encode("utf-8"))
        print(f"Wants-Liste: {len(names)} Karten -> {target.name}")
        return

    set_code = args.set or frontmatter_value(text, missing_config.SET_PROPERTY)
    if not set_code:
        raise MtgUtilsError(
            f"Kein Set. --set angeben oder im Frontmatter "
            f"'{missing_config.SET_PROPERTY}: <code>' eintragen."
        )
    collection = _load_collection(_collection_file(args.collection, path, text))
    rarities = tuple(r.strip().lower() for r in args.rarity.split(",") if r.strip())
    cards = missing_search.fetch_set(set_code, rarities)
    if not cards:
        raise MtgUtilsError(f"Keine Karten für Set '{set_code}' mit Seltenheit {args.rarity}.")
    missing = missing_compare.missing_cards(cards, collection)
    new, stats = missing_note.update(text, set_code, len(cards), missing)
    price_stats = None
    if not args.no_prices and missing:
        new, price_stats = _add_prices(new, *load_data(args.refresh))
        new = missing_note.sort_by_price(new)
    new, total = missing_note.set_total(new)
    _apply(path, original, text, new, args.dry_run)
    print(
        f"Set {set_code.lower()}: {stats.owned} von {stats.total} vorhanden, "
        f"{stats.missing} fehlen (neu: {len(stats.added)}, entfernt: {len(stats.removed)})"
    )
    if price_stats:
        _print_prices(price_stats)
    if total:
        print(total)


def _deck_file(option: Path | None, note: Path, text: str) -> Path:
    """`--deck`, sonst der Pfad aus dem Frontmatter (relativ zur Notiz)."""
    if option:
        return option
    value = frontmatter_value(text, deck_config.DECK_PROPERTY)
    if not value:
        raise MtgUtilsError(
            f"Keine Deck-Datei. --deck angeben oder im Frontmatter "
            f"'{deck_config.DECK_PROPERTY}: <Pfad>' eintragen."
        )
    return note.parent / Path(value).expanduser()


def run_deck(args: argparse.Namespace) -> None:
    if args.top < 1:
        raise MtgUtilsError("--top muss mindestens 1 sein.")
    path = args.note.resolve()
    original, text = files.read_text(path) if path.exists() else (None, "")
    _, csv_text = files.read_text(_deck_file(args.deck, path, text), "Deck")
    deck = moxfield.parse(csv_text, include_proxies=True)
    if not deck.counts:
        raise MtgUtilsError("Das Deck enthält keine Karten.")
    cards = card_search.fetch(deck.names.values())
    exclude = [] if args.no_blacklist else list(deck_config.DEFAULT_BLACKLIST)
    exclude += [p.strip() for p in args.exclude.split(",") if p.strip()]
    index = tags_bulk.load_index(args.refresh)
    wanted = []
    requested = [s.strip() for s in args.tag.split(",") if s.strip()]
    # In der Notiz markierte Tags (Spalte `Anzeigen`); veraltete Slugs fallen weg.
    for slug in [*requested, *deck_note.marked_slugs(text)]:
        tag = index.tag_by_slug(slug)
        if tag is None and slug in requested:
            raise MtgUtilsError(f"Unbekannter Tag: {slug}")
        if tag is not None and tag not in wanted:
            wanted.append(tag)
    stats = deck_count.count_tags(deck, cards, index, exclude, wanted)
    if args.colors is not None:
        stats.colors = "".join(c for c in "WUBRG" if c in args.colors.upper())
    new = deck_note.update(text, stats, args.top)
    _apply(path, original, text, new, args.dry_run)
    print(f"Deck: {stats.total} Karten, {stats.tagged} mit Tags")
    if stats.unknown:
        print(f"Nicht gefunden: {', '.join(stats.unknown)}")
    if stats.untagged:
        print(f"Ohne Tags: {', '.join(stats.untagged)}")


def run_textlist(args: argparse.Namespace) -> None:
    source = args.csv.expanduser()
    _, text = files.read_text(source, "CSV")
    collection = moxfield.parse(text, include_proxies=not args.no_proxies)
    if not collection.counts:
        raise MtgUtilsError("Die CSV enthält keine Karten.")
    content = textlist.to_text(collection)
    cards = sum(collection.counts.values())
    if args.stdout or args.dry_run:
        print(content, end="")
        return
    target = (args.output or source.with_suffix(".txt")).expanduser()
    if target.resolve() == source.resolve():
        raise MtgUtilsError("Die Ausgabedatei darf nicht die CSV selbst sein.")
    old = target.read_bytes() if target.exists() else None
    files.write(target, old, content.encode("utf-8"))
    print(f"{len(collection.counts)} Zeilen ({cards} Karten) -> {target}")


def run_serve(args: argparse.Namespace) -> None:
    index = tags_bulk.load_index(args.refresh)
    lookup = CardLookup(cache_path=cache.CACHE_DIR / web_config.CARD_CACHE_FILE, refresh=args.refresh)
    try:
        app = WebApp(
            index, lookup, Store(args.data_dir), CollectionSource(args.collection),
            edhrec=EdhrecStore(args.data_dir / web_config.EDHREC_DIR),
            sets=SetStore(cache.CACHE_DIR / web_config.SETS_DIR),
            prices=PriceSource(args.refresh),
            precons=PreconStore(args.data_dir / web_config.PRECONS_DIR),
            print_lookup=PrintLookup(cache.CACHE_DIR / web_config.PRINT_CACHE_FILE, refresh=args.refresh),
            oracle_lookup=PrintLookup(
                cache.CACHE_DIR / web_config.ORACLE_CACHE_FILE, fetch_oracles, refresh=args.refresh),
            catalog=PriceSource(args.refresh, load_catalog),
        )
        server = WebServer((args.host, args.port), app)
    except OSError as error:
        raise MtgUtilsError(f"Server nicht startbar ({error}).") from None
    print(f"Läuft auf http://{args.host}:{server.server_port}/ (Beenden mit Strg+C)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def _arguments() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--dry-run", action="store_true", help="Diff ausgeben, nichts schreiben"
    )
    price_data = argparse.ArgumentParser(add_help=False)
    price_data.add_argument(
        "--refresh", action="store_true", help="Daten neu laden, Cache ignorieren"
    )
    parser = argparse.ArgumentParser(
        prog="mtg_utils", description="Werkzeuge rund um Magic: The Gathering."
    )
    commands = parser.add_subparsers(required=True, metavar="unterbefehl")

    prices = commands.add_parser(
        "prices",
        parents=[common, price_data],
        help="Cardmarket-Preise in eine Notiz eintragen",
    )
    prices.add_argument("note", type=Path, help="Pfad zur Markdown-Notiz")
    prices.add_argument(
        "--no-links", action="store_true", help="Keine Scryfall-Links eintragen"
    )
    prices.add_argument(
        "--no-sort", action="store_true", help="Reihenfolge der Tabellenzeilen behalten"
    )
    prices.set_defaults(run=run_prices)

    link_names = commands.add_parser(
        "links",
        parents=[common, price_data],
        help="Kartennamen mit Scryfall verlinken",
    )
    link_names.add_argument("note", type=Path, help="Pfad zur Markdown-Notiz")
    link_names.set_defaults(run=run_links)

    wants = commands.add_parser(
        "wants",
        parents=[common, price_data],
        help="Cardmarket-Wishlist samt Preisen in eine Notiz übernehmen",
    )
    wants.add_argument("note", type=Path, help="Pfad zur Markdown-Notiz")
    wants.add_argument(
        "--page",
        type=Path,
        help="Gespeicherte Wishlist-Seite (HTML), sonst aus dem Frontmatter "
        f"'{wants_config.PAGE_PROPERTY}'",
    )
    wants.add_argument(
        "--no-prices", action="store_true", help="Keine Preise eintragen"
    )
    wants.set_defaults(run=run_wants)

    missing = commands.add_parser(
        "missing",
        parents=[common, price_data],
        help="Fehlende Karten eines Sets aus der Sammlung (Moxfield-CSV) ermitteln",
    )
    missing.add_argument("note", type=Path, help="Pfad zur Markdown-Notiz")
    missing.add_argument(
        "--set", help=f"Set-Code, sonst aus dem Frontmatter '{missing_config.SET_PROPERTY}'"
    )
    missing.add_argument(
        "--collection",
        type=Path,
        help="Moxfield-CSV, sonst Frontmatter "
        f"'{missing_config.COLLECTION_PROPERTY}' oder die neueste CSV in data/",
    )
    missing.add_argument(
        "--rarity",
        default=",".join(missing_config.DEFAULT_RARITIES),
        help="Seltenheiten, kommagetrennt (Standard: %(default)s)",
    )
    missing.add_argument(
        "--no-prices", action="store_true", help="Keine Preise eintragen"
    )
    missing.add_argument(
        "--export",
        action="store_true",
        help="Wants-Liste aus den markierten Zeilen schreiben, Notiz bleibt unverändert",
    )
    missing.set_defaults(run=run_missing)

    deck = commands.add_parser(
        "deck",
        parents=[common, price_data],
        help="Häufigste Funktions-Tags eines Decks (Moxfield-CSV) in eine Notiz schreiben",
    )
    deck.add_argument("note", type=Path, help="Pfad zur Markdown-Notiz")
    deck.add_argument(
        "--deck",
        type=Path,
        help=f"Moxfield-CSV des Decks, sonst Frontmatter '{deck_config.DECK_PROPERTY}'",
    )
    deck.add_argument(
        "--top",
        type=int,
        default=deck_config.DEFAULT_TOP,
        help="Zeilen je Tabelle (Standard: %(default)s)",
    )
    deck.add_argument(
        "--exclude",
        default="",
        help="Weitere Tags ausblenden, kommagetrennt, Muster mit * erlaubt (z. B. 'typal-*')",
    )
    deck.add_argument(
        "--no-blacklist",
        action="store_true",
        help="Standard-Blacklist unbrauchbarer Tags nicht anwenden",
    )
    deck.add_argument(
        "--tag",
        default="",
        help="Karten dieser Tags (auch Oberkategorien) auflisten, kommagetrennt, z. B. 'removal,ramp'",
    )
    deck.add_argument(
        "--colors",
        help="Farbidentität für die Links, z. B. 'rg' (leer = farblos); "
        "Standard: Vereinigung der Farbidentitäten aller Deckkarten",
    )
    deck.set_defaults(run=run_deck)

    text = commands.add_parser(
        "textlist",
        parents=[common],
        help="Moxfield-CSV als Textliste (`1 Sol Ring`) für den Moxfield-Import ausgeben",
    )
    text.add_argument("csv", type=Path, help="Moxfield-CSV (Deck oder Sammlung)")
    text.add_argument(
        "--output", "-o", type=Path,
        help="Zieldatei (Standard: wie die CSV, mit Endung .txt)",
    )
    text.add_argument("--stdout", action="store_true", help="Liste ausgeben statt in eine Datei schreiben")
    text.add_argument("--no-proxies", action="store_true", help="Karten mit Proxy=True weglassen")
    text.set_defaults(run=run_textlist)

    serve = commands.add_parser(
        "serve", help="Web-Oberfläche für die Deck-Tag-Auswertung starten"
    )
    serve.add_argument("--host", default=web_config.DEFAULT_HOST, help="Adresse (Standard: %(default)s)")
    serve.add_argument("--port", type=int, default=web_config.DEFAULT_PORT, help="Port (Standard: %(default)s)")
    serve.add_argument(
        "--data-dir", type=Path, default=web_config.DATA_DIR,
        help="Ordner für gespeicherte Decks und Blacklist (Standard: %(default)s)",
    )
    serve.add_argument(
        "--collection", type=Path,
        help="Moxfield-CSV der Sammlung (Standard: die neueste *.csv in data/)",
    )
    serve.add_argument("--refresh", action="store_true", help="Tag-Daten und Kartendaten neu laden")
    serve.set_defaults(run=run_serve)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    # Windows nutzt für umgeleitete Ausgaben sonst nicht UTF-8.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    args = _arguments().parse_args(argv)
    try:
        args.run(args)
    except MtgUtilsError as error:
        print(f"Fehler: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Fehler beim Dateizugriff: {error}", file=sys.stderr)
        return 1
    return 0
