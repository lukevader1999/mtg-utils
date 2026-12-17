"""Neutrales Modell einer Sammlung, unabhängig von der Quelle."""

from dataclasses import dataclass, field

from ..names import match_key


@dataclass(frozen=True)
class CollectionRow:
    """Eine Zeile des Exports: Karten eines Drucks in einer Ausführung."""

    name: str
    count: int
    set: str = ""
    number: str = ""
    finish: str = ""
    """Leer (Non-Foil), `foil` oder `etched`."""
    language: str = ""
    modified: str = ""
    purchase_price: float | None = None


@dataclass
class Collection:
    """Anzahl je Karte, nach `match_key`. Edition, Sprache und Foil zählen nicht."""

    counts: dict[str, int] = field(default_factory=dict)
    names: dict[str, str] = field(default_factory=dict)
    """Name wie in der Quelle je `match_key`, der erste gewinnt."""

    def add(self, name: str, amount: int) -> None:
        key = match_key(name)
        self.counts[key] = self.counts.get(key, 0) + amount
        self.names.setdefault(key, name)

    def amount(self, name: str) -> int:
        return self.counts.get(match_key(name), 0)

    def owns(self, name: str) -> bool:
        return self.amount(name) > 0
