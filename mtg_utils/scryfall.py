"""Gemeinsamer Zugang zur Scryfall-API: Anfrage, Fehlerbehandlung, URL-Bereinigung."""

import json
import urllib.error
import urllib.request
from http.client import HTTPException
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .errors import MtgUtilsError

USER_AGENT = "mtg-utils/0.2"
TIMEOUT_SECONDS = 30
# Suche mehrerer Karten nach Namen
SCRYFALL_URL = "https://api.scryfall.com/cards/collection"
BATCH_SIZE = 75
# Eine Karte per unscharfem Namen
NAMED_URL = "https://api.scryfall.com/cards/named?fuzzy="
DELAY_SECONDS = 0.5


def request_json(url: str, payload: dict[str, Any] | None = None, not_found: str = "") -> Any:
    """GET, mit `payload` POST. `not_found` ist die Meldung bei HTTP 404."""
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404 and not_found:
            raise MtgUtilsError(not_found) from None
        if error.code == 400:  # Scryfall erklärt, was am Suchausdruck nicht stimmt
            try:
                details = json.load(error).get("details")
            except (OSError, ValueError, AttributeError):
                details = None
            if isinstance(details, str) and details:
                raise MtgUtilsError(f"Scryfall: {details}") from None
        raise MtgUtilsError(f"Scryfall nicht erreichbar ({error}).") from None
    except (OSError, HTTPException) as error:
        raise MtgUtilsError(f"Scryfall nicht erreichbar ({error}).") from None
    except ValueError:
        raise MtgUtilsError("Scryfall: ungültiges JSON.") from None


def clean_url(url: str) -> str:
    """URL ohne `utm_`-Parameter."""
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if not k.startswith("utm_")]
    return urlunsplit(parts._replace(query=urlencode(query)))
