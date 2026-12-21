"""Kartenabfrage bei Scryfall mit Zwischenspeicher im Speicher und auf der Festplatte."""

import json
import os
import tempfile
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict
from pathlib import Path

from .. import cache, scryfall
from .. import cards as card_search
from ..cards import Card
from ..names import match_key

Fetch = Callable[[Iterable[str]], dict[str, Card]]


class CardLookup:
    """Gleiche Karten werden nur einmal abgefragt, auch nach einem Neustart.

    Mit `cache_path` stehen die Karten zusätzlich in einer JSON-Datei (je Eintrag mit
    Zeitpunkt; Einträge älter als `max_age` Sekunden werden verworfen). `refresh` ignoriert
    eine vorhandene Datei. Eine unlesbare Datei wird still ignoriert.
    """

    def __init__(
        self,
        fetch: Fetch = card_search.fetch,
        cache_path: Path | None = None,
        max_age: float = cache.CACHE_MAX_AGE_SECONDS,
        refresh: bool = False,
        delay: float = scryfall.DELAY_SECONDS,
    ) -> None:
        self._delay = delay
        self._fetch = fetch
        self._path = cache_path
        self._max_age = max_age
        self._known: dict[str, Card] = {}
        self._saved: dict[str, float] = {}
        self._lock = threading.Lock()
        if cache_path and not refresh:
            self._load()

    def _load(self) -> None:
        try:
            entries = json.loads(self._path.read_text(encoding="utf-8"))  # type: ignore[union-attr]
            now = time.time()
            for key, entry in entries.items():
                if now - entry["saved"] < self._max_age and "oracle_text" in entry["card"]:  # ältere ohne Regeltext neu holen
                    self._known[key] = Card(**entry["card"])
                    self._saved[key] = entry["saved"]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self._known.clear()
            self._saved.clear()

    def _store(self) -> None:
        if not self._path:
            return
        entries = {k: {"saved": self._saved[k], "card": asdict(c)} for k, c in self._known.items()}
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            handle, temp_name = tempfile.mkstemp(dir=self._path.parent, suffix=".tmp")
            temp = Path(temp_name)
            try:
                with os.fdopen(handle, "w", encoding="utf-8") as file:
                    json.dump(entries, file, ensure_ascii=False)
                os.replace(temp, self._path)
            finally:
                temp.unlink(missing_ok=True)
        except OSError:
            pass  # der Zwischenspeicher ist nur eine Beschleunigung

    def __call__(self, names: Iterable[str]) -> dict[str, Card]:
        names = list(names)
        missing = list(dict.fromkeys(n for n in names if match_key(n) not in self._known))
        fetched = False
        try:
            for start in range(0, len(missing), scryfall.BATCH_SIZE):
                if start and self._delay:
                    time.sleep(self._delay)  # Scryfall-Abstand, Sperre währenddessen frei
                with self._lock:  # andere Anfragen (Decks öffnen) müssen nicht auf alles warten
                    found = self._fetch(missing[start : start + scryfall.BATCH_SIZE])
                    self._known.update(found)
                    self._saved.update({k: time.time() for k in found})
                    fetched = True
        finally:
            if fetched:  # auch bei einem Fehler mittendrin bleibt der Fortschritt erhalten
                with self._lock:
                    self._store()
        with self._lock:
            return {k: self._known[k] for n in names if (k := match_key(n)) in self._known}
