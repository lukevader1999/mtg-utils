"""Decktext lesen: Moxfield-CSV oder einfache Textliste (ohne Netzwerk und Dateizugriff)."""

import re

from ..collection import config as collection_config
from ..collection import moxfield
from ..collection.models import Collection
from . import config

LINE = re.compile(r"^(?:(\d+)\s*x?\s+)?(.+?)\s*$", re.IGNORECASE)
PRINTING = re.compile(r"\s+\([A-Za-z0-9]{2,6}\)(?:\s+\S+)*(?:\s+\*\w\*)?$")
PRINTING_PARTS = re.compile(r"\s+\(([A-Za-z0-9]{2,6})\)(?:\s+(\S+))?(?:\s+\S+)*(?:\s+\*\w\*)?$")
FOIL_MARK = re.compile(r"\s\*([FE])\*\s*$", re.IGNORECASE)


def is_moxfield_csv(text: str) -> bool:
    first = next((line for line in text.splitlines() if line.strip()), "")
    return collection_config.MOXFIELD_COUNT in first and collection_config.MOXFIELD_NAME in first


def parse_deck(text: str, include_proxies: bool = True) -> Collection:
    """Moxfield-CSV (Kopfzeile `Count,Name`) oder einfache Textliste. Proxys kennt nur die CSV."""
    if is_moxfield_csv(text):
        return moxfield.parse(text, include_proxies=include_proxies)
    deck = Collection()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(config.LIST_IGNORED_PREFIXES):
            continue
        match = LINE.match(PRINTING.sub("", line))
        if match:
            deck.add(match.group(2), int(match.group(1) or 1))
    return deck
