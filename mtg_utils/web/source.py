"""Sammlung für die Web-App: der neueste Moxfield-Export im Datenordner (wie bei `missing`)."""

import threading
import time
from datetime import datetime
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .. import cache, files
from ..collection import config as collection_config
from ..collection import moxfield
from ..collection.models import Collection, CollectionRow
from ..errors import MtgUtilsError
from ..prices import config as prices_config
from ..prices.catalog import parse_price_guide
from ..prices.models import PriceGuide


class CollectionSource:
    """Liest die Sammlung bei Bedarf und merkt sie sich, solange die Datei unverändert ist."""

    def __init__(self, path: Path | None = None, folder: Path = collection_config.DATA_DIR) -> None:
        self.path, self.folder = path, folder
        self._cached: tuple[Path, float, str] | None = None
        self._parsed: dict[str, object] = {}

    def _file(self) -> Path:
        if self.path:
            return self.path
        exports = sorted(self.folder.glob("*.csv"), key=lambda p: p.stat().st_mtime)
        if not exports:
            raise MtgUtilsError(
                f"Keine Sammlung gefunden. Moxfield-CSV in '{self.folder}' ablegen "
                "oder den Server mit --collection starten."
            )
        return exports[-1]

    def _text(self) -> tuple[Path, str]:
        path = self._file()
        try:
            mtime = path.stat().st_mtime
        except OSError as error:
            raise MtgUtilsError(f"Sammlung nicht lesbar ({error}).") from None
        if self._cached is None or self._cached[:2] != (path, mtime):
            _, text = files.read_text(path, "Sammlung")
            self._cached = (path, mtime, text)
            self._parsed = {}
        return path, self._cached[2]

    def save(self, text: str) -> tuple[str, Collection]:
        """Hochgeladenen Moxfield-Export prüfen und als neueste CSV im Datenordner ablegen."""
        collection = moxfield.parse(text)
        if not collection.counts:
            raise MtgUtilsError("Die CSV enthält keine Karten.")
        self.folder.mkdir(parents=True, exist_ok=True)
        target = self.folder / f"moxfield-{datetime.now():%Y%m%d-%H%M%S}.csv"
        files.write(target, None, text.encode("utf-8"))
        self.path, self._cached, self._parsed = None, None, {}
        return target.name, collection

    def __call__(self) -> tuple[str, Collection]:
        """(Dateiname, Anzahl je Karte nach Name)."""
        path, text = self._text()
        if "names" not in self._parsed:
            self._parsed["names"] = moxfield.parse(text)
        return path.name, self._parsed["names"]  # type: ignore[return-value]

    def rows(self) -> tuple[str, list[CollectionRow]]:
        """(Dateiname, alle Zeilen mit Druck und Ausführung)."""
        path, text = self._text()
        if "rows" not in self._parsed:
            self._parsed["rows"] = moxfield.parse_rows(text)
        return path.name, self._parsed["rows"]  # type: ignore[return-value]

    def prints(self) -> tuple[str, dict[tuple[str, str], int]]:
        """(Dateiname, Anzahl je Druck nach (Edition, Collector Number))."""
        path, text = self._text()
        if "prints" not in self._parsed:
            self._parsed["prints"] = moxfield.parse_prints(text)
        return path.name, self._parsed["prints"]  # type: ignore[return-value]


class PriceSource:
    """Cardmarket-Preisliste: im Speicher gehalten, nach 24 Stunden neu geladen (Datei-Cache in `.cache`).

    Mit `load` hält sie stattdessen andere Cardmarket-Daten, etwa den Produktkatalog.
    """

    def __init__(self, refresh: bool = False, load: Callable[[bool], Any] | None = None) -> None:
        self._refresh, self._load = refresh, load or self._download
        self._guide: PriceGuide | None = None
        self._loaded = 0.0
        self._lock = threading.Lock()

    @staticmethod
    def _download(refresh: bool) -> PriceGuide:
        return cache.load(
            prices_config.PRICE_GUIDE_URL, prices_config.PRICE_GUIDE_FILE, parse_price_guide, refresh
        )

    def __call__(self, refresh: bool = False) -> PriceGuide:
        with self._lock:
            if self._guide is None or refresh or time.time() - self._loaded >= cache.CACHE_MAX_AGE_SECONDS:
                self._guide = self._load(refresh or self._refresh)
                self._refresh, self._loaded = False, time.time()
            return self._guide
