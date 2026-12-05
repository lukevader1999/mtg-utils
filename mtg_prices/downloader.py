"""Download und Cache."""

import json
import os
import tempfile
import time
import urllib.request
from collections.abc import Callable
from http.client import HTTPException
from pathlib import Path
from typing import Any, TypeVar

from . import config
from .models import MtgPricesError

T = TypeVar("T")


def _read(path: Path, parse: Callable[[Any], T]) -> T:
    try:
        with path.open("rb") as file:
            data = json.load(file)
    except ValueError:
        raise MtgPricesError(f"Ungültiges JSON in {path.name}.") from None
    return parse(data)


def _download(url: str, target: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT})
    try:
        with urllib.request.urlopen(
            request, timeout=config.DOWNLOAD_TIMEOUT_SECONDS
        ) as response:
            target.write_bytes(response.read())
    except (OSError, HTTPException) as error:
        raise MtgPricesError(f"Download fehlgeschlagen: {url} ({error})") from None


def _is_fresh(path: Path) -> bool:
    try:
        age = time.time() - path.stat().st_mtime
    except FileNotFoundError:
        return False
    return age < config.CACHE_MAX_AGE_SECONDS


def load(
    url: str,
    filename: str,
    parse: Callable[[Any], T],
    refresh: bool = False,
    cache_dir: Path = config.CACHE_DIR,
) -> T:
    """Datei aus dem Cache lesen oder neu laden. Nur gültige Daten werden gecacht."""
    cached = cache_dir / filename
    if not refresh and _is_fresh(cached):
        try:
            return _read(cached, parse)
        except MtgPricesError:
            pass  # beschädigter Cache: neu laden

    cache_dir.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(dir=cache_dir, suffix=".tmp")
    os.close(handle)
    temp = Path(temp_name)
    try:
        _download(url, temp)
        result = _read(temp, parse)
        os.replace(temp, cached)
    finally:
        temp.unlink(missing_ok=True)
    return result
