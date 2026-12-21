"""Lokaler Kartenindex aus dem Scryfall-Bulk `all_cards` (SQLite), siehe specs/data-sources.md 3.3b."""

import gzip
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.request
from collections.abc import Callable, Iterable, Iterator
from contextlib import closing
from http.client import HTTPException
from pathlib import Path
from typing import Any

from . import cache, scryfall
from .errors import MtgUtilsError
from .tags import config as bulk_config

BULK_TYPE = "all_cards"
INDEX_FILE = "cards.sqlite"
DOWNLOAD_FILE = "all_cards.jsonl.gz"
LANGUAGES = ("en", "de")
MAX_AGE_SECONDS = 7 * 24 * 60 * 60
MISS_RETRY_SECONDS = 24 * 60 * 60
DOWNLOAD_TIMEOUT_SECONDS = 60
BATCH_ROWS = 5000
SCHEMA_VERSION = "1"
FANCY_FRAME_EFFECTS = {"showcase", "extendedart", "inverted", "shatteredglass", "colorshifted"}
ODD_SET_TYPES = ("memorabilia", "funny", "token", "minigame", "box", "spellbook", "treasure_chest")  # z. B. Secret Lair
NEUTRAL_PROMO_TYPES = {"universesbeyond"}  # kennzeichnet nur das Franchise, nicht die Ausführung

# Nur diese Felder landen im Index (alles andere wird verworfen).
KEPT_FIELDS = (
    "id", "oracle_id", "name", "printed_name", "lang", "set", "set_name", "set_type", "released_at",
    "collector_number", "rarity", "type_line", "mana_cost", "cmc", "colors", "color_identity",
    "oracle_text", "scryfall_uri", "cardmarket_id", "border_color", "frame_effects", "promo_types",
    "finishes", "full_art", "textless", "image_uris", "card_faces", "prices", "edhrec_rank",
    "digital", "games", "layout", "promo", "variation", "legalities", "produced_mana",
)

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE cards (
    id TEXT NOT NULL, oracle_id TEXT NOT NULL, name_key TEXT NOT NULL, front_key TEXT NOT NULL,
    printed_key TEXT NOT NULL, lang TEXT NOT NULL, "set" TEXT NOT NULL, collector_number TEXT NOT NULL,
    released_at TEXT NOT NULL, cardmarket_id INTEGER NOT NULL, data TEXT NOT NULL
);
"""
INDEXES = (
    "CREATE INDEX cards_oracle ON cards (oracle_id)",
    'CREATE INDEX cards_print ON cards ("set", collector_number, lang)',
    "CREATE INDEX cards_name ON cards (name_key)",
    "CREATE INDEX cards_front ON cards (front_key)",
    "CREATE INDEX cards_printed ON cards (printed_key)",
    "CREATE INDEX cards_cardmarket ON cards (cardmarket_id)",
)


def resolve_entry() -> dict[str, str]:
    """Eintrag `all_cards` aus dem Bulk-Verzeichnis: `{"url", "updated_at"}` (die URL ändert sich täglich)."""
    response = scryfall.request_json(bulk_config.BULK_DIRECTORY_URL)
    entries = response.get("data") if isinstance(response, dict) else None
    if not isinstance(entries, list):
        raise MtgUtilsError("Scryfall-Bulk-Verzeichnis: unerwartete Antwort.")
    for entry in entries:
        if isinstance(entry, dict) and entry.get("type") == BULK_TYPE:
            url = entry.get(bulk_config.BULK_URL_FIELD)
            if not isinstance(url, str) or not url:
                raise MtgUtilsError(f"Scryfall-Bulk-Verzeichnis: Feld '{bulk_config.BULK_URL_FIELD}' fehlt.")
            return {"url": url, "updated_at": str(entry.get("updated_at") or "")}
    raise MtgUtilsError(f"Scryfall-Bulk-Verzeichnis: kein Eintrag '{BULK_TYPE}'.")


def download_file(url: str, target: Path) -> None:
    """Datei streamen, nie ganz in den Speicher laden (die Datei hat mehrere hundert MB)."""
    request = urllib.request.Request(url, headers={"User-Agent": cache.USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response, target.open("wb") as out:
            shutil.copyfileobj(response, out, 1024 * 1024)
    except (OSError, HTTPException) as error:
        raise MtgUtilsError(f"Download fehlgeschlagen: {url} ({error})") from None


def _lines(path: Path) -> Iterator[dict[str, Any]]:
    try:
        with gzip.open(path, "rt", encoding="utf-8") as file:
            for number, line in enumerate(file, start=1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    raise MtgUtilsError(f"Ungültiges JSON in {path.name}, Zeile {number}.") from None
                if not isinstance(row, dict):
                    raise MtgUtilsError(f"{path.name}, Zeile {number}: JSON-Objekt erwartet.")
                yield row
    except (gzip.BadGzipFile, EOFError, UnicodeDecodeError, OSError) as error:
        raise MtgUtilsError(f"{path.name} nicht lesbar ({error}).") from None


def _record(card: dict[str, Any]) -> tuple[Any, ...] | None:
    """Zeile für die Tabelle, `None` für Karten, die der Index nicht aufnimmt."""
    if card.get("lang") not in LANGUAGES:
        return None
    faces = card.get("card_faces") or [{}]
    oracle_id = str(card.get("oracle_id") or (faces[0] or {}).get("oracle_id") or "")
    try:
        name, set_code = str(card["name"]), str(card["set"]).lower()
        number, identifier = str(card["collector_number"]), str(card["id"])
    except KeyError:
        return None
    kept = {key: card[key] for key in KEPT_FIELDS if key in card}
    kept["oracle_id"], kept["set"] = oracle_id, set_code
    return (
        identifier, oracle_id, name.lower(), name.split(" // ")[0].lower(),
        str(card.get("printed_name") or "").lower(), str(card["lang"]), set_code, number,
        str(card.get("released_at") or ""), int(card.get("cardmarket_id") or 0),
        json.dumps(kept, ensure_ascii=False, separators=(",", ":")),
    )


def build(rows: Iterable[dict[str, Any]], target: Path, updated_at: str = "", now: float | None = None) -> int:
    """Index in eine neue Datei schreiben (`target` darf nicht existieren). Rückgabe: Zeilenzahl."""
    target.unlink(missing_ok=True)
    count = 0
    with closing(sqlite3.connect(target)) as db:
        db.execute("PRAGMA journal_mode = OFF")
        db.execute("PRAGMA synchronous = OFF")
        db.executescript(SCHEMA)
        batch: list[tuple[Any, ...]] = []
        for card in rows:
            record = _record(card)
            if record is None:
                continue
            batch.append(record)
            if len(batch) >= BATCH_ROWS:
                db.executemany("INSERT INTO cards VALUES (?,?,?,?,?,?,?,?,?,?,?)", batch)
                count, batch = count + len(batch), []
        if batch:
            db.executemany("INSERT INTO cards VALUES (?,?,?,?,?,?,?,?,?,?,?)", batch)
            count += len(batch)
        if not count:
            raise MtgUtilsError("Die Kartendatei enthält keine verwertbaren Karten.")
        for statement in INDEXES:
            db.execute(statement)
        built = time.time() if now is None else now
        db.executemany("INSERT INTO meta VALUES (?, ?)", [
            ("schema", SCHEMA_VERSION), ("built_at", str(built)), ("updated_at", updated_at),
            ("checked_at", str(built)), ("rows", str(count)),
        ])
        db.commit()
    return count


def _number_key(number: str) -> tuple[int, str]:
    match = re.match(r"\d+", number)
    return (int(match.group()) if match else 10**9, number)


class CardIndex:
    """Kartenindex: lesen aus SQLite, Neuaufbau bei Bedarf (siehe `ensure`).

    `resolve` und `download` sind austauschbar, damit Tests ohne Netz laufen.
    """

    def __init__(
        self,
        path: Path | None = None,
        resolve: Callable[[], dict[str, str]] = resolve_entry,
        download: Callable[[str, Path], None] = download_file,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.path = path or cache.CACHE_DIR / INDEX_FILE
        self._resolve, self._download, self._clock = resolve, download, clock
        self._lock = threading.Lock()
        self._state, self._error = "idle", ""
        self._last_miss = 0.0

    # --- Zustand -------------------------------------------------------------------------------

    def _meta(self) -> dict[str, str]:
        if not self.path.is_file():
            return {}
        try:
            with closing(sqlite3.connect(self.path)) as db:
                return dict(db.execute("SELECT key, value FROM meta"))
        except sqlite3.Error:
            return {}

    def status(self) -> dict[str, Any]:
        """`state`: `missing`, `loading`, `ready`, `stale` (abgelaufen, Quelle nicht erreichbar) oder `error`."""
        meta = self._meta()
        built = float(meta["built_at"]) if "built_at" in meta else None
        state = self._state
        if state in ("idle", "error") and built is not None:
            state = "ready" if state == "idle" else "stale"
        elif state == "idle":
            state = "missing"
        return {"state": state, "error": self._error, "updated_at": meta.get("updated_at", ""),
                "rows": int(meta.get("rows") or 0), "built_at": built}

    @property
    def ready(self) -> bool:
        return self.status()["state"] in ("ready", "stale") or (self._state == "loading" and self.path.is_file())

    # --- Aufbau --------------------------------------------------------------------------------

    def ensure(self, refresh: bool = False, on_miss: bool = False) -> bool:
        """Index bei Bedarf bauen oder erneuern. Rückgabe: `True`, wenn neu gebaut wurde.

        Neu gebaut wird, wenn er fehlt, mit `refresh`, nach 7 Tagen oder bei `on_miss` (höchstens
        einmal je 24 h) — aber nur, wenn das Verzeichnis eine neuere Datei meldet (außer bei `refresh`).
        Ist die Quelle nicht erreichbar und es gibt einen alten Index, gilt dieser weiter.
        """
        with self._lock:
            meta = self._meta()
            now = self._clock()
            if meta and not refresh:
                if on_miss:
                    if now - self._last_miss < MISS_RETRY_SECONDS:
                        return False
                    self._last_miss = now
                elif now - float(meta.get("built_at", 0)) < MAX_AGE_SECONDS:
                    return False
            self._state = "loading"
            try:
                entry = self._resolve()
                if meta and not refresh and entry["updated_at"] and entry["updated_at"] <= meta.get("updated_at", ""):
                    self._touch(now)
                    self._state, self._error = "idle", ""
                    return False
                self._rebuild(entry)
            except MtgUtilsError as error:
                self._state, self._error = "error", str(error)
                if meta:
                    print(f"Hinweis: Kartenindex nicht erneuert, alter Stand bleibt ({error})", file=sys.stderr, flush=True)
                    return False
                raise
            self._state, self._error = "idle", ""
            return True

    def _touch(self, now: float) -> None:
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE meta SET value = ? WHERE key = 'built_at'", (str(now),))
            db.commit()

    def _rebuild(self, entry: dict[str, str]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        os.close(handle)
        download = Path(name)
        built = self.path.with_suffix(".sqlite.tmp")
        try:
            self._download(entry["url"], download)
            build(_lines(download), built, entry.get("updated_at", ""), self._clock())
            os.replace(built, self.path)
        except sqlite3.Error as error:
            raise MtgUtilsError(f"Kartenindex nicht schreibbar ({error}).") from None
        finally:
            download.unlink(missing_ok=True)
            built.unlink(missing_ok=True)

    def start(self, refresh: bool = False) -> threading.Thread:
        """Index im Hintergrund bauen; Fehler stehen in `status()`."""
        def run() -> None:
            try:
                self.ensure(refresh)
            except MtgUtilsError as error:
                print(f"Fehler: Kartenindex: {error}", file=sys.stderr, flush=True)

        self._state = "loading" if not self.path.is_file() else self._state
        thread = threading.Thread(target=run, name="cardindex", daemon=True)
        thread.start()
        return thread

    def refresh_on_miss(self) -> None:
        """Nach einem Fehlgriff (Karte oder Set fehlt) im Hintergrund erneuern, höchstens einmal je 24 h."""
        if self._lock.locked():
            return

        def run() -> None:
            try:
                self.ensure(on_miss=True)
            except MtgUtilsError as error:
                print(f"Fehler: Kartenindex: {error}", file=sys.stderr, flush=True)

        threading.Thread(target=run, name="cardindex-miss", daemon=True).start()

    # --- Abfragen ------------------------------------------------------------------------------

    def _query(self, sql: str, args: Iterable[Any] = ()) -> list[tuple[Any, ...]]:
        if not self.path.is_file():
            raise MtgUtilsError("Der Kartenindex wird noch aufgebaut.")
        try:
            with closing(sqlite3.connect(f"file:{self.path.as_posix()}?mode=ro", uri=True)) as db:
                return db.execute(sql, list(args)).fetchall()
        except sqlite3.Error as error:
            raise MtgUtilsError(f"Kartenindex nicht lesbar ({error}).") from None

    @staticmethod
    def _data(rows: Iterable[tuple[Any, ...]]) -> list[dict[str, Any]]:
        return [json.loads(row[0]) for row in rows]

    @staticmethod
    def _fancy(card: dict[str, Any]) -> bool:
        """Sonderausführung: Showcase, Extended Art, Full Art, Textless oder Promo-Art (außer „Universes Beyond“)."""
        return bool(
            set(card.get("frame_effects") or ()) & FANCY_FRAME_EFFECTS or card.get("full_art") or card.get("textless")
            or set(card.get("promo_types") or ()) - NEUTRAL_PROMO_TYPES)

    @classmethod
    def _best(cls, cards: list[dict[str, Any]]) -> dict[str, Any]:
        """Der Standarddruck: Papier, kein Promo, schwarzer Rand, ohne Sonderausführung, neuester zuerst."""
        cards = sorted(cards, key=lambda c: str(c.get("released_at", "")), reverse=True)
        return min(cards, key=lambda c: (
            c.get("layout") == "art_series",  # Art-Karten teilen den Namen der echten Karte (Manawert 0), nie als Standarddruck
            bool(c.get("digital")), bool(c.get("promo")), c.get("border_color", "black") != "black",
            cls._fancy(c), bool(c.get("variation")), c.get("set_type") in ODD_SET_TYPES))

    def by_names(self, names: Iterable[str]) -> dict[str, dict[str, Any]]:
        """Beste englische Fassung je Name (Kleinschreibung → Karte); `A // B` auch über die Vorderseite."""
        found: dict[str, dict[str, Any]] = {}
        for name in dict.fromkeys(n.strip().lower() for n in names if n.strip()):
            rows = self._query(
                "SELECT data FROM cards WHERE lang = 'en' AND (name_key = ?1 OR front_key = ?1)", [name])
            if rows:
                found[name] = self._best(self._data(rows))
        return found

    def by_oracle_ids(self, oracle_ids: Iterable[str]) -> dict[str, dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}
        for oracle_id in dict.fromkeys(oracle_ids):
            rows = self._query("SELECT data FROM cards WHERE lang = 'en' AND oracle_id = ?", [oracle_id])
            if rows:
                found[oracle_id] = self._best(self._data(rows))
        return found

    def by_prints(self, keys: Iterable[tuple[str, str]]) -> dict[tuple[str, str], dict[str, Any]]:
        """Englischer Druck je (Set, Collector Number)."""
        found: dict[tuple[str, str], dict[str, Any]] = {}
        for set_code, number in dict.fromkeys((s.lower(), str(n)) for s, n in keys):
            rows = self._query(
                'SELECT data FROM cards WHERE lang = \'en\' AND "set" = ? AND collector_number = ?',
                [set_code, number])
            if rows:
                found[(set_code, number)] = self._data(rows)[0]
        return found

    def set_prints(self, code: str) -> list[dict[str, Any]]:
        """Alle englischen Papier-Drucke eines Sets, nach Collector Number sortiert."""
        cards = self._data(self._query('SELECT data FROM cards WHERE lang = \'en\' AND "set" = ?', [code.lower()]))
        cards = [c for c in cards if not c.get("digital")]
        return sorted(cards, key=lambda c: _number_key(str(c.get("collector_number", ""))))

    def lands(self) -> list[dict[str, Any]]:
        """Alle englischen Papier-Drucke von Karten mit der Art Land (für den Landkatalog)."""
        return self._data(self._query(
            "SELECT data FROM cards WHERE lang = 'en' AND json_extract(data, '$.type_line') LIKE '%Land%' "
            "AND COALESCE(json_extract(data, '$.digital'), 0) = 0"))

    def by_cardmarket_id(self, cardmarket_id: int) -> dict[str, Any] | None:
        rows = self._query("SELECT data FROM cards WHERE lang = 'en' AND cardmarket_id = ? LIMIT 1", [cardmarket_id])
        return self._data(rows)[0] if rows else None

    def sets(self) -> list[dict[str, Any]]:
        """Papier-Sets aus den Karten: Code, Name, Art, Datum, Anzahl; neueste zuerst."""
        rows = self._query(
            'SELECT "set", COUNT(*), MAX(released_at), MIN(data) FROM cards WHERE lang = \'en\' '
            "AND COALESCE(json_extract(data, '$.digital'), 0) = 0 GROUP BY \"set\"")
        sets = []
        for code, count, released, data in rows:
            card = json.loads(data)
            sets.append({"code": code, "name": card.get("set_name", ""), "kind": card.get("set_type", ""),
                         "released": released, "count": count})
        return sorted(sets, key=lambda s: (s["released"], s["code"]), reverse=True)

    def search_printed(self, text: str, limit: int = 50) -> list[dict[str, Any]]:
        """Karten, deren gedruckter (z. B. deutscher) Name `text` enthält; liefert die englische Fassung."""
        text = text.strip().lower()
        if not text:
            return []
        escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = self._query(
            "SELECT DISTINCT oracle_id FROM cards WHERE printed_key LIKE ? ESCAPE '\\' LIMIT ?",
            [f"%{escaped}%", limit])
        return list(self.by_oracle_ids(r[0] for r in rows).values())
