"""Preise in die Tabellen einer Notiz eintragen (ohne Netzwerkzugriff)."""

import re
from collections.abc import Callable
from datetime import date

from ..errors import MtgUtilsError
from ..markdown import Line, card_name, depth, escape_cell, render, scan, split_lines, split_row
from . import config
from .models import RowValues, Stats

Lookup = Callable[[str], RowValues]

_STAND = re.compile(config.STAND_PATTERN)


def _target_columns(header: list[str]) -> tuple[list[str], list[int | None]]:
    """Neue Kopfzeile und je Spalte der Index der alten Spalte (None = neu)."""
    columns: list[tuple[str, int | None]] = [(name, i) for i, name in enumerate(header)]
    if config.OLD_PRICE_COLUMN in header:
        position = header.index(config.OLD_PRICE_COLUMN)
        replacement = [
            (name, None)
            for name in (config.LOW_COLUMN, config.TREND_COLUMN)
            if name not in header
        ]
        columns[position : position + 1] = replacement
    for name in (config.LOW_COLUMN, config.TREND_COLUMN, config.LINK_COLUMN):
        if name not in [n for n, _ in columns]:
            columns.append((name, None))
    return [n for n, _ in columns], [i for _, i in columns]


def _rewrite_table(
    table: list[Line], first_line_number: int, lookup: Lookup, stats: Stats
) -> list[Line]:
    header = split_row(table[0].body)
    specs = split_row(table[1].body)
    new_header, sources = _target_columns(header)
    name_index = header.index(config.NAME_COLUMN)

    rows = []
    for offset, line in enumerate(table[2:], start=2):
        cells = split_row(line.body)
        if any(cells[len(header) :]):
            raise MtgUtilsError(
                f"Zeile {first_line_number + offset}: mehr Zellen als Spalten "
                "(unmaskiertes '|'?)."
            )
        cells += [""] * (len(header) - len(cells))
        name = card_name(cells[name_index])
        targets = {config.LOW_COLUMN: "", config.TREND_COLUMN: "", config.LINK_COLUMN: ""}
        if name:
            values = lookup(name)
            if values.found:
                stats.found += 1
            elif name not in stats.not_found:
                stats.not_found.append(name)
            targets = {
                config.LOW_COLUMN: escape_cell(values.low),
                config.TREND_COLUMN: escape_cell(values.trend),
                config.LINK_COLUMN: escape_cell(values.link),
            }
        rows.append(
            [
                targets[column] if column in targets else cells[source]
                for column, source in zip(new_header, sources)
            ]
        )

    new_specs = ["---" if i is None else specs[i] for i in sources]
    rendered = render(new_header, new_specs, rows)
    return [Line(old.prefix + new, old.end) for old, new in zip(table, rendered)]


def _add_stand(
    lines: list[Line], position: int, prefix: str, stand: str, newline: str
) -> tuple[list[Line], int]:
    """Stand-Zeile hinter der Tabelle. Liefert die neuen Zeilen und die Anzahl
    der dabei verbrauchten alten Zeilen ab `position`."""

    def is_blank(line: Line) -> bool:
        return not line.body.strip() and depth(line.prefix) == depth(prefix)

    blank = Line(prefix.rstrip(), newline)
    probe = position
    while probe < len(lines) and is_blank(lines[probe]):
        probe += 1
    if probe < len(lines) and _STAND.fullmatch(lines[probe].body.strip()):
        gap = lines[position:probe] or [blank]
        return [*gap, Line(prefix + stand, lines[probe].end)], probe - position + 1

    added = [blank, Line(prefix + stand, newline)]
    if position < len(lines) and not is_blank(lines[position]):
        added.append(Line(blank.text, newline))
    return added, 0


def transform(text: str, lookup: Lookup, stand_date: date) -> tuple[str, Stats]:
    """Alle Tabellen mit Spalte `Name` aktualisieren."""
    bom, lines, newline = split_lines(text)
    stand = config.STAND_TEMPLATE.format(date=stand_date.strftime("%d.%m.%Y"))
    stats = Stats()
    result: list[Line] = []
    done = 0  # Zeilen davor sind bereits übernommen

    for block in scan(lines):
        if block.start < done:
            continue
        part = lines[block.start : block.end]
        done = block.end
        if not block.is_table or config.NAME_COLUMN not in split_row(part[0].body):
            result.extend(part)
            continue
        stats.tables += 1
        result.extend(_rewrite_table(part, block.start + 1, lookup, stats))
        added, consumed = _add_stand(lines, done, part[0].prefix, stand, newline)
        if not result[-1].end:
            # Datei endet ohne Zeilenumbruch: das bleibt so.
            result[-1].end = newline
            added[-1].end = ""
        result.extend(added)
        done += consumed

    return bom + "".join(line.text + line.end for line in result), stats
