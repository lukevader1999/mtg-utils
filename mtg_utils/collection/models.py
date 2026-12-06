"""Neutrales Modell einer Sammlung, unabhängig von der Quelle."""

from dataclasses import dataclass, field

from ..names import match_key


@dataclass
class Collection:
    """Anzahl je Karte, nach `match_key`. Edition, Sprache und Foil zählen nicht."""

    counts: dict[str, int] = field(default_factory=dict)

    def add(self, name: str, amount: int) -> None:
        key = match_key(name)
        self.counts[key] = self.counts.get(key, 0) + amount

    def amount(self, name: str) -> int:
        return self.counts.get(match_key(name), 0)

    def owns(self, name: str) -> bool:
        return self.amount(name) > 0
