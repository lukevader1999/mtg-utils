"""Datenklassen."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Entry:
    name: str
    """Name, wie er auf Cardmarket steht."""
    amount: int


@dataclass(frozen=True)
class Wishlist:
    list_id: str
    entries: tuple[Entry, ...]


@dataclass(frozen=True)
class Card:
    name: str
    type_line: str
    url: str


@dataclass
class Stats:
    cards: int = 0
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)
