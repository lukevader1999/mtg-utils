"""Unterbefehle, Argumente, Ausgabe."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from . import files
from .errors import MtgUtilsError
from .markdown import frontmatter_value
from .prices import config as prices_config
from .prices import downloader, pricing, table
from .prices.catalog import Catalog, parse_catalog, parse_price_guide
from .prices.models import PriceGuide
from .prices.models import Stats as PriceStats
from .wants import config as wants_config
from .wants import note as wants_note
from .wants import parser as wants_parser
from .wants import scryfall


def load_data(refresh: bool) -> tuple[Catalog, PriceGuide]:
    catalog = downloader.load(
        prices_config.CATALOG_URL, prices_config.CATALOG_FILE, parse_catalog, refresh
    )
    guide = downloader.load(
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


def _add_prices(text: str, refresh: bool) -> tuple[str, PriceStats]:
    catalog, guide = load_data(refresh)
    return table.transform(
        text, lambda name: pricing.lookup(name, catalog, guide), guide.created
    )


def _print_prices(stats: PriceStats) -> None:
    print(f"Tabellen: {stats.tables}, gefundene Karten: {stats.found}")
    if stats.not_found:
        print(f"Ohne Preis, nicht gefunden: {', '.join(stats.not_found)}")


def _print_total(total: str | None) -> None:
    if total:
        print(f"Trend-Summe: {total}")


def run_prices(args: argparse.Namespace) -> None:
    path = args.note.resolve()
    original, text = files.read_text(path)
    new, stats = _add_prices(text, args.refresh)
    # Eine vorhandene Trend-Summe der Wishlist bleibt so aktuell.
    new, total = wants_note.set_total(new, add=False)
    _apply(path, original, text, new, args.dry_run)
    _print_prices(stats)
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
    cards = scryfall.fetch(entry.name for entry in wishlist.entries)
    new, stats = wants_note.update(text, wishlist, cards)
    price_stats = None
    if not args.no_prices:
        new, price_stats = _add_prices(new, args.refresh)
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


def _arguments() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--dry-run", action="store_true", help="Diff ausgeben, nichts schreiben"
    )
    price_data = argparse.ArgumentParser(add_help=False)
    price_data.add_argument(
        "--refresh", action="store_true", help="Preisdaten neu laden, Cache ignorieren"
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
    prices.set_defaults(run=run_prices)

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
