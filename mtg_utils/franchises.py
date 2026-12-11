"""Franchises im Set „Secret Lair Drop“ (`sld`).

Scryfall kennt kein Franchise-Feld. Ein Drop besteht aber aus aufeinanderfolgenden Collector Numbers,
dazu kommen die „Bonus“-Karten (7xxx). Jede Franchise ist hier eine Liste solcher Nummernbereiche,
aus der ein Scryfall-Filter (`cn>=… cn<=…`) entsteht. Die Bereiche wurden anhand von Erscheinungsdatum,
Künstlern, Flavor-Namen und Flavor-Text der Karten ermittelt (Stand Dezember 2026) und sind von Hand
zu pflegen: neue Drops oder Franchises als Eintrag in `FRANCHISES` ergänzen.
"""

from dataclasses import dataclass

SET_CODE = "sld"


@dataclass(frozen=True)
class Franchise:
    key: str
    name: str
    ranges: tuple[tuple[int, int], ...]
    """Collector Numbers von bis (einschließlich)."""
    note: str = ""

    @property
    def count(self) -> int:
        return sum(high - low + 1 for low, high in self.ranges)

    @property
    def query(self) -> str:
        return " OR ".join(f"(cn>={low} cn<={high})" if high > low else f"cn:{low}" for low, high in self.ranges)


FRANCHISES = (
    Franchise("avatar", "Avatar: Der Herr der Elemente", ((2287, 2310), (7062, 7063)),
              "Drop vom 17.11.2025 (24 Karten) plus Bonus-Karten Fellwar Stone und Command Tower."),
    Franchise("garfield", "Garfield", ((2663, 2672), (7164, 7165)),
              "Drop vom 15.06.2026 (Künstler Caleb Meurer, Gregg Schigiel); 2673–2677 und 7166/7172 "
              "erschienen am selben Tag, gehören aber vermutlich zu einem anderen Drop und fehlen hier."),
    Franchise("dune", "Dune", ((2912, 2931), (7210, 7213)),
              "Drop vom 30.11.2026 (20 Karten, davon 6 Halo-Foil) plus 4 Bonus-Karten."),
)


def find(key: str) -> Franchise | None:
    return next((f for f in FRANCHISES if f.key == key), None)
