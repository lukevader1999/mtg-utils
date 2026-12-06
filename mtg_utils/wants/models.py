"""Datenklassen."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Entry:
    name: str
    """Name, wie er auf Cardmarket steht."""
    amount: int


@dataclass(frozen=True)
class Wishlist:
    entries: tuple[Entry, ...]


@dataclass
class Stats:
    cards: int = 0
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)
