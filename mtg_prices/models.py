"""Datenklassen und Fehlertypen."""

from dataclasses import dataclass, field
from datetime import date


class MtgPricesError(Exception):
    """Fehler mit einer für die Nutzer verständlichen Meldung."""


@dataclass(frozen=True)
class CardMatch:
    name: str
    """Name, wie er im Katalog steht."""
    product_ids: tuple[int, ...]


@dataclass(frozen=True)
class ProductPrice:
    low: float | None
    trend: float | None


@dataclass(frozen=True)
class PriceGuide:
    created: date
    prices: dict[int, ProductPrice]


@dataclass(frozen=True)
class RowValues:
    """Fertige Zellinhalte einer Tabellenzeile (noch nicht maskiert)."""

    found: bool
    low: str
    trend: str
    link: str


@dataclass
class Stats:
    tables: int = 0
    found: int = 0
    not_found: list[str] = field(default_factory=list)
