"""Datenklassen."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SetCard:
    name: str
    rarity: str
    url: str


@dataclass
class Stats:
    total: int = 0
    owned: int = 0
    missing: int = 0
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
