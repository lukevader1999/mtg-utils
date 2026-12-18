"""Umgebungsvariablen für den Betrieb im Container; ohne Variablen gilt das Projektverhalten."""

import os
from pathlib import Path

from .errors import MtgUtilsError

PROJECT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR_VAR = "MTG_UTILS_DATA_DIR"
CACHE_DIR_VAR = "MTG_UTILS_CACHE_DIR"
HOST_VAR = "MTG_UTILS_HOST"
PORT_VAR = "MTG_UTILS_PORT"


def _path(variable: str, default: Path) -> Path:
    value = os.environ.get(variable, "").strip()
    return Path(value) if value else default


def data_dir() -> Path:
    """Sammlungen; die Web-Daten liegen in `<data_dir>/web`."""
    return _path(DATA_DIR_VAR, PROJECT_DIR / "data")


def cache_dir() -> Path:
    return _path(CACHE_DIR_VAR, PROJECT_DIR / ".cache")


def host(default: str) -> str:
    return os.environ.get(HOST_VAR, "").strip() or default


def port(default: int) -> int:
    value = os.environ.get(PORT_VAR, "").strip()
    if not value:
        return default
    try:
        number = int(value)
    except ValueError:
        number = -1
    if not 0 <= number <= 65535:
        raise MtgUtilsError(f"{PORT_VAR}='{value}' ist kein gültiger Port (0–65535).")
    return number


def ensure_dir(path: Path, variable: str) -> Path:
    """Ordner anlegen, falls er fehlt; bei Fehlschlag Abbruch mit klarer Meldung."""
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise MtgUtilsError(f"{variable}: '{path}' ist nicht nutzbar ({error}).") from None
    if not os.access(path, os.R_OK | os.W_OK):
        raise MtgUtilsError(f"{variable}: '{path}' ist nicht les- und beschreibbar.")
    return path
