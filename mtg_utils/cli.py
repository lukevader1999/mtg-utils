"""Einstiegspunkt: der Unterbefehl `serve` startet die Web-Oberfläche."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from . import cache
from .edhrec import EdhrecStore
from .errors import MtgUtilsError
from .precons import PreconStore
from .prices import config as prices_config
from .prices.catalog import Catalog, parse_catalog
from .sets import SetStore
from .tags import bulk as tags_bulk
from .web import config as web_config
from .web.app import App as WebApp
from .web.browse import PrintLookup, fetch_oracles
from .web.lookup import CardLookup
from .web.server import WebServer
from .web.source import CollectionSource, PriceSource
from .web.store import Store


def load_catalog(refresh: bool) -> Catalog:
    return cache.load(
        prices_config.CATALOG_URL, prices_config.CATALOG_FILE, parse_catalog, refresh
    )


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
    parser = argparse.ArgumentParser(
        prog="mtg_utils", description="Werkzeuge rund um Magic: The Gathering."
    )
    commands = parser.add_subparsers(required=True, metavar="unterbefehl")
    serve = commands.add_parser("serve", help="Web-Oberfläche starten")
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
