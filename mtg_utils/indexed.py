"""Abfragen aus dem Kartenindex, mit Rückfall auf die Scryfall-API für Fehlgriffe und solange der Index fehlt."""

import threading
import time
from collections.abc import Callable, Iterable
from typing import Any

from . import cards as card_search
from . import scryfall
from .cardindex import CardIndex
from .cards import Card
from .names import match_key, query_name
from .web import browse

PrintKey = tuple[str, ...]


class _Pacer:
    """Hält zwischen API-Abrufen den Scryfall-Abstand ein (Index-Treffer brauchen keine Pause)."""

    def __init__(self) -> None:
        self._last, self._lock = 0.0, threading.Lock()

    def wait(self) -> None:
        with self._lock:
            pause = self._last + scryfall.DELAY_SECONDS - time.monotonic()
            if pause > 0:
                time.sleep(pause)
            self._last = time.monotonic()


def cards(index: CardIndex, fallback: Callable[[Iterable[str]], dict[str, Card]] = card_search.fetch):
    """Kartenabfrage nach Namen (`CardLookup`): Index zuerst, Rest über die API."""
    pacer = _Pacer()

    def fetch(names: Iterable[str]) -> dict[str, Card]:
        names = list(names)
        found: dict[str, Card] = {}
        if index.ready:
            by_name = index.by_names(query_name(n) for n in names)
            for data in by_name.values():
                card = card_search._card(data)
                found[match_key(card.name)] = card
        missing = [n for n in names if match_key(n) not in found]
        if missing:
            if index.ready:
                index.refresh_on_miss()
            pacer.wait()
            found.update(fallback(missing))
        return found

    return fetch


def named(index: CardIndex, fallback: Callable[[str], Card] = card_search.fetch_named) -> Callable[[str], Card]:
    """Eine Karte per Name: genauer Treffer aus dem Index, sonst unscharfe Suche der API."""
    def fetch(query: str) -> Card:
        if index.ready:
            data = index.by_names([query_name(query)]).get(query_name(query).strip().lower())
            if data:
                return card_search._card(data)
        return fallback(query)

    return fetch


def _lookup(
    index: CardIndex, keys: list[PrintKey], query: Callable[[list[PrintKey]], dict[PrintKey, dict[str, Any]]],
    fallback: Callable[[list[PrintKey]], dict[PrintKey, dict[str, Any]]], pacer: _Pacer,
) -> dict[PrintKey, dict[str, Any]]:
    found = query(keys) if index.ready else {}
    missing = [k for k in keys if k not in found]
    if missing:
        if index.ready:
            index.refresh_on_miss()
        pacer.wait()
        found.update(fallback(missing))
    return found


def prints(index: CardIndex, fallback=browse.fetch_prints):
    """Drucke nach (Set, Sammlernummer) (`PrintLookup`)."""
    pacer = _Pacer()

    def query(keys: list[PrintKey]) -> dict[PrintKey, dict[str, Any]]:
        result = {}
        for (set_code, number), data in index.by_prints((k[0], k[1]) for k in keys).items():
            built = browse._print_data(data)
            result[(built["set"], built["number"].lower())] = built
        return result

    # Der Schlüssel der Aufrufer ist (Set, Nummer in Kleinschreibung); der Index kennt die Schreibweise der Karte.
    def fetch(keys: list[PrintKey]) -> dict[PrintKey, dict[str, Any]]:
        return _lookup(index, keys, query, fallback, pacer)

    return fetch


def oracles(index: CardIndex, fallback=browse.fetch_oracles):
    """Karten nach oracle_id (`PrintLookup` der Tag-Ansicht)."""
    pacer = _Pacer()

    def query(keys: list[PrintKey]) -> dict[PrintKey, dict[str, Any]]:
        result = {}
        for oracle_id, data in index.by_oracle_ids(k[0] for k in keys).items():
            built = browse._print_data(data)
            result[(built["oracle_id"].lower(),)] = built
        return result

    def fetch(keys: list[PrintKey]) -> dict[PrintKey, dict[str, Any]]:
        return _lookup(index, keys, query, fallback, pacer)

    return fetch
