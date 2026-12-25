"""Eigene Drucke je Karte aus den Zeilen der Sammlung (ohne Netzwerk und Dateizugriff)."""

from collections.abc import Iterable
from dataclasses import dataclass

from ..names import match_key
from .models import CollectionRow


@dataclass(frozen=True)
class OwnedPrint:
    set: str
    number: str
    finish: str
    """Leer (Non-Foil), `foil` oder `etched`."""
    count: int

    @property
    def key(self) -> tuple[str, str]:
        return self.set, self.number


def by_name(rows: Iterable[CollectionRow]) -> dict[str, list[OwnedPrint]]:
    """Karte (`match_key`) -> eigene Drucke je Ausführung, häufigste zuerst. Zeilen ohne Set oder Nummer fehlen."""
    counts: dict[str, dict[tuple[str, str, str], int]] = {}
    for row in rows:
        if row.set and row.number:
            prints = counts.setdefault(match_key(row.name), {})
            key = row.set, row.number.lower(), row.finish
            prints[key] = prints.get(key, 0) + row.count
    return {name: sorted((OwnedPrint(*key, count) for key, count in prints.items()), key=lambda p: -p.count)
            for name, prints in counts.items()}


def ranked(prints: list[OwnedPrint]) -> list[list[OwnedPrint]]:
    """Drucke nach Anzahl (alle Ausführungen zusammen), gleich häufige in einer Gruppe; häufigste zuerst.

    Je Druck steht die häufigere Ausführung, bei Gleichstand Non-Foil.
    """
    totals: dict[tuple[str, str], int] = {}
    best: dict[tuple[str, str], OwnedPrint] = {}
    for item in prints:
        totals[item.key] = totals.get(item.key, 0) + item.count
        if item.key not in best or (item.count, not item.finish) > (best[item.key].count, not best[item.key].finish):
            best[item.key] = item
    groups: dict[int, list[OwnedPrint]] = {}
    for key, total in totals.items():
        groups.setdefault(total, []).append(best[key])
    return [groups[total] for total in sorted(groups, reverse=True)]
