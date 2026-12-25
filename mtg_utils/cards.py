"""Kartendaten zu Namen bei Scryfall abfragen. Gesendet werden nur Kartennamen."""

import time
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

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
    mana_cost: str = ""
    cmc: float = 0.0
    image_small: str = ""
    image_normal: str = ""
    image_back_small: str = ""
    image_back_normal: str = ""
    """Rückseite nur bei Karten, deren Seiten eigene Bilder haben (doppelseitig)."""
    edhrec_rank: int = 0
    """EDHREC-Rang (1 = am beliebtesten); 0 = kein Rang."""
    oracle_text: str = ""
    """Regeltext; bei mehrseitigen Karten alle Seiten, durch ` // ` getrennt."""
    commander_legality: str = ""
    """Status im Commander-Format laut Scryfall (`legal`, `not_legal`, `banned`); leer = unbekannt."""


def _images(uris: Any) -> tuple[str, str]:
    """(klein, normal) aus `image_uris`; leer, wenn es keine Bilder gibt."""
    if not isinstance(uris, dict):
        return "", ""
    return str(uris.get("small") or ""), str(uris.get("normal") or "")


def _oracle_text(data: dict[str, Any]) -> str:
    if data.get("oracle_text"):
        return str(data["oracle_text"])
    return " // ".join(str(f["oracle_text"]) for f in data.get("card_faces") or [] if f.get("oracle_text"))


def _card(data: Any) -> Card:
    try:
        type_line = data.get("type_line") or data["card_faces"][0]["type_line"]
        faces = data.get("card_faces") or [{}]
        oracle_id = data.get("oracle_id") or faces[0].get("oracle_id") or ""
        identity = "".join(c for c in "WUBRG" if c in (data.get("color_identity") or []))
        front = _images(data.get("image_uris") or faces[0].get("image_uris"))
        back = _images(faces[1].get("image_uris")) if len(faces) > 1 else ("", "")
        return Card(
            data["name"],
            type_line,
            scryfall.clean_url(data["scryfall_uri"]),
            oracle_id,
            identity,
            data.get("mana_cost") or faces[0].get("mana_cost") or "",
            float(data.get("cmc") or 0),
            *front,
            *back,
            int(data.get("edhrec_rank") or 0),
            _oracle_text(data),
            str((data.get("legalities") or {}).get("commander") or ""),
        )
    except (KeyError, IndexError, TypeError, AttributeError):
        raise MtgUtilsError("Scryfall: unerwartete Antwort.") from None


def fetch_named(query: str) -> Card:
    """Eine Karte nach (unscharfem) Namen, z. B. `sol rng`. Gesendet wird nur der Suchtext."""
    data = scryfall.request_json(
        scryfall.NAMED_URL + quote(query.strip()),
        not_found=f"Keine eindeutige Karte zu „{query.strip()}“ gefunden.",
    )
    return _card(data)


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
