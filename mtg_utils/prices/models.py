"""Datenklassen."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class CardMatch:
    name: str
    """Name, wie er im Katalog steht."""
    product_ids: tuple[int, ...]


@dataclass(frozen=True)
class ProductPrice:
    low: float | None
    trend: float | None
    low_foil: float | None = None
    trend_foil: float | None = None


@dataclass(frozen=True)
class PriceGuide:
    created: date
    prices: dict[int, ProductPrice]
