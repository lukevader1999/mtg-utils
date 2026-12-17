"""Kartenlisten der Commander-Precons von MTGJSON, dauerhaft zwischengespeichert.

Welchen Precon ein Commander anführt, sagt EDHREC (nur der Name); die Karten kommen von MTGJSON.
Eine Precon-Liste ändert sich nicht mehr, darum wird sie nur einmal geladen.
"""

import json
import re
import urllib.request
from collections.abc import Callable
from http.client import HTTPException
from pathlib import Path
from typing import Any

from . import files
from .errors import MtgUtilsError

LIST_URL = "https://mtgjson.com/api/v5/DeckList.json"
DECK_URL = "https://mtgjson.com/api/v5/decks/{file}.json"
DECK_TYPE = "Commander Deck"
USER_AGENT = "mtg-utils/0.2"
TIMEOUT_SECONDS = 30


def precon_key(name: str) -> str:
    """`The Hosts of Mordor` und `Hosts of Mordor` sind derselbe Precon."""
    words = re.sub(r"[^a-z0-9]+", " ", name.casefold().replace("'", "")).split()
    return "-".join(words[1:] if words[:1] == ["the"] else words)


def fetch_json(url: str) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.load(response)
    except (OSError, HTTPException) as error:
        raise MtgUtilsError(f"MTGJSON nicht erreichbar ({error}).") from None
    except ValueError:
        raise MtgUtilsError("MTGJSON: ungültiges JSON.") from None


class PreconStore:
    def __init__(self, root: Path, fetch: Callable[[str], Any] = fetch_json) -> None:
        self.root, self._fetch = root, fetch

    def cards(self, name: str) -> list[str]:
        """Kartennamen (mit Commander) des Precons `name`."""
        key = precon_key(name)
        if not key:
            raise MtgUtilsError("Ungültiger Precon-Name.")
        path = self.root / f"{key}.json"
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if saved and all(isinstance(card, str) for card in saved):
                return saved
        except (OSError, ValueError, TypeError):
            pass
        cards = self._load(name, key)
        self.root.mkdir(parents=True, exist_ok=True)
        old = path.read_bytes() if path.exists() else None
        files.write(path, old, json.dumps(cards, ensure_ascii=False).encode("utf-8"))
        return cards

    def _load(self, name: str, key: str) -> list[str]:
        try:
            found = sorted(
                (deck for deck in self._fetch(LIST_URL)["data"]
                 if deck["type"] == DECK_TYPE and precon_key(deck["name"]) == key),
                key=lambda deck: deck.get("releaseDate") or "",
            )
            if not found:
                raise MtgUtilsError(f"MTGJSON kennt den Precon „{name}“ nicht.")
            file = found[0]["fileName"]
            if not re.fullmatch(r"[\w-]+", file):
                raise ValueError
            deck = self._fetch(DECK_URL.format(file=file))["data"]
            cards = list(dict.fromkeys(card["name"] for zone in ("commander", "mainBoard") for card in deck[zone]))
        except (KeyError, TypeError, AttributeError, ValueError):
            raise MtgUtilsError("MTGJSON: unerwartetes Datenformat.") from None
        if not cards:
            raise MtgUtilsError(f"MTGJSON: der Precon „{name}“ ist leer.")
        return cards
