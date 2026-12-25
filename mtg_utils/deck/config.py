"""Standard-Blacklist und Scryfall-Link der Tags."""

# Standard-Blacklist: Slugs oder Muster mit `*` (fnmatch). Sie beschreiben Namen, Reihen
# und Zählweisen statt Funktion.
DEFAULT_BLACKLIST = (
    "cycle",
    "cycle-*",
    "synergy-*",
    "card-names",
    "single-english-word-name",
    "eponymous",
    "namesake-spell",
    "unique-type-line",
    "alliteration",
    "meme",
    "fun-ruling",
    "activated-ability",
    "triggered-ability",
    "deprecated-card-types",
    "out-of-color-token",
    "*-set-s-mechanic",
    "white-effect",
    "blue-effect",
    "black-effect",
    "red-effect",
    "green-effect",
    "tapland",
    "conditional-tapland",
    "draft-signpost",
    "color-break",
)

# Filter auf die Farbidentität: `id<=rg` (farblos: `id<=c`)
# Sortiert nach EDHREC-Rang (beliebteste Karten zuerst)
TAG_URL_TEMPLATE = "https://scryfall.com/search?order=edhrec&q=otag%3A{slug}+id%3C%3D{colors}"
COLORLESS = "c"

# Textliste: `2 Sol Ring`, `2x Sol Ring`, `Sol Ring`; Zeilen mit diesen Anfängen sind Kommentare
LIST_IGNORED_PREFIXES = ("//", "#")

COMMANDER_DECK_SIZE = 100
