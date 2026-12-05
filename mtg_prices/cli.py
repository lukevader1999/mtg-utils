"""Argumente, Ablauf, Ausgabe."""

import argparse
import difflib
import os
import shutil
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from . import config, downloader, markdown, pricing
from .catalog import Catalog, parse_catalog, parse_price_guide
from .models import MtgPricesError, PriceGuide, Stats


def load_data(refresh: bool) -> tuple[Catalog, PriceGuide]:
    catalog = downloader.load(
        config.CATALOG_URL, config.CATALOG_FILE, parse_catalog, refresh
    )
    guide = downloader.load(
        config.PRICE_GUIDE_URL, config.PRICE_GUIDE_FILE, parse_price_guide, refresh
    )
    return catalog, guide


def _write(path: Path, original: bytes, content: bytes) -> None:
    """Über eine temporäre Datei ersetzen, damit die Notiz nie halb geschrieben ist."""
    handle, temp_name = tempfile.mkstemp(dir=path.parent, prefix=".", suffix=".tmp")
    temp = Path(temp_name)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(content)
        shutil.copymode(path, temp)
        if path.read_bytes() != original:
            raise MtgPricesError(
                "Die Notiz wurde während des Laufs geändert. Bitte erneut ausführen."
            )
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _diff(old: str, new: str, name: str) -> str:
    lines = difflib.unified_diff(
        old.splitlines(), new.splitlines(), name, f"{name} (neu)", lineterm=""
    )
    return "\n".join(lines)


def _summary(stats: Stats) -> str:
    text = f"Tabellen: {stats.tables}, gefundene Karten: {stats.found}"
    if stats.not_found:
        text += f"\nNicht gefunden: {', '.join(stats.not_found)}"
    return text


def run(note: Path, dry_run: bool, refresh: bool) -> None:
    path = note.resolve()
    try:
        original = path.read_bytes()
        text = original.decode("utf-8")
    except UnicodeDecodeError:
        raise MtgPricesError(f"Die Notiz ist nicht UTF-8-kodiert: {note}") from None
    except OSError as error:
        raise MtgPricesError(f"Notiz nicht lesbar: {note} ({error.strerror})") from None

    catalog, guide = load_data(refresh)
    new_text, stats = markdown.transform(
        text, lambda name: pricing.lookup(name, catalog, guide), guide.created
    )

    if dry_run:
        diff = _diff(text, new_text, path.name)
        print(diff or "Keine Änderungen.")
    elif new_text != text:
        _write(path, original, new_text.encode("utf-8"))
    print(_summary(stats))


def main(argv: Sequence[str] | None = None) -> int:
    # Windows nutzt für umgeleitete Ausgaben sonst nicht UTF-8.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        prog="mtg_prices",
        description="Cardmarket-Preise in die Tabellen einer Markdown-Notiz eintragen.",
    )
    parser.add_argument("note", type=Path, help="Pfad zur Markdown-Notiz")
    parser.add_argument(
        "--dry-run", action="store_true", help="Diff ausgeben, nichts schreiben"
    )
    parser.add_argument(
        "--refresh", action="store_true", help="Cache ignorieren und neu laden"
    )
    args = parser.parse_args(argv)

    try:
        run(args.note, args.dry_run, args.refresh)
    except MtgPricesError as error:
        print(f"Fehler: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Fehler beim Dateizugriff: {error}", file=sys.stderr)
        return 1
    return 0
