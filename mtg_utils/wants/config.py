"""URLs, Spaltennamen, Typreihenfolge und Texte."""

SCRYFALL_URL = "https://api.scryfall.com/cards/collection"
USER_AGENT = "mtg-utils/0.2"
BATCH_SIZE = 75
DELAY_SECONDS = 0.5
TIMEOUT_SECONDS = 30

# Frontmatter-Eigenschaft der Notiz mit dem Pfad zur gespeicherten Wishlist-Seite
PAGE_PROPERTY = "wants-page"

AMOUNT_COLUMN = "Anzahl"
NAME_COLUMN = "Name"
FUNCTION_COLUMN = "Funktion"
# Spalten von `prices`: bleiben erhalten, zählen aber nicht als eigener Eintrag
PRICE_COLUMNS = ("Preis", "Preis low", "Preis Trend", "Link")

TYPE_ORDER = (
    "Land",
    "Creature",
    "Planeswalker",
    "Instant",
    "Sorcery",
    "Artifact",
    "Enchantment",
    "Battle",
)
OTHER_GROUP = "Sonstiges"
REMOVED_GROUP = "Nicht mehr auf der Wishlist"

# Trend-Summe oben in der Notiz; die Preise stammen aus den Spalten von `prices`
TREND_COLUMN = "Preis Trend"
PRICE_PATTERN = r"(\d+),(\d{2}) €"
TOTAL_TEMPLATE = "*Wishlist Trend-Summe: {total}*"
TOTAL_MISSING_TEMPLATE = "{total}, ohne {count} Karten ohne Preis"
TOTAL_PATTERN = r"\*Wishlist Trend-Summe: .*\*"
# Stand-Zeile von `prices`; die Summe steht darunter
STAND_PATTERN = r"\*Cardmarket-Preise, Stand: \d{2}\.\d{2}\.\d{4}\*"

# Marken früherer Versionen; werden beim nächsten Lauf entfernt
OLD_MARKER_PATTERN = r"%% mtg-wants:(?:start \w+|end) %%"
