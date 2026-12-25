"""Commander-Regeln als Warnungen (ohne Netzwerk und Dateizugriff). Es wird nie etwas verboten."""

import re

from ..cards import Card
from ..collection.models import Collection
from ..names import match_key
from . import config

_LIMIT = re.compile(r"deck can have (?:(any number of)|up to (\w+)) cards named", re.IGNORECASE)
_NUMBERS = {word: number for number, word in enumerate(
    ("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"), start=2)}


def can_be_commander(card: Card) -> bool:
    """Legendäre Kreatur (auch Vehicle/Spacecraft) oder „can be your commander“."""
    front = card.type_line.split(" // ")[0]
    return ("Legendary" in front and any(t in front for t in ("Creature", "Vehicle", "Spacecraft"))
            or "can be your commander" in card.oracle_text)


def copy_limit(card: Card) -> int | None:
    """Erlaubte Kopien, `None` = beliebig viele."""
    if card.type_line.startswith("Basic"):
        return None
    match = _LIMIT.search(card.oracle_text)
    if not match:
        return 1
    return None if match.group(1) else _NUMBERS.get(match.group(2).lower(), 1)


def _names(cards: list[str]) -> str:
    return ", ".join(sorted(cards, key=str.casefold))


def warnings(deck: Collection, cards: dict[str, Card], commander: Card | None) -> list[str]:
    """Verstöße des Main Decks. Ohne bekannten `commander` entfällt die Prüfung der Farbidentität."""
    result = []
    if commander and not can_be_commander(commander):
        result.append(f"„{commander.name}“ ist weder eine legendäre Kreatur noch sonst als Commander erlaubt.")
    total = sum(deck.counts.values())
    if total != config.COMMANDER_DECK_SIZE:
        result.append(f"Das Main Deck hat {total} statt {config.COMMANDER_DECK_SIZE} Karten.")
    colors, copies, illegal, known = [], [], [], []
    for key, amount in deck.counts.items():
        card = cards.get(key) or cards.get(match_key(deck.names.get(key, key)))
        if card is None or not amount:
            continue
        if commander and not set(card.color_identity) <= set(commander.color_identity):
            colors.append(card.name)
        limit = copy_limit(card)
        if limit is not None and amount > limit:
            copies.append(f"{card.name} ({amount}×)")
        if card.commander_legality:
            known.append(card.name)
            if card.commander_legality != "legal":
                illegal.append(card.name)
    if colors:
        result.append(f"Außerhalb der Farbidentität ({commander.color_identity or 'farblos'}): {_names(colors)}")  # type: ignore[union-attr]
    if copies:
        result.append(f"Zu viele Kopien: {_names(copies)}")
    if illegal:
        result.append(f"Im Commander-Format nicht erlaubt: {_names(illegal)}")
    if cards and not known:
        result.append("Ob die Karten im Format erlaubt sind, ist unbekannt: Der Kartenindex enthält dazu noch nichts "
                      "(Server einmal mit --refresh starten).")
    return result
