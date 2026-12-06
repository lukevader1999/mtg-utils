"""Kartendaten zu Namen bei Scryfall abfragen. Gesendet werden nur Kartennamen."""

import time
from collections.abc import Iterable
from typing import Any

from .. import scryfall
from ..errors import MtgUtilsError
from ..names import match_key, query_name
from . import config
from .models import Card


def _card(data: Any) -> Card:
    try:
        type_line = data.get("type_line") or data["card_faces"][0]["type_line"]
        return Card(data["name"], type_line, scryfall.clean_url(data["scryfall_uri"]))
    except (KeyError, IndexError, TypeError, AttributeError):
        raise MtgUtilsError("Scryfall: unerwartete Antwort.") from None


def fetch(names: Iterable[str]) -> dict[str, Card]:
    """Gefundene Karten nach `match_key`; unbekannte Namen fehlen."""
    queries = list({match_key(n): query_name(n) for n in names}.values())
    cards: dict[str, Card] = {}
    for start in range(0, len(queries), config.BATCH_SIZE):
        if start:
            time.sleep(config.DELAY_SECONDS)
        batch = queries[start : start + config.BATCH_SIZE]
        response = scryfall.request_json(
            config.SCRYFALL_URL, {"identifiers": [{"name": n} for n in batch]}
        )
        if not isinstance(response, dict) or not isinstance(response.get("data"), list):
            raise MtgUtilsError("Scryfall: unerwartete Antwort.")
        for data in response["data"]:
            card = _card(data)
            cards[match_key(card.name)] = card
    return cards
