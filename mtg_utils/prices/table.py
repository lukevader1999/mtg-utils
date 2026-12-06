"""Preise in die Tabellen einer Notiz eintragen (ohne Netzwerkzugriff)."""

import re
from collections.abc import Callable
from datetime import date

from ..errors import MtgUtilsError
from ..markdown import (
    Line,
    card_name,
    escape_cell,
    frontmatter_end,
    render,
    scan,
    split_lines,
    split_row,
)
from . import config
from .models import RowValues, Stats

Lookup = Callable[[str], RowValues]

_STAND = re.compile(config.STAND_PATTERN)
_PRICE = re.compile(config.PRICE_PATTERN)


def _target_columns(header: list[str], remarks: bool) -> tuple[list[str], list[int | None]]:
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
    if remarks and not any(n in config.REMARKS_NAMES for n, _ in columns):
        columns.append((config.REMARKS_NAMES[0], None))
    return [n for n, _ in columns], [i for _, i in columns]


def _expensive_first(price: str) -> tuple[bool, int]:
    """Sortierschlüssel; Zeilen ohne Preis stehen zuletzt."""
    match = _PRICE.fullmatch(price)
    if not match:
        return True, 0
    return False, -(int(match[1]) * 100 + int(match[2]))


def _rewrite_table(
    table: list[Line], first_line_number: int, lookup: Lookup, stats: Stats, remarks: bool, sort: bool
) -> list[Line]:
    header = split_row(table[0].body)
    specs = split_row(table[1].body)
    new_header, sources = _target_columns(header, remarks)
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
                targets[column]
                if column in targets
                else "" if source is None else cells[source]
                for column, source in zip(new_header, sources)
            ]
        )

    if sort:
        trend = new_header.index(config.TREND_COLUMN)
        rows.sort(key=lambda row: _expensive_first(row[trend]))

    new_specs = ["---" if i is None else specs[i] for i in sources]
    rendered = render(new_header, new_specs, rows)
    return [Line(old.prefix + new, old.end) for old, new in zip(table, rendered)]


def _is_blank(line: Line) -> bool:
    return not line.body.strip()


def _set_stand(lines: list[Line], stand: str, newline: str) -> list[Line]:
    """Genau eine Stand-Zeile ganz oben, hinter dem Frontmatter. Weitere entfallen."""
    top = frontmatter_end(lines)
    probe = top
    while probe < len(lines) and _is_blank(lines[probe]):
        probe += 1
    present = probe < len(lines) and bool(_STAND.fullmatch(lines[probe].text.strip()))

    old = {
        b.start
        for b in scan(lines)
        if not (b.is_table or b.is_code)
        and _STAND.fullmatch(lines[b.start].body.strip())
        and not (present and b.start == probe)
    }
    result: list[Line] = []
    skip = False
    for index, line in enumerate(lines):
        if skip:
            skip = False
        elif index not in old:
            result.append(line)
        elif result and _is_blank(result[-1]):
            # Von den Leerzeilen davor und danach bleibt nur eine.
            if index + 1 == len(lines):
                result.pop()
            else:
                skip = _is_blank(lines[index + 1])

    if present:
        result[probe] = Line(stand, result[probe].end)
    else:
        added = [Line(stand, newline)]
        if top < len(result) and not _is_blank(result[top]):
            added.append(Line("", newline))
        result[top:top] = added
    return result


def transform(
    text: str,
    lookup: Lookup,
    stand_date: date,
    remarks: bool = False,
    sort: bool = False,
) -> tuple[str, Stats]:
    """Alle Tabellen mit Spalte `Name` aktualisieren."""
    bom, lines, newline = split_lines(text)
    stats = Stats()
    result: list[Line] = []

    for block in scan(lines):
        part = lines[block.start : block.end]
        if block.is_table and config.NAME_COLUMN in split_row(part[0].body):
            stats.tables += 1
            part = _rewrite_table(part, block.start + 1, lookup, stats, remarks, sort)
        result.extend(part)

    if not stats.tables:
        return text, stats
    final_end = lines[-1].end
    stand = config.STAND_TEMPLATE.format(date=stand_date.strftime("%d.%m.%Y"))
    result = _set_stand(result, stand, newline)
    # Alle Zeilen brauchen ein Ende; die letzte endet wie vorher.
    for line in result[:-1]:
        line.end = line.end or newline
    result[-1].end = final_end
    return bom + "".join(line.text + line.end for line in result), stats
