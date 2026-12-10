"""Adapter: Moxfield-CSV-Export -> `Collection` (ohne Dateizugriff)."""

import csv
import io

from ..errors import MtgUtilsError
from ..markdown import BOM
from . import config
from .models import Collection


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
