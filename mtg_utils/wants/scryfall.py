"""Kartendaten bei Scryfall abfragen. Gesendet werden nur Kartennamen."""

import json
import time
import urllib.request
from collections.abc import Iterable
from http.client import HTTPException
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from ..errors import MtgUtilsError
from . import config
from .models import Card
from .names import match_key, query_name


def _post(payload: dict[str, Any]) -> Any:
    request = urllib.request.Request(
        config.SCRYFALL_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "User-Agent": config.USER_AGENT,
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=config.TIMEOUT_SECONDS) as response:
            return json.load(response)
    except (OSError, HTTPException) as error:
        raise MtgUtilsError(f"Scryfall nicht erreichbar ({error}).") from None
    except ValueError:
        raise MtgUtilsError("Scryfall: ungültiges JSON.") from None


def _clean_url(url: str) -> str:
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if not k.startswith("utm_")]
    return urlunsplit(parts._replace(query=urlencode(query)))


def _card(data: Any) -> Card:
    try:
        type_line = data.get("type_line") or data["card_faces"][0]["type_line"]
        return Card(data["name"], type_line, _clean_url(data["scryfall_uri"]))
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
        response = _post({"identifiers": [{"name": n} for n in batch]})
        if not isinstance(response, dict) or not isinstance(response.get("data"), list):
            raise MtgUtilsError("Scryfall: unerwartete Antwort.")
        for data in response["data"]:
            card = _card(data)
            cards[match_key(card.name)] = card
    return cards
