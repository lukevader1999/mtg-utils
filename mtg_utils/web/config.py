"""Grenzen, Standardwerte und Texte der Web-Oberfläche."""

from .. import env

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000

MAX_BODY_BYTES = 1_000_000
MAX_UPLOAD_BYTES = 20_000_000  # Sammlung hochladen (`PUT /api/collection`)
MAX_CARDS = 500

# Textliste: `2 Sol Ring`, `2x Sol Ring`, `Sol Ring`; Zusätze wie `(C21) 263` entfallen
LIST_IGNORED_PREFIXES = ("//", "#")

# Ablage der gespeicherten Decks und der Blacklist (Ordner `data/` ist in .gitignore)
DATA_DIR = env.data_dir() / "web"
MAX_NAME_LENGTH = 100
MAX_PATTERNS = 500
MAX_PATTERN_LENGTH = 100
DEFAULT_DECK_NAME = "Unbenannt"

# Deck-Analyse: Kategorien, die nur gezählt werden.
# `tags`: Scryfall-Oracle-Tags (Slugs, Kind-Tags zählen mit), `type`: Kartentyp (Wort in der
# Typzeile). Je Deck anpassbar (im Browser).
DEFAULT_CATEGORIES = (
    {"name": "Länder", "tags": [], "type": "Land"},
    {"name": "Ramp", "tags": ["ramp"], "type": ""},
    {"name": "Karten ziehen", "tags": ["draw"], "type": ""},
    {"name": "Punktuelle Removal", "tags": ["spot-removal"], "type": ""},
    {"name": "Board Wipes", "tags": ["sweeper"], "type": ""},
    {"name": "Schutz", "tags": ["protection", "protects-creature"], "type": ""},
    {"name": "Recursion", "tags": ["recursion"], "type": ""},
    {"name": "Tutoren", "tags": ["tutor"], "type": ""},
)
MAX_CATEGORIES = 30
MAX_CATEGORY_NAME = 60
MAX_CATEGORY_TAGS = 30

EDHREC_DIR = "edhrec"  # im Datenordner: Rohdaten je Commander, werden nie automatisch gelöscht
PRECONS_DIR = "precons"  # im Datenordner: Kartennamen je Precon, ändern sich nicht
CARDMARKET_PRODUCT_URL = "https://www.cardmarket.com/en/Magic/Products?idProduct={id}"
CARDMARKET_SEARCH_URL = "https://www.cardmarket.com/en/Magic/Products/Search?searchString={name}"
