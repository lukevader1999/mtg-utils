"""Grenzen, Standardwerte und Texte der Web-Oberfläche."""

from pathlib import Path

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000

MAX_BODY_BYTES = 1_000_000
MAX_UPLOAD_BYTES = 20_000_000  # Sammlung hochladen (`PUT /api/collection`)
MAX_CARDS = 500

# Textliste: `2 Sol Ring`, `2x Sol Ring`, `Sol Ring`; Zusätze wie `(C21) 263` entfallen
LIST_IGNORED_PREFIXES = ("//", "#")

# Ablage der gespeicherten Decks und der Blacklist (Ordner `data/` ist in .gitignore)
DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "web"
MAX_NAME_LENGTH = 100
MAX_PATTERNS = 500
MAX_PATTERN_LENGTH = 100
DEFAULT_DECK_NAME = "Unbenannt"

# Übersicht fürs Deckbauen: Kategorien mit Richtwert für ein Commander-Deck (100 Karten).
# `tags`: Scryfall-Oracle-Tags (Slugs, Kind-Tags zählen mit), `type`: Kartentyp (Wort in der
# Typzeile). `min`/`max`: Zielbereich, `None` = nur zählen. Je Deck anpassbar (im Browser).
DEFAULT_CATEGORIES = (
    {"name": "Länder", "tags": [], "type": "Land", "min": 36, "max": 38},
    {"name": "Ramp", "tags": ["ramp"], "type": "", "min": 10, "max": 12},
    {"name": "Karten ziehen", "tags": ["draw"], "type": "", "min": 10, "max": 12},
    {"name": "Punktuelle Removal", "tags": ["spot-removal"], "type": "", "min": 8, "max": 10},
    {"name": "Board Wipes", "tags": ["sweeper"], "type": "", "min": 2, "max": 4},
    {"name": "Schutz", "tags": ["protection", "protects-creature"], "type": "", "min": 3, "max": 5},
    {"name": "Recursion", "tags": ["recursion"], "type": "", "min": 3, "max": 5},
    {"name": "Tutoren", "tags": ["tutor"], "type": "", "min": None, "max": None},
)
CARD_CACHE_FILE = "web_cards.json"  # in .cache/, 24 Stunden gültig
PRINT_CACHE_FILE = "web_prints.json"  # in .cache/: Drucke der Sammlung, 7 Tage gültig
ORACLE_CACHE_FILE = "web_oracles.json"  # in .cache/: Karten der Tag-Ansicht nach oracle_id, 7 Tage gültig
MAX_CATEGORIES = 30
MAX_CATEGORY_NAME = 60
MAX_CATEGORY_TAGS = 30
MAX_TARGET = 200

EDHREC_DIR = "edhrec"  # im Datenordner: Rohdaten je Commander, werden nie automatisch gelöscht
PRECONS_DIR = "precons"  # im Datenordner: Kartennamen je Precon, ändern sich nicht
CARDMARKET_PRODUCT_URL = "https://www.cardmarket.com/en/Magic/Products?idProduct={id}"
SETS_DIR = "sets"  # in .cache/: Drucke je Set, 24 Stunden gültig
