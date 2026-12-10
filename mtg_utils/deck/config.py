"""Eigenschaften, Spaltennamen und Texte."""

# Frontmatter-Eigenschaft der Notiz: Pfad zur Deck-CSV (relativ zur Notiz)
DECK_PROPERTY = "deck-file"
DEFAULT_TOP = 25

# Standard-Blacklist: Slugs oder Muster mit `*` (fnmatch). Sie beschreiben Namen, Reihen
# und Zählweisen statt Funktion. Per `--exclude` ergänzbar, mit `--no-blacklist` aus.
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

TAG_COLUMN = "Tag"
COUNT_COLUMN = "Karten"
SHARE_COLUMN = "Anteil"
MARK_MARK = "x"
MARK_COLUMN = "Anzeigen"  # jeder nicht leere Inhalt: Karten dieses Tags auflisten

DIRECT_HEADING = "Tags (direkt)"
INHERITED_HEADING = "Oberkategorien"

CARDS_HEADING = "Karten: {label}"
CARDS_PREFIX = "Karten: "
NAME_COLUMN = "Name"
COPIES_COLUMN = "Anzahl"
DIRECT_COLUMN = "Direkt"
DIRECT_MARK = "x"

STATUS_TEMPLATE = "*Deck: {total} Karten, {tagged} mit Tags*"
STATUS_PATTERN = r"\*Deck: \d+ Karten, \d+ mit Tags\*"
