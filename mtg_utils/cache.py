"""Gemeinsamer Download mit Cache: nur gültige Daten werden gecacht."""

import gzip
import json
import os
import tempfile
import time
import urllib.request
from collections.abc import Callable
from http.client import HTTPException
from pathlib import Path
from typing import Any, TypeVar

from .errors import MtgUtilsError

CACHE_DIR = Path(__file__).resolve().parents[1] / ".cache"
CACHE_MAX_AGE_SECONDS = 24 * 60 * 60
DOWNLOAD_TIMEOUT_SECONDS = 60
USER_AGENT = "mtg-utils/0.2"

T = TypeVar("T")


def read_json(path: Path) -> Any:
    try:
        with path.open("rb") as file:
            return json.load(file)
    except ValueError:
        raise MtgUtilsError(f"Ungültiges JSON in {path.name}.") from None
    except OSError as error:
        raise MtgUtilsError(f"{path.name} nicht lesbar ({error}).") from None


def read_jsonl_gz(path: Path) -> list[dict[str, Any]]:
    """gzip-komprimiertes JSONL: ein JSON-Objekt pro Zeile, leere Zeilen werden übersprungen."""
    rows: list[dict[str, Any]] = []
    try:
        with gzip.open(path, "rt", encoding="utf-8") as file:
            for number, line in enumerate(file, start=1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    raise MtgUtilsError(
                        f"Ungültiges JSON in {path.name}, Zeile {number}."
                    ) from None
                if not isinstance(row, dict):
                    raise MtgUtilsError(
                        f"{path.name}, Zeile {number}: JSON-Objekt erwartet."
                    )
                rows.append(row)
    except (gzip.BadGzipFile, EOFError, UnicodeDecodeError, ValueError, OSError) as error:
        raise MtgUtilsError(f"{path.name} nicht lesbar ({error}).") from None
    return rows


def _download(url: str, target: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
            target.write_bytes(response.read())
    except (OSError, HTTPException) as error:
        raise MtgUtilsError(f"Download fehlgeschlagen: {url} ({error})") from None


def _is_fresh(path: Path) -> bool:
    try:
        age = time.time() - path.stat().st_mtime
    except FileNotFoundError:
        return False
    return age < CACHE_MAX_AGE_SECONDS


def load(
    url: str | Callable[[], str],
    filename: str,
    parse: Callable[[Any], T],
    refresh: bool = False,
    cache_dir: Path | None = None,
    read: Callable[[Path], Any] = read_json,
) -> T:
    """Datei aus dem Cache lesen oder neu laden. Nur gültige Daten werden gecacht.

    `url` darf eine Funktion sein; sie wird nur bei einem echten Download aufgerufen.
    """
    if cache_dir is None:
        cache_dir = CACHE_DIR
    cached = cache_dir / filename
    if not refresh and _is_fresh(cached):
        try:
            return parse(read(cached))
        except MtgUtilsError:
            pass  # beschädigter Cache: neu laden

    cache_dir.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(dir=cache_dir, suffix=".tmp")
    os.close(handle)
    temp = Path(temp_name)
    try:
        _download(url() if callable(url) else url, temp)
        result = parse(read(temp))
        os.replace(temp, cached)
    finally:
        temp.unlink(missing_ok=True)
    return result
