"""Bulk-Datei der Oracle-Tags: URL über das Verzeichnis auflösen, laden, indizieren."""

from .. import cache, scryfall
from ..errors import MtgUtilsError
from . import config
from .index import TagIndex


def resolve_url() -> str:
    """Download-URL aus dem Bulk-Verzeichnis (sie ändert sich täglich)."""
    response = scryfall.request_json(config.BULK_DIRECTORY_URL)
    entries = response.get("data") if isinstance(response, dict) else None
    if not isinstance(entries, list):
        raise MtgUtilsError("Scryfall-Bulk-Verzeichnis: unerwartete Antwort.")
    for entry in entries:
        if isinstance(entry, dict) and entry.get("type") == config.BULK_TYPE:
            url = entry.get(config.BULK_URL_FIELD)
            if not isinstance(url, str) or not url:
                raise MtgUtilsError(
                    f"Scryfall-Bulk-Verzeichnis: Feld '{config.BULK_URL_FIELD}' fehlt."
                )
            return url
    raise MtgUtilsError(f"Scryfall-Bulk-Verzeichnis: kein Eintrag '{config.BULK_TYPE}'.")


def load_index(refresh: bool = False) -> TagIndex:
    return cache.load(
        resolve_url,
        config.CACHE_FILE,
        TagIndex.build,
        refresh,
        read=cache.read_jsonl_gz,
    )
