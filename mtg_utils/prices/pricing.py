"""Preisermittlung und Formatierung (ohne Netzwerkzugriff)."""

from collections.abc import Iterable
from urllib.parse import quote

from . import config
from .catalog import Catalog
from .models import PriceGuide, RowValues


def minimum(values: Iterable[object]) -> float | None:
    """Kleinster gültiger Wert; null, fehlend und <= 0 zählen nicht."""
    valid = [
        v
        for v in values
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0
    ]
    return min(valid, default=None)


def format_price(value: float | None) -> str:
    if value is None:
        return config.NO_PRICE_TEXT
    return f"{value:.2f}".replace(".", ",") + " €"


def card_link(name: str) -> str:
    url = config.CARD_URL_TEMPLATE.format(name=quote(name, safe=""))
    return f"[{config.LINK_TEXT}]({url})"


def lookup(name: str, catalog: Catalog, guide: PriceGuide) -> RowValues:
    match = catalog.find(name)
    if match is None:
        text = config.NOT_FOUND_TEXT.format(name=name)
        return RowValues(found=False, low=text, trend=text, link="")
    prices = [guide.prices[i] for i in match.product_ids if i in guide.prices]
    return RowValues(
        found=True,
        low=format_price(minimum(p.low for p in prices)),
        trend=format_price(minimum(p.trend for p in prices)),
        link=card_link(match.name),
    )
