"""Karten eines Sets bei Scryfall suchen. Gesendet wird nur die Suchanfrage."""

import re
import time
from collections.abc import Sequence
from typing import Any
from urllib.parse import urlencode

from .. import scryfall
from ..errors import MtgUtilsError
from . import config
from .models import SetCard

_SET_CODE = re.compile(r"[a-z0-9]{2,6}")


def _card(data: Any) -> SetCard:
    try:
        url = scryfall.clean_url(data["scryfall_uri"])
        return SetCard(data["name"], data["rarity"], url)
    except (KeyError, TypeError, AttributeError):
        raise MtgUtilsError("Scryfall: unerwartete Antwort.") from None


def fetch_set(set_code: str, rarities: Sequence[str]) -> list[SetCard]:
    """Eine Karte je Name aus dem Set, nur die genannten Seltenheiten."""
    set_code = set_code.strip().lower()
    if not _SET_CODE.fullmatch(set_code):
        raise MtgUtilsError(f"Ungültiger Set-Code: '{set_code}'.")
    rarity_query = " or ".join(f"r:{r}" for r in rarities)
    query = f"e:{set_code} ({rarity_query}) game:paper"
    url: str | None = f"{config.SEARCH_URL}?" + urlencode({"q": query, "unique": "cards"})
    cards: list[SetCard] = []
    first = True
    while url:
        if not first:
            time.sleep(config.DELAY_SECONDS)
        first = False
        response = scryfall.request_json(
            url, not_found=f"Scryfall: keine Karten für das Set '{set_code}'."
        )
        if not isinstance(response, dict) or not isinstance(response.get("data"), list):
            raise MtgUtilsError("Scryfall: unerwartete Antwort.")
        cards.extend(_card(data) for data in response["data"])
        url = response.get("next_page") if response.get("has_more") else None
    return cards
