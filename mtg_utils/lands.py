"""Dual-Lands: Landfamilien, Farbkombinationen und Katalog aus dem Kartenindex (specs/lands.md).

Die Familie einer Karte ergibt sich aus Typzeile und Regeltext (Scryfall kennt dafür keine
einheitlichen Merkmale). Jede Karte zählt einmal, unabhängig von der Zahl ihrer Drucke.
"""

import re
import threading
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from . import cards
from .cardindex import CardIndex
from .cards import Card

WUBRG = "WUBRG"
BASIC_COLORS = {"plains": "W", "island": "U", "swamp": "B", "mountain": "R", "forest": "G"}

# (Schlüssel, Name) nach Scryfall-Feld `legalities`
FORMATS = (
    ("commander", "Commander"), ("legacy", "Legacy"), ("vintage", "Vintage"), ("modern", "Modern"),
    ("pioneer", "Pioneer"), ("standard", "Standard"), ("pauper", "Pauper"), ("brawl", "Brawl"),
)
LEGAL_STATES = ("legal", "restricted")


@dataclass(frozen=True)
class Family:
    key: str
    label: str
    condition: str
    size: int = 2
    """Zahl der Farben, die eine Karte der Familie liefert (Triomes: 3)."""


FAMILIES = (
    Family("original", "Original Duals", "Zwei Basic-Landtypen, kommt ungetappt ins Spiel, ohne Nachteil."),
    Family("fetch", "Fetchlands", "Opfern (meist gegen 1 Leben) und ein Land mit einem der beiden Basic-Landtypen suchen."),
    Family("shock", "Shocklands", "Zwei Basic-Landtypen; beim Ausspielen darfst du 2 Leben zahlen, sonst kommt es getappt."),
    Family("triome", "Triomes", "Drei Basic-Landtypen, kommt getappt ins Spiel, Cycling {3}. Kein Dual-Land, aber eine eigene Familie.", 3),
    Family("check", "Checklands", "Kommt getappt ins Spiel, außer du kontrollierst einen der beiden passenden Basic-Landtypen."),
    Family("fast", "Fastlands", "Kommt getappt ins Spiel, außer du kontrollierst höchstens zwei andere Länder."),
    Family("slow", "Slowlands", "Kommt getappt ins Spiel, außer du kontrollierst mindestens zwei andere Länder."),
    Family("pain", "Painlands", "Farbloses Mana ohne Schaden, für farbiges Mana nimmst du 1 Schaden."),
    Family("horizon", "Horizonlands", "Farbiges Mana kostet 1 Leben; opfern, um eine Karte zu ziehen."),
    Family("filter", "Filterlands", "Wandelt Hybridmana (eine Farbe der beiden) in zwei Farben um; liefert allein nur farbloses Mana."),
    Family("battle", "Battlelands", "Zwei Basic-Landtypen; getappt, außer du kontrollierst mindestens zwei Basic Lands."),
    Family("bond", "Bondlands", "Kommt getappt ins Spiel, außer du hast mindestens zwei Gegner."),
    Family("bounce", "Bouncelands", "Kommt getappt ins Spiel; beim Ausspielen geht ein Land von dir zurück auf die Hand."),
    Family("surveil", "Surveil-Länder", "Kommt getappt ins Spiel; Surveil 1."),
    Family("scry", "Scry-Länder (Tempel)", "Kommt getappt ins Spiel; Scry 1."),
    Family("thriving", "Thriving-Länder",
           "Kommt getappt ins Spiel; du wählst eine zweite Farbe. Liefert die eigene Farbe oder die gewählte.", 1),
    Family("gain", "Gainlands", "Kommt getappt ins Spiel; du gewinnst 1 Leben."),
    Family("tapland", "Taplands", "Kommt getappt ins Spiel, ohne weiteren Effekt."),
    Family("pathway", "Pathways", "Zweiseitig: Du wählst beim Ausspielen, welche der beiden Farben das Land liefert."),
    Family("verge", "Verge-Länder", "Liefert immer eine Farbe, die zweite nur mit passendem Basic-Landtyp."),
    Family("snowdual", "Snow-Duals", "Schneeländer mit zwei Basic-Landtypen, kommen getappt ins Spiel."),
)
FAMILY_BY_KEY = {f.key: f for f in FAMILIES}
OTHER = "other"  # Länder ohne Familie: nur für die Manaquellen, nicht im Katalog

# Überblick der Land-Base: Kategorien aus den Scryfall-Tags (die Familien kennt Scryfall nur teilweise)
UTILITY_TAG = "utility-land"
FIXING_TAGS = frozenset({"dual-land", "rainbow-land", "triland", "tricycle-land", "color-choose-land", "filterland"})
FETCH_TAG = "fetchland"
BASIC = "basic"


def categories(kind: str, produced: str, slugs: frozenset[str] | None) -> dict[str, bool]:
    """`fixing` (Mehrfarbig), `utility` und `fetch` eines Lands; sie dürfen sich überschneiden.

    `slugs` sind die Tags der Karte samt Oberkategorien. Ohne sie (kein Tag-Index, Karte ohne Tags)
    entscheiden Familie und Manafarben. Utility folgt dem Tag auch bei Dual-Land-Familien (Gainlands,
    Surveil-Länder, Triomes tragen `utility-land` und gelten als Fixing und Utility).
    """
    if kind == BASIC:
        return {"fixing": False, "utility": False, "fetch": False}
    family = kind not in (OTHER, "fetch")
    if not slugs:
        return {"fixing": len(produced) > 1 or family, "utility": kind == OTHER and len(produced) < 2,
                "fetch": kind == "fetch"}
    return {"fixing": bool(slugs & FIXING_TAGS) or family,
            "utility": UTILITY_TAG in slugs,
            "fetch": FETCH_TAG in slugs or kind == "fetch"}


_TAPPED = re.compile(r"enters (?:the battlefield )?tapped")
_CHECK = re.compile(r"enters (?:the battlefield )?tapped unless you control an? \w+(?: or an? \w+)")
_FILTER = re.compile(r"\{[wubrg]/[wubrg]\}, \{t\}: add")
_ADD = re.compile(r"\badd ([^.\n]*)")
_SEARCH = re.compile(r"search your library for (?:an? )?([^.]*?) cards?[,.]")


@dataclass(frozen=True)
class LandCard:
    card: Card
    family: str
    colors: str
    """Farben der Familie in der Reihenfolge WUBRG, z. B. `WU`."""
    produced: str
    """Farben, die das Land selbst erzeugt (Fetchlands: leer)."""
    legal: tuple[str, ...] | None
    """Formate, in denen die Karte spielbar ist; `None`, wenn der Index die Legalität nicht kennt."""
    cardmarket_id: int


def _faces(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [f for f in data.get("card_faces") or [] if isinstance(f, dict)]


def _text(data: dict[str, Any]) -> str:
    """Regeltext in Kleinbuchstaben, der Kartenname steht als `~`."""
    faces = _faces(data)
    parts = [(data.get("oracle_text") or "")] if data.get("oracle_text") is not None else [
        str(f.get("oracle_text") or "") for f in faces]
    names = [str(data.get("name") or "")] + [str(f.get("name") or "") for f in faces]
    text = "\n".join(parts)
    for name in sorted({n for n in names if n}, key=len, reverse=True):
        text = text.replace(name, "~")
    return text.lower().replace("this land", "~")


def _order(colors: Iterable[str]) -> str:
    found = set(colors)
    return "".join(c for c in WUBRG if c in found)


def _basics(type_line: str) -> str:
    """Farben der Basic-Landtypen in der Typzeile (Vorderseite), z. B. `Land — Island Swamp` → `UB`."""
    front = type_line.split(" // ")[0]
    if " — " not in front:
        return ""
    return _order(BASIC_COLORS[t] for t in front.split(" — ", 1)[1].lower().split() if t in BASIC_COLORS)


def classify(data: dict[str, Any]) -> tuple[str, str] | None:
    """`(Familie, Farben)` einer Karte oder `None`, wenn sie in keine Familie gehört."""
    type_line = str(data.get("type_line") or "")
    front = type_line.split(" // ")[0].split(" — ")[0].split()
    if "Land" not in front or "Basic" in front or "Creature" in front:
        return None
    text = _text(data)
    identity = _order(data.get("color_identity") or [])
    basics = _basics(type_line)
    tapped = bool(_TAPPED.search(text))
    faces = _faces(data)

    def two(family: str) -> tuple[str, str] | None:
        return (family, identity) if len(identity) == 2 else None

    if (data.get("layout") == "modal_dfc" and len(faces) == 2 and len(identity) == 2
            and all("Land" in str(f.get("type_line") or "") for f in faces)):
        return ("pathway", identity)
    if "sacrifice ~" in text and (found := _SEARCH.search(text)):
        wanted = _order(BASIC_COLORS[w] for w in re.findall(r"[a-z]+", found.group(1)) if w in BASIC_COLORS)
        return ("fetch", wanted) if len(wanted) == 2 else None
    if len(basics) == 3 and "cycling" in text:
        return ("triome", basics)
    if len(identity) == 1 and tapped and "choose a color other than" in text:
        return ("thriving", identity)  # eigene Farbe; die zweite wählt der Spieler
    if len(identity) != 2:
        return None
    if len(basics) == 2:
        if "Snow" in front:
            return ("snowdual", identity)
        if "pay 2 life" in text:
            return ("shock", identity)
        if "two or more basic lands" in text:
            return ("battle", identity)
        if not tapped and "enters" not in text:
            return ("original", identity)
    if _CHECK.search(text):
        return two("check")
    if "two or fewer other lands" in text:
        return two("fast")
    if "two or more other lands" in text:
        return two("slow")
    if "two or more opponents" in text:
        return two("bond")
    if "return a land you control to its owner's hand" in text:
        return two("bounce")
    if "pay 1 life: add" in text and "draw a card" in text:
        return two("horizon")
    if "{t}: add {c}" in text and "deals 1 damage to you" in text:
        return two("pain")
    if _FILTER.search(text):
        return two("filter")
    if "activate only if you control" in text and text.count("{t}: add") >= 2:
        return two("verge")
    if tapped:
        if "surveil 1" in text:
            return two("surveil")
        if "scry 1" in text:
            return two("scry")
        if "gain 1 life" in text:
            return two("gain")
        if len([line for line in text.splitlines() if line.strip()]) <= 2:
            return two("tapland")
    return None


def _legal(data: dict[str, Any]) -> tuple[str, ...] | None:
    legalities = data.get("legalities")
    if not isinstance(legalities, dict):
        return None
    return tuple(key for key, _ in FORMATS if legalities.get(key) in LEGAL_STATES)


def _produced(data: dict[str, Any], family: str) -> str:
    """Farben, die das Land erzeugt. Die Farbidentität taugt nicht (Desolate Lighthouse: UR, erzeugt aber nur farbloses Mana)."""
    if family == "fetch":
        return ""  # holt nur ein Land, erzeugt selbst kein Mana
    produced = data.get("produced_mana")
    if isinstance(produced, list):
        return _order(produced)
    found = set(_basics(str(data.get("type_line") or "")))  # Basic-Landtypen bringen ihr Mana mit
    for clause in _ADD.findall(_text(data)):
        if "any color" in clause or "any one color" in clause or "any type" in clause or "chosen color" in clause:
            found |= set(WUBRG)
        found |= {c.upper() for c in re.findall(r"\{([wubrg])[}/]", clause)}
        found |= {c.upper() for c in re.findall(r"/([wubrg])\}", clause)}
    return _order(found)


def _is_land(type_line: str) -> bool:
    front = type_line.split(" // ")[0].split(" — ")[0].split()
    return "Land" in front and "Basic" not in front


def build(rows: Iterable[dict[str, Any]]) -> list[LandCard]:
    """Alle Länder (außer Basics), je Karte einmal; `family` ist `OTHER` ohne Familie (Standarddruck für Bild und Cardmarket-Link)."""
    by_card: dict[str, list[dict[str, Any]]] = {}
    for data in rows:
        by_card.setdefault(str(data.get("oracle_id") or data.get("name")), []).append(data)
    result: list[LandCard] = []
    for group in by_card.values():
        data = CardIndex._best(group)
        if not _is_land(str(data.get("type_line") or "")):
            continue
        card = cards._card(data)
        family, colors = classify(data) or (OTHER, _order(card.color_identity))
        result.append(LandCard(card, family, colors, _produced(data, family),
                               _legal(data), int(data.get("cardmarket_id") or 0)))
    return sorted(result, key=lambda c: (c.family, c.colors, c.card.name))


class LandSource:
    """Landkatalog aus dem Kartenindex; wird nach jedem Neuaufbau des Index neu berechnet."""

    def __init__(self, index: CardIndex) -> None:
        self._index = index
        self._lock = threading.Lock()
        self._built: float | None = None
        self._cards: list[LandCard] = []

    def cards(self) -> list[LandCard]:
        built = self._index.status()["built_at"]
        with self._lock:
            if built is None or built != self._built:
                self._cards = build(self._index.lands())
                self._built = built
            return self._cards
