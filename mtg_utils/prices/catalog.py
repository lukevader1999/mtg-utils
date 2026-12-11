"""Produktkatalog und Price Guide einlesen, Index Name -> Produkt-IDs."""

import re
from collections import defaultdict
from datetime import date
from typing import Any

from ..errors import MtgUtilsError
from .models import CardMatch, PriceGuide, ProductPrice

_SLASH = re.compile(r" //? ")


def _normalize(name: str) -> str:
    return _SLASH.sub(" / ", name)


class Catalog:
    def __init__(self, products: list[tuple[int, str]]) -> None:
        self._exact: dict[str, list[int]] = defaultdict(list)
        self._normalized: dict[str, dict[str, list[int]]] = defaultdict(dict)
        self._front: dict[str, set[str]] = defaultdict(set)
        for product_id, name in products:
            self._exact[name].append(product_id)
        for name, ids in self._exact.items():
            key = _normalize(name)
            self._normalized[key][name] = ids
            front, slash, _ = key.partition(" / ")
            if slash:
                self._front[front].add(key)

    def find(self, name: str) -> CardMatch | None:
        """Exakt, dann `/` wie `//`, dann eindeutiger Vorderseitenname."""
        name = name.strip()
        if name in self._exact:
            return CardMatch(name, tuple(self._exact[name]))
        key = _normalize(name)
        if key not in self._normalized:
            fronts = self._front.get(name, set())
            if len(fronts) != 1:
                return None
            key = next(iter(fronts))
        variants = self._normalized[key]
        # Beide Schreibweisen gelten als dieselbe Karte. Für den Link zählt
        # die mit den meisten Drucken.
        main_name = max(variants, key=lambda n: len(variants[n]))
        return CardMatch(main_name, tuple(i for ids in variants.values() for i in ids))


def _entries(data: Any, key: str, label: str) -> list[Any]:
    if not isinstance(data, dict) or not isinstance(data.get(key), list) or not data[key]:
        raise MtgUtilsError(f"{label}: unerwartete Struktur, Liste '{key}' fehlt.")
    return data[key]


def parse_catalog(data: Any) -> Catalog:
    products: list[tuple[int, str]] = []
    for entry in _entries(data, "products", "Produktkatalog"):
        try:
            product_id, name = entry["idProduct"], entry["name"].strip()
        except (KeyError, TypeError, AttributeError):
            raise MtgUtilsError(
                "Produktkatalog: Eintrag ohne 'idProduct' oder 'name'."
            ) from None
        products.append((product_id, name))
    return Catalog(products)


def parse_price_guide(data: Any) -> PriceGuide:
    entries = _entries(data, "priceGuides", "Price Guide")
    try:
        created = date.fromisoformat(str(data["createdAt"])[:10])
    except (KeyError, ValueError):
        raise MtgUtilsError("Price Guide: 'createdAt' fehlt oder ist ungültig.") from None
    if not any(isinstance(e, dict) and "low" in e and "trend" in e for e in entries):
        raise MtgUtilsError("Price Guide: Felder 'low' und 'trend' fehlen.")
    try:
        prices = {
            e["idProduct"]: ProductPrice(e.get("low"), e.get("trend"), e.get("low-foil"), e.get("trend-foil"))
            for e in entries
        }
    except (KeyError, TypeError, AttributeError):
        raise MtgUtilsError("Price Guide: Eintrag ohne 'idProduct'.") from None
    return PriceGuide(created, prices)
