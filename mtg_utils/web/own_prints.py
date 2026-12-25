"""Regel für alle Ansichten: Karten im Besitz erscheinen im eigenen Druck (specs/web.md, „Welcher Druck“)."""

from collections.abc import Callable, Iterable
from typing import Any

from ..collection import prints
from ..collection.models import CollectionRow
from ..errors import MtgUtilsError
from ..names import match_key

PrintKey = tuple[str, str]
PrintFetch = Callable[[list[PrintKey]], dict[PrintKey, dict[str, Any]]]


class _State:
    """Alles, was zu einem Stand der Sammlung gehört."""

    def __init__(self, rows: list[CollectionRow]) -> None:
        self.rows, self.prints = rows, prints.by_name(rows)
        self.unknown: set[PrintKey] = set()  # Drucke, die auch Scryfall nicht kennt: nicht jedes Mal neu fragen


class OwnPrints:
    """Name -> anzuzeigender eigener Druck: der häufigste, bei Gleichstand der neuere."""

    def __init__(
        self, rows: Callable[[], tuple[str, list[CollectionRow]]] | None = None, lookup: PrintFetch | None = None,
    ) -> None:
        self._rows, self._lookup = rows, lookup
        self._state = _State([])

    def _current(self) -> _State:
        if self._rows is None:
            return self._state
        try:
            rows = self._rows()[1]
        except MtgUtilsError:  # keine Sammlung: überall der Standarddruck
            return _State([])
        state = self._state
        if state.rows is not rows:
            state = self._state = _State(rows)
        return state

    def listed(self, name: str) -> list[dict[str, Any]]:
        """Alle eigenen Drucke der Karte für den Kartendialog."""
        return [{"set": p.set, "number": p.number, "finish": p.finish, "count": p.count}
                for p in self._current().prints.get(match_key(name), [])]

    def __call__(self, names: Iterable[str]) -> dict[str, dict[str, Any]]:
        """Karte (`match_key`) -> Druck mit `foil`, `finish` und `own`; Karten ohne eigenen Druck fehlen.

        Kennt Scryfall den häufigsten Druck nicht, gilt der nächste. Ein Fehler beim Abruf lässt den Standarddruck stehen.
        """
        if self._lookup is None:
            return {}
        state = self._current()
        waiting = {key: prints.ranked(state.prints[key]) for key in {match_key(n) for n in names} if key in state.prints}
        chosen: dict[str, dict[str, Any]] = {}
        while waiting:
            wanted = {p.key for groups in waiting.values() for p in groups[0]} - state.unknown
            try:
                found = self._lookup(sorted(wanted)) if wanted else {}
            except MtgUtilsError:
                return chosen
            state.unknown |= wanted - found.keys()
            for key, groups in list(waiting.items()):
                known = [(found[p.key], p) for p in groups.pop(0) if p.key in found]
                if known:
                    data, item = max(known, key=lambda k: k[0].get("released") or "")
                    chosen[key] = {**data, "foil": bool(item.finish), "finish": item.finish, "own": True}
                if known or not groups:
                    del waiting[key]
        return chosen
