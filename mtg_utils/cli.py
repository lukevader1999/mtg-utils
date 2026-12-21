"""Einstiegspunkt: der Unterbefehl `serve` startet die Web-Oberfläche."""

import argparse
import signal
import sys
import threading
from collections.abc import Sequence
from pathlib import Path

from . import cache, env
from .cardindex import CardIndex
from .edhrec import EdhrecStore
from .errors import MtgUtilsError
from .lands import LandSource
from .precons import PreconStore
from .prices import config as prices_config
from .prices.catalog import Catalog, parse_catalog
from .sets import SetStore
from .tags import bulk as tags_bulk
from .web import config as web_config
from .web.app import App as WebApp
from . import indexed
from .web.browse import PrintLookup
from .web.lookup import CardLookup
from .web.server import WebServer
from .web.source import CollectionSource, PriceSource
from .web.store import Store


def load_catalog(refresh: bool) -> Catalog:
    return cache.load(
        prices_config.CATALOG_URL, prices_config.CATALOG_FILE, parse_catalog, refresh
    )


def _stop_on_sigterm(server: WebServer) -> None:
    """SIGTERM beendet `serve_forever` geordnet (Exit-Code 0); `shutdown` darf nicht im Signal-Thread blockieren."""
    def handler(signum: int, frame: object) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    try:
        signal.signal(signal.SIGTERM, handler)
    except ValueError:  # nicht im Hauptthread (Tests)
        pass


def run_serve(args: argparse.Namespace) -> None:
    env.ensure_dir(args.data_dir, env.DATA_DIR_VAR)
    env.ensure_dir(cache.CACHE_DIR, env.CACHE_DIR_VAR)
    index = tags_bulk.load_index(args.refresh)
    card_index = CardIndex()
    card_index.start(args.refresh)  # im Hintergrund: Server und Oberfläche sind sofort erreichbar
    lookup = CardLookup(fetch=indexed.cards(card_index), delay=0)
    try:
        app = WebApp(
            index, lookup, Store(args.data_dir), CollectionSource(args.collection),
            edhrec=EdhrecStore(args.data_dir / web_config.EDHREC_DIR),
            sets=SetStore(index=card_index),
            named=indexed.named(card_index),
            prices=PriceSource(args.refresh),
            precons=PreconStore(args.data_dir / web_config.PRECONS_DIR),
            print_lookup=PrintLookup(fetch=indexed.prints(card_index), delay=0),
            oracle_lookup=PrintLookup(fetch=indexed.oracles(card_index), delay=0),
            catalog=PriceSource(args.refresh, load_catalog),
            card_index=card_index,
            lands=LandSource(card_index),
        )
        server = WebServer((args.host, args.port), app)
    except OSError as error:
        raise MtgUtilsError(f"Server nicht startbar ({error}).") from None
    _stop_on_sigterm(server)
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
    serve.add_argument("--host", default=env.host(web_config.DEFAULT_HOST), help="Adresse (Standard: %(default)s)")
    serve.add_argument("--port", type=int, default=env.port(web_config.DEFAULT_PORT), help="Port (Standard: %(default)s)")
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

    try:
        args = _arguments().parse_args(argv)
        args.run(args)
    except MtgUtilsError as error:
        print(f"Fehler: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Fehler beim Dateizugriff: {error}", file=sys.stderr)
        return 1
    return 0
