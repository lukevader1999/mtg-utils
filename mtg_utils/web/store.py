"""Speicher für Decks und Blacklist: eine JSON-Datei je Deck, ohne Netzwerk."""

import json
import os
import re
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..errors import MtgUtilsError

_ID = re.compile(r"^[0-9a-f]{12}$")
BLACKLIST_FILE = "blacklist.json"
TREATMENT_BLACKLIST_FILE = "treatment_blacklist.json"
DECK_DIR = "decks"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.lock = threading.RLock()
        """Schützt Lesen-Ändern-Schreiben eines Decks (der Server bearbeitet Anfragen parallel)."""

    def _write(self, path: Path, data: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        temp = Path(temp_name)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                json.dump(data, file, ensure_ascii=False, indent=1)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)

    def _read(self, path: Path) -> Any:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            raise MtgUtilsError(f"{path.name} nicht lesbar.") from None

    def _deck_path(self, deck_id: str) -> Path | None:
        return self.root / DECK_DIR / f"{deck_id}.json" if _ID.match(deck_id) else None

    # --- Decks ---
    def all_decks(self) -> list[dict[str, Any]]:
        """Alle lesbaren Decks mit Text und Sideboard, ohne Reihenfolge."""
        folder = self.root / DECK_DIR
        decks = []
        for path in folder.glob("*.json") if folder.is_dir() else ():
            try:
                deck = self._read(path)
            except MtgUtilsError:
                continue
            if isinstance(deck, dict) and "id" in deck:
                decks.append(deck)
        return decks

    def list_decks(self) -> list[dict[str, Any]]:
        decks = [{k: deck.get(k) for k in ("id", "name", "updated")} for deck in self.all_decks()]
        return sorted(decks, key=lambda d: d["updated"] or "", reverse=True)

    def get_deck(self, deck_id: str) -> dict[str, Any] | None:
        path = self._deck_path(deck_id)
        deck = self._read(path) if path else None
        return deck if isinstance(deck, dict) else None

    def create_deck(self, name: str, text: str, commander: str | None = None) -> dict[str, Any]:
        deck = {"id": uuid.uuid4().hex[:12], "name": name, "text": text, "blacklist": [], "updated": _now()}
        if commander:
            deck["commander"] = commander
        self._write(self.root / DECK_DIR / f"{deck['id']}.json", deck)
        return deck

    def update_deck(self, deck_id: str, **fields: Any) -> dict[str, Any] | None:
        with self.lock:
            deck = self.get_deck(deck_id)
            if deck is None:
                return None
            deck.update(fields, updated=_now())
            self._write(self._deck_path(deck_id), deck)  # type: ignore[arg-type]
            return deck

    def delete_deck(self, deck_id: str) -> bool:
        path = self._deck_path(deck_id)
        if path is None or not path.exists():
            return False
        path.unlink()
        return True

    # --- Blacklist (für alle Decks) ---
    def blacklist(self) -> list[str] | None:
        """Eigene Liste oder `None` für die Standardliste."""
        data = self._read(self.root / BLACKLIST_FILE)
        return data if isinstance(data, list) else None

    def treatment_blacklist(self) -> list[str]:
        """Ausgeblendete Treatments (Schlüssel) in der Treatments-Ansicht, für alle Sets."""
        data = self._read(self.root / TREATMENT_BLACKLIST_FILE)
        return [x for x in data if isinstance(x, str)] if isinstance(data, list) else []

    def set_treatment_blacklist(self, keys: list[str]) -> None:
        self._write(self.root / TREATMENT_BLACKLIST_FILE, keys)

    def set_blacklist(self, patterns: list[str] | None) -> None:
        path = self.root / BLACKLIST_FILE
        if patterns is None:
            path.unlink(missing_ok=True)
        else:
            self._write(path, patterns)
