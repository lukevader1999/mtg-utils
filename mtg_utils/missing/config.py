"""URLs, Spaltennamen und Texte."""

SEARCH_URL = "https://api.scryfall.com/cards/search"
DELAY_SECONDS = 0.1

# Frontmatter-Eigenschaften der Notiz
SET_PROPERTY = "missing-set"
COLLECTION_PROPERTY = "collection-file"

DEFAULT_RARITIES = ("mythic", "rare")
# Reihenfolge der Abschnitte; Überschrift ist die großgeschriebene Seltenheit
RARITY_ORDER = ("mythic", "rare", "uncommon", "common", "special", "bonus")

NAME_COLUMN = "Name"
BUY_COLUMN = "Kaufen"
BUY_MARK = "x"  # Vorgabe für neue Karten
TREND_COLUMN = "Preis Trend"
PRICE_PATTERN = r"(\d+),(\d{2}) €"

TOTAL_TEMPLATE = "*Trend-Summe: markiert {marked}, alle fehlenden {all}*"
TOTAL_MISSING_TEMPLATE = "{total} (ohne Preis: {count})"
TOTAL_PATTERN = r"\*Trend-Summe: markiert .*, alle fehlenden .*\*"
STATUS_TEMPLATE = "*Set {set}: {owned} von {total} vorhanden, {missing} fehlen*"
STATUS_PATTERN = r"\*Set \S+: \d+ von \d+ vorhanden, \d+ fehlen\*"

EXPORT_SUFFIX = "-wants.txt"
