"""URLs, Spaltennamen, Texte und Cache-Einstellungen."""

from pathlib import Path

_BASE_URL = "https://downloads.s3.cardmarket.com/productCatalog"
CATALOG_URL = f"{_BASE_URL}/productList/products_singles_1.json"
PRICE_GUIDE_URL = f"{_BASE_URL}/priceGuide/price_guide_1.json"

CARD_URL_TEMPLATE = (
    "https://www.cardmarket.com/en/Magic/Products/Search?searchString={name}"
)

CACHE_DIR = Path(__file__).resolve().parents[2] / ".cache"
CACHE_MAX_AGE_SECONDS = 24 * 60 * 60
CATALOG_FILE = "products_singles_1.json"
PRICE_GUIDE_FILE = "price_guide_1.json"
DOWNLOAD_TIMEOUT_SECONDS = 60
USER_AGENT = "mtg-utils/0.2"

NAME_COLUMN = "Name"
OLD_PRICE_COLUMN = "Preis"
LOW_COLUMN = "Preis low"
TREND_COLUMN = "Preis Trend"
PRICE_PATTERN = r"(\d+),(\d{2}) €"
# Für eigene Notizen; angelegt wird der erste Name, falls keiner vorhanden ist
REMARKS_NAMES = ("Bemerkungen", "Bemerkung")
LINK_COLUMN = "Link"

LINK_TEXT = "Cardmarket"
NOT_FOUND_TEXT = 'Nichts gefunden zu "{name}"'
NO_PRICE_TEXT = "Kein Preis verfügbar"
STAND_TEMPLATE = "*Cardmarket-Preise, Stand: {date}*"
STAND_PATTERN = r"\*Cardmarket-Preise, Stand: \d{2}\.\d{2}\.\d{4}\*"
