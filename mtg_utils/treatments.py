"""Treatments eines Drucks (Showcase, Borderless, Surge Foil …) aus den Scryfall-Feldern."""

from collections.abc import Iterable

from .sets import Print

NORMAL = "normal"

LABELS = {
    NORMAL: "Normal",
    "showcase": "Showcase",
    "extendedart": "Extended Art",
    "borderless": "Borderless",
    "fullart": "Full Art",
    "inverted": "Inverted",
    "shatteredglass": "Shattered Glass",
    "colorshifted": "Color Shifted",
    "textless": "Textless",
    "etched": "Etched Foil",
    "serialized": "Serialized",
    "surgefoil": "Surge Foil",
    "galaxyfoil": "Galaxy Foil",
    "textured": "Textured Foil",
    "confettifoil": "Confetti Foil",
    "neonink": "Neon Ink",
    "stepandcompleat": "Step-and-Compleat Foil",
    "halofoil": "Halo Foil",
    "oilslick": "Oil Slick Raised Foil",
    "rainbowfoil": "Rainbow Foil",
    "ripplefoil": "Ripple Foil",
    "doublerainbow": "Double Rainbow Foil",
    "fracturefoil": "Fracture Foil",
    "raisedfoil": "Raised Foil",
    "silverfoil": "Silver Foil",
    "gilded": "Gilded Foil",
    "embossed": "Embossed",
    "scroll": "Scroll",
    "draculaseries": "Dracula Series",
    "starterdeck": "Starter Deck",
    "prerelease": "Prerelease",
    "promopack": "Promo Pack",
    "bundle": "Bundle",
    "buyabox": "Buy-a-Box",
    "datestamped": "Datestamped",
}
# Rahmen-Effekte, die wirklich ein anderes Aussehen sind (nicht `legendary`, `devoid`, `snow` …)
FRAME_EFFECTS = ("showcase", "extendedart", "inverted", "shatteredglass", "colorshifted")
# Markierungen, die kein eigenes Treatment sind (nur "gibt es in Boostern")
IGNORED_PROMO_TYPES = ("boosterfun",)
ORDER = (NORMAL, "showcase", "extendedart", "borderless", "fullart", "inverted", "etched", "serialized")


def label(key: str) -> str:
    return LABELS.get(key) or key.replace("_", " ").title()


def keys_of(card: Print) -> tuple[str, ...]:
    """Treatments eines Drucks; `normal`, wenn er keins hat. Ein Druck kann mehrere haben."""
    found: list[str] = [e for e in FRAME_EFFECTS if e in card.frame_effects]
    if card.border == "borderless":
        found.append("borderless")
    elif card.full_art:
        found.append("fullart")
    if card.textless:
        found.append("textless")
    if "etched" in card.finishes:
        found.append("etched")
    found.extend(p for p in card.promo_types if p not in IGNORED_PROMO_TYPES and p not in found)
    return tuple(dict.fromkeys(found)) or (NORMAL,)


def sort_key(key: str) -> tuple[int, str]:
    return (ORDER.index(key), "") if key in ORDER else (len(ORDER), label(key).casefold())


def overview(prints: Iterable[Print]) -> list[dict[str, object]]:
    """Alle vorkommenden Treatments mit Anzahl der Drucke, in fester Reihenfolge."""
    counts: dict[str, int] = {}
    for card in prints:
        for key in keys_of(card):
            counts[key] = counts.get(key, 0) + 1
    return [{"key": k, "label": label(k), "count": counts[k]} for k in sorted(counts, key=sort_key)]
