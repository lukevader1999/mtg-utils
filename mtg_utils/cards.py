"""Kartendaten zu Namen bei Scryfall abfragen. Gesendet werden nur Kartennamen."""

import time
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from . import scryfall
from .errors import MtgUtilsError
from .names import match_key, query_name


@dataclass(frozen=True)
class Card:
    name: str
    type_line: str
    url: str
    oracle_id: str = ""
    color_identity: str = ""
    """Farbidentität als Buchstaben, z. B. `RG`; leer bei farblos."""


def _card(data: Any) -> Card:
    try:
        type_line = data.get("type_line") or data["card_faces"][0]["type_line"]
        faces = data.get("card_faces") or [{}]
        oracle_id = data.get("oracle_id") or faces[0].get("oracle_id") or ""
        identity = "".join(c for c in "WUBRG" if c in (data.get("color_identity") or []))
        return Card(
            data["name"],
            type_line,
            scryfall.clean_url(data["scryfall_uri"]),
            oracle_id,
            identity,
        )
    except (KeyError, IndexError, TypeError, AttributeError):
        raise MtgUtilsError("Scryfall: unerwartete Antwort.") from None


def fetch(names: Iterable[str]) -> dict[str, Card]:
    """Gefundene Karten nach `match_key`; unbekannte Namen fehlen."""
    queries = list({match_key(n): query_name(n) for n in names}.values())
    cards: dict[str, Card] = {}
    for start in range(0, len(queries), scryfall.BATCH_SIZE):
        if start:
            time.sleep(scryfall.DELAY_SECONDS)
        batch = queries[start : start + scryfall.BATCH_SIZE]
        response = scryfall.request_json(
            scryfall.SCRYFALL_URL, {"identifiers": [{"name": n} for n in batch]}
        )
        if not isinstance(response, dict) or not isinstance(response.get("data"), list):
            raise MtgUtilsError("Scryfall: unerwartete Antwort.")
        for data in response["data"]:
            card = _card(data)
            cards[match_key(card.name)] = card
    return cards
