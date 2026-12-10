"""Datenklassen."""

from dataclasses import dataclass, field

from ..tags.models import Tag


@dataclass(frozen=True)
class TagCount:
    tag: Tag
    cards: int


@dataclass(frozen=True)
class CardMatch:
    name: str
    url: str
    copies: int
    direct: bool
    """Der Tag hängt direkt an der Karte (sonst nur über einen Kind-Tag)."""


@dataclass
class DeckStats:
    total: int = 0
    """Karten (Kopien) des Decks, soweit bei Scryfall gefunden."""
    tagged: int = 0
    """Davon Karten mit mindestens einem direkten Tag."""
    direct: list[TagCount] = field(default_factory=list)
    inherited: list[TagCount] = field(default_factory=list)
    """Nur über Eltern-Tags erreichte Tags (ohne die direkten der Karte)."""
    colors: str = ""
    """Farbidentität des Decks (Vereinigung aller Karten) in WUBRG-Reihenfolge, leer = farblos."""
    matches: list[tuple[Tag, list[CardMatch]]] = field(default_factory=list)
    """Karten je gewünschtem Tag (Tag selbst oder über Kind-Tags), auch bei Blacklist."""
    unknown: list[str] = field(default_factory=list)
    """Namen, die Scryfall nicht kennt."""
    untagged: list[str] = field(default_factory=list)
