"""Preisermittlung (ohne Netzwerkzugriff)."""

from collections.abc import Iterable


def minimum(values: Iterable[object]) -> float | None:
    """Kleinster gültiger Wert; null, fehlend und <= 0 zählen nicht."""
    valid = [
        v
        for v in values
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0
    ]
    return min(valid, default=None)
