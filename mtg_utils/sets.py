"""Sets und ihre Drucke bei Scryfall abfragen. Gesendet wird nur der Set-Code."""

import hashlib
import json
import os
import re
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from . import cache, franchises, scryfall
from .cards import _images
from .errors import MtgUtilsError

if TYPE_CHECKING:
    from .cardindex import CardIndex

SEARCH_URL = "https://api.scryfall.com/cards/search"
SETS_URL = "https://api.scryfall.com/sets"
DELAY_SECONDS = 0.1
SET_CODE = re.compile(r"[a-z0-9]{2,6}")
SKIPPED_SET_TYPES = ("token", "memorabilia", "minigame")


@dataclass(frozen=True)
class SetInfo:
    code: str
    name: str
    released: str = ""
    kind: str = ""
    count: int = 0


@dataclass(frozen=True)
class Print:
    """Ein Druck (Karte in einem Set) mit allem, was Treatment und Preis bestimmt."""

    name: str
    set: str
    number: str
    rarity: str = ""
    type_line: str = ""
    mana_cost: str = ""
    cmc: float = 0.0
    url: str = ""
    cardmarket_id: int = 0
    """Produkt-ID bei Cardmarket; 0 = unbekannt."""
    border: str = ""
    frame_effects: tuple[str, ...] = ()
    promo_types: tuple[str, ...] = ()
    finishes: tuple[str, ...] = ()
    full_art: bool = False
    textless: bool = False
    image_small: str = ""
    image_normal: str = ""
    image_back_small: str = ""
    image_back_normal: str = ""


def check_code(code: str) -> str:
    code = code.strip().lower()
    if not SET_CODE.fullmatch(code):
        raise MtgUtilsError(f"Ungültiger Set-Code: '{code}'.")
    return code


def _words(value: Any) -> tuple[str, ...]:
    return tuple(str(v) for v in value) if isinstance(value, list) else ()


def _print(data: Any) -> Print:
    try:
        faces = data.get("card_faces") or [{}]
        front = _images(data.get("image_uris") or faces[0].get("image_uris"))
        back = _images(faces[1].get("image_uris")) if len(faces) > 1 else ("", "")
        return Print(
            data["name"],
            str(data["set"]).lower(),
            str(data["collector_number"]),
            str(data.get("rarity") or ""),
            data.get("type_line") or faces[0].get("type_line") or "",
            data.get("mana_cost") or faces[0].get("mana_cost") or "",
            float(data.get("cmc") or 0),
            scryfall.clean_url(data["scryfall_uri"]),
            int(data.get("cardmarket_id") or 0),
            str(data.get("border_color") or ""),
            _words(data.get("frame_effects")),
            _words(data.get("promo_types")),
            _words(data.get("finishes")),
            bool(data.get("full_art")),
            bool(data.get("textless")),
            *front,
            *back,
        )
    except (KeyError, IndexError, TypeError, AttributeError, ValueError):
        raise MtgUtilsError("Scryfall: unerwartete Antwort.") from None


def fetch_sets() -> list[SetInfo]:
    """Alle Papier-Sets, neueste zuerst."""
    response = scryfall.request_json(SETS_URL)
    if not isinstance(response, dict) or not isinstance(response.get("data"), list):
        raise MtgUtilsError("Scryfall: unerwartete Antwort.")
    sets = []
    try:
        for item in response["data"]:
            if item.get("digital") or item.get("set_type") in SKIPPED_SET_TYPES:
                continue
            sets.append(SetInfo(item["code"], item["name"], item.get("released_at") or "",
                                item.get("set_type") or "", int(item.get("card_count") or 0)))
    except (KeyError, TypeError, AttributeError, ValueError):
        raise MtgUtilsError("Scryfall: unerwartete Antwort.") from None
    return sorted(sets, key=lambda s: (s.released, s.code), reverse=True)


MAX_FILTER_LENGTH = 200


def check_filter(text: str) -> str:
    """Zusätzlicher Scryfall-Suchausdruck (z. B. `flavor:avatar`); leer = keiner."""
    text = " ".join(text.split())
    if len(text) > MAX_FILTER_LENGTH or any(ord(c) < 32 for c in text):
        raise MtgUtilsError("Ungültiger Filter.")
    return text


def fetch_prints(code: str, extra: str = "", progress: Callable[[int, int], None] | None = None) -> list[Print]:
    """Alle Drucke des Sets (jede Variante einzeln, englisch), optional mit Scryfall-Filter.

    `progress(geladen, gesamt)` wird nach jeder Seite aufgerufen (und mit `(0, gesamt)` nach der ersten Antwort).
    """
    code, extra = check_code(code), check_filter(extra)
    query = {"q": f"e:{code} game:paper" + (f" ({extra})" if extra else ""), "unique": "prints",
             "include_extras": "true", "include_variations": "true"}
    url: str | None = f"{SEARCH_URL}?{urlencode(query)}"
    prints: list[Print] = []
    first = True
    while url:
        if not first:
            time.sleep(DELAY_SECONDS)
        first = False
        response = scryfall.request_json(url, not_found=f"Scryfall: keine Karten für das Set '{code}'.")
        if not isinstance(response, dict) or not isinstance(response.get("data"), list):
            raise MtgUtilsError("Scryfall: unerwartete Antwort.")
        prints.extend(_print(item) for item in response["data"])
        if progress:
            progress(len(prints), max(int(response.get("total_cards") or 0), len(prints)))
        url = response.get("next_page") if response.get("has_more") else None
    return prints


class SetStore:
    """Sets und Drucke mit Zwischenspeicher im Speicher und auf der Festplatte (24 Stunden).

    Eine unlesbare oder veraltete Datei wird still ignoriert und neu aufgebaut.
    """

    def __init__(
        self,
        folder: Path | None = None,
        sets: Callable[[], list[SetInfo]] = fetch_sets,
        prints: Callable[..., list[Print]] | None = None,
        max_age: float = cache.CACHE_MAX_AGE_SECONDS,
        index: "CardIndex | None" = None,
    ) -> None:
        self.index = index
        self.folder = folder
        self._sets, self._prints, self._max_age = sets, prints or self._fetch_with_progress, max_age
        self._progress: dict[str, dict[str, Any]] = {}
        self._progress_lock = threading.Lock()
        self._known: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _progress_name(code: str, extra: str) -> str:
        return f"{code}|{extra.lower()}"

    def _indexed_sets(self) -> list[SetInfo]:
        """Sets aus dem Kartenindex; solange er fehlt, aus der Scryfall-API."""
        if self.index is not None and self.index.ready:
            found = [SetInfo(s["code"], s["name"], s["released"], s["kind"], s["count"])
                     for s in self.index.sets() if s["kind"] not in SKIPPED_SET_TYPES]
            if found:
                return sorted(found, key=lambda s: (s.released, s.code), reverse=True)
        return self._sets()

    def _fetch_with_progress(self, code: str, extra: str = "") -> list[Print]:
        # ohne zusätzlichen Filter kommen die Drucke aus dem Index; unbekanntes Set: API, Index später erneuern
        ranges = franchises.collector_ranges(extra) if extra else None
        if (not extra or ranges) and self.index is not None and self.index.ready:
            cards = self.index.set_prints(code)
            if ranges:  # Franchise-Filter nur aus Nummernbereichen: lokal auswerten
                cards = [c for c in cards if franchises.in_ranges(c, ranges)]
            if cards:
                return [_print(card) for card in cards]
            self.index.refresh_on_miss()
        key = self._progress_name(code, extra)

        def report(loaded: int, total: int) -> None:
            with self._progress_lock:
                self._progress[key].update(loaded=loaded, total=total)

        with self._progress_lock:
            self._progress[key] = {"loaded": 0, "total": 0, "started": time.time(), "done": False}
        try:
            return fetch_prints(code, extra, report)
        finally:
            with self._progress_lock:
                self._progress[key]["done"] = True

    def progress(self, code: str, extra: str = "") -> dict[str, Any] | None:
        """Stand des laufenden (oder zuletzt beendeten) Abrufs von Scryfall; None = kein Abruf bekannt."""
        with self._progress_lock:
            entry = self._progress.get(self._progress_name(check_code(code), check_filter(extra)))
            return dict(entry) if entry else None

    def _read(self, name: str, build: Callable[[Any], Any]) -> tuple[float, Any] | None:
        if self.folder is None:
            return None
        try:
            entry = json.loads((self.folder / name).read_text(encoding="utf-8"))
            return float(entry["saved"]), build(entry["data"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def _write(self, name: str, saved: float, data: Any) -> None:
        if self.folder is None:
            return
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            handle, temp_name = tempfile.mkstemp(dir=self.folder, suffix=".tmp")
            temp = Path(temp_name)
            try:
                with os.fdopen(handle, "w", encoding="utf-8") as file:
                    json.dump({"saved": saved, "data": data}, file, ensure_ascii=False)
                os.replace(temp, self.folder / name)
            finally:
                temp.unlink(missing_ok=True)
        except OSError:
            pass  # der Zwischenspeicher ist nur eine Beschleunigung

    def _get(
        self, name: str, fetch: Callable[[], Any], build: Callable[[Any], Any], dump: Callable[[Any], Any],
        refresh: bool,
    ) -> tuple[float, Any]:
        with self._lock:
            entry = self._known.get(name)
            if entry is None and not refresh:
                entry = self._read(name, build)
            if entry is None or refresh or time.time() - entry[0] >= self._max_age:
                value = fetch()
                entry = (time.time(), value)
                self._write(name, entry[0], dump(value))
            self._known[name] = entry
            return entry

    def sets(self, refresh: bool = False) -> list[SetInfo]:
        return self._get("sets.json", self._indexed_sets, lambda d: [SetInfo(**s) for s in d],
                         lambda v: [asdict(s) for s in v], refresh)[1]

    def prints(self, code: str, refresh: bool = False, extra: str = "") -> tuple[float, list[Print]]:
        """(Zeitpunkt des Abrufs, Drucke); `extra` ist ein zusätzlicher Scryfall-Filter."""
        code, extra = check_code(code), check_filter(extra).lower()

        def build(data: Any) -> list[Print]:
            return [Print(**{**p, "frame_effects": tuple(p["frame_effects"]),
                             "promo_types": tuple(p["promo_types"]), "finishes": tuple(p["finishes"])})
                    for p in data]

        name = f"set_{code}_{hashlib.sha1(extra.encode()).hexdigest()[:12]}.json" if extra else f"set_{code}.json"
        return self._get(name, (lambda: self._prints(code, extra)) if extra else (lambda: self._prints(code)), build,
                         lambda v: [asdict(p) for p in v], refresh)
