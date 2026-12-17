"""EDHREC-Empfehlungen je Commander (inoffizielle JSON-Seiten) mit langlebigem Zwischenspeicher.

EDHREC hat keine dokumentierte Schnittstelle. Die Seiten können sich ändern oder verschwinden.
Darum werden die Rohdaten je Commander dauerhaft gespeichert: nach `max_age` wird neu geladen,
schlägt das fehl, gelten die gespeicherten Daten weiter (ohne Ablauf).
"""

import json
import os
import re
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path
from typing import Any

from .errors import MtgUtilsError
from .names import query_name

PAGE_URL = "https://json.edhrec.com/pages/commanders/{slug}.json"
USER_AGENT = "mtg-utils/0.2"
TIMEOUT_SECONDS = 30
MAX_AGE_SECONDS = 7 * 24 * 60 * 60

# EDHREC-Liste -> Kartengruppe. Die Typlisten enthalten nur die beliebtesten Karten je Typ; die
# Sammellisten (neue, Top-, High-Lift-Karten) führen zusätzlich Karten, die in keiner Typliste
# stehen (oft gerade die mit dem höchsten Lift). Sie liefern keine Gruppe (`UNGROUPED`):
GROUPS = {
    "creatures": "creature",
    "instants": "instant",
    "sorceries": "sorcery",
    "utilityartifacts": "artifact",
    "manaartifacts": "artifact",
    "enchantments": "enchantment",
    "planeswalkers": "planeswalker",
    "battles": "battle",
    "utilitylands": "land",
    "lands": "land",
}
COLLECTIONS = {"newcards", "topcards", "highliftcards", "gamechangers"}
UNGROUPED = ""  # Typ unbekannt, wird aus der Scryfall-Typzeile abgeleitet
OTHER = "other"


@dataclass(frozen=True)
class EdhrecCard:
    name: str
    group: str
    lift: float
    synergy: float
    num_decks: int
    potential_decks: int

    @property
    def inclusion(self) -> float:
        return self.num_decks / self.potential_decks if self.potential_decks else 0.0


def commander_slug(name: str) -> str:
    """`Saruman, the White Hand` -> `saruman-the-white-hand` (Vorderseite, ohne Akzente)."""
    text = unicodedata.normalize("NFKD", query_name(name))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower().replace("'", "")
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def _number(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def parse(raw: Any) -> list[EdhrecCard]:
    """Alle Karten, je Karte einmal; Typlisten haben Vorrang vor Sammellisten.

    Fehler bei unerwartetem Aufbau.
    """
    try:
        lists = raw["container"]["json_dict"]["cardlists"]
        if not isinstance(lists, list):
            raise TypeError
        cards: dict[str, EdhrecCard] = {}
        ordered = sorted(lists, key=lambda g: g["tag"] in COLLECTIONS)  # stabil: Typlisten zuerst
        for group in ordered:
            tag = group["tag"]
            for view in group["cardviews"]:
                name = view["name"]
                if isinstance(name, str) and name not in cards:
                    cards[name] = EdhrecCard(
                        name,
                        UNGROUPED if tag in COLLECTIONS else GROUPS.get(tag, OTHER),
                        _number(view.get("lift")),
                        _number(view.get("synergy")),
                        int(_number(view.get("num_decks"))),
                        int(_number(view.get("potential_decks"))),
                    )
    except (KeyError, TypeError, AttributeError):
        raise MtgUtilsError("EDHREC: unerwartetes Datenformat.") from None
    if not cards:
        raise MtgUtilsError("EDHREC: keine Karten in der Antwort.")
    return list(cards.values())


def precon_name(raw: Any) -> str:
    """Name des Precons, in dem der Commander dieser Seite steckt, sonst leer."""
    try:
        name = raw["container"]["json_dict"]["card"]["precon"]
    except (KeyError, TypeError):
        return ""
    return name if isinstance(name, str) else ""


def fetch_page(slug: str) -> Any:
    request = urllib.request.Request(
        PAGE_URL.format(slug=slug), headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code in (403, 404):
            raise MtgUtilsError(
                f"EDHREC kennt keinen Commander mit dem Namen „{slug}“ (Seite nicht gefunden)."
            ) from None
        raise MtgUtilsError(f"EDHREC nicht erreichbar ({error}).") from None
    except (OSError, HTTPException) as error:
        raise MtgUtilsError(f"EDHREC nicht erreichbar ({error}).") from None
    except ValueError:
        raise MtgUtilsError("EDHREC: ungültiges JSON.") from None


@dataclass(frozen=True)
class Page:
    cards: list[EdhrecCard]
    fetched: float
    """Zeitpunkt des Abrufs (Unix-Zeit)."""
    stale: bool
    """Veraltet: die Aktualisierung ist fehlgeschlagen, die gespeicherten Daten gelten weiter."""
    error: str = ""
    """Meldung der fehlgeschlagenen Aktualisierung (nur bei `stale`)."""
    precon: str = ""
    """Name des Precons des Commanders (leer: keiner)."""


class EdhrecStore:
    def __init__(
        self,
        root: Path,
        fetch: Callable[[str], Any] = fetch_page,
        max_age: float = MAX_AGE_SECONDS,
        now: Callable[[], float] = time.time,
    ) -> None:
        self.root, self._fetch, self._max_age, self._now = root, fetch, max_age, now

    def _path(self, slug: str) -> Path:
        return self.root / f"{slug}.json"

    def _saved(self, slug: str) -> tuple[Any, float] | None:
        try:
            data = json.loads(self._path(slug).read_text(encoding="utf-8"))
            parse(data["raw"])
            return data["raw"], float(data["fetched"])
        except (OSError, ValueError, KeyError, TypeError, MtgUtilsError):
            return None

    def _save(self, slug: str, raw: Any, fetched: float) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        handle, temp_name = tempfile.mkstemp(dir=self.root, suffix=".tmp")
        temp = Path(temp_name)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                json.dump({"fetched": fetched, "raw": raw}, file, ensure_ascii=False)
            os.replace(temp, self._path(slug))
        finally:
            temp.unlink(missing_ok=True)

    def get(self, slug: str, refresh: bool = False) -> Page:
        if not re.fullmatch(r"[a-z0-9-]{1,120}", slug):
            raise MtgUtilsError("Ungültiger Commander-Name.")
        saved = self._saved(slug)
        if saved and not refresh and self._now() - saved[1] < self._max_age:
            return Page(parse(saved[0]), saved[1], stale=False, precon=precon_name(saved[0]))
        try:
            raw = self._fetch(slug)
            cards = parse(raw)
        except MtgUtilsError as error:
            if saved:  # EDHREC weg oder verändert: die gespeicherten Daten bleiben nutzbar
                return Page(parse(saved[0]), saved[1], stale=True, error=str(error), precon=precon_name(saved[0]))
            raise
        fetched = self._now()
        self._save(slug, raw, fetched)
        return Page(cards, fetched, stale=False, precon=precon_name(raw))
