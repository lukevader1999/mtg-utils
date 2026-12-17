"""Adapter: Moxfield-CSV-Export -> `Collection` (ohne Dateizugriff)."""

import csv
import io

from ..errors import MtgUtilsError
from ..markdown import BOM
from . import config
from .models import Collection, CollectionRow


def parse_prints(text: str, include_proxies: bool = False) -> dict[tuple[str, str], int]:
    """Anzahl je Druck (Edition, Collector Number); Foil und Sprache zählen zusammen.

    Zeilen ohne Edition oder Nummer fehlen. Führende Nullen der Nummer entfallen.
    """
    reader = csv.DictReader(io.StringIO(text.removeprefix(BOM)))
    prints: dict[tuple[str, str], int] = {}
    for row in reader:
        edition = (row.get(config.MOXFIELD_EDITION) or "").strip().lower()
        number = print_number(row.get(config.MOXFIELD_NUMBER) or "")
        count = (row.get(config.MOXFIELD_COUNT) or "").strip()
        proxy = (row.get(config.MOXFIELD_PROXY) or "").strip().lower() == "true"
        if edition and number and count.isdecimal() and (include_proxies or not proxy):
            prints[(edition, number)] = prints.get((edition, number), 0) + int(count)
    return prints


def parse_rows(text: str, include_proxies: bool = False) -> list[CollectionRow]:
    """Alle Zeilen mit Druck, Ausführung und Kaufpreis; ungültige Zeilen fehlen."""
    rows = []
    for row in csv.DictReader(io.StringIO(text.removeprefix(BOM))):
        def value(column: str) -> str:
            return (row.get(column) or "").strip()

        name, count = value(config.MOXFIELD_NAME), value(config.MOXFIELD_COUNT)
        if not name or not count.isdecimal() or not int(count):
            continue
        if not include_proxies and value(config.MOXFIELD_PROXY).lower() == "true":
            continue
        try:
            price: float | None = float(value(config.MOXFIELD_PURCHASE_PRICE))
        except ValueError:
            price = None
        rows.append(CollectionRow(
            name, int(count), value(config.MOXFIELD_EDITION).lower(), value(config.MOXFIELD_NUMBER),
            value(config.MOXFIELD_FOIL).lower(), value(config.MOXFIELD_LANGUAGE),
            value(config.MOXFIELD_MODIFIED), price))
    return rows


def print_number(value: str) -> str:
    """Collector Number ohne Leerraum und führende Nullen."""
    value = value.strip()
    return value.lstrip("0") or ("0" if value else "")


def parse(text: str, include_proxies: bool = False) -> Collection:
    reader = csv.DictReader(io.StringIO(text.removeprefix(BOM)))
    columns = reader.fieldnames or []
    missing = [c for c in (config.MOXFIELD_COUNT, config.MOXFIELD_NAME) if c not in columns]
    if missing:
        raise MtgUtilsError(
            f"Moxfield-CSV: Spalte(n) fehlen: {', '.join(missing)}. "
            "Ist es der Export der Collection?"
        )
    collection = Collection()
    for number, row in enumerate(reader, start=2):
        name = (row[config.MOXFIELD_NAME] or "").strip()
        count = (row[config.MOXFIELD_COUNT] or "").strip()
        if not name or not count.isdecimal():
            raise MtgUtilsError(f"Moxfield-CSV, Zeile {number}: Name oder Anzahl ungültig.")
        if not include_proxies and (
            (row.get(config.MOXFIELD_PROXY) or "").strip().lower() == "true"
        ):
            continue
        collection.add(name, int(count))
    return collection
