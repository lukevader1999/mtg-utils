"""Wishlist-Block einer Notiz lesen, zusammenführen und ausgeben (ohne Netzwerk)."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from ..errors import MtgUtilsError
from ..markdown import Line, card_name, escape_cell, render, scan, split_lines, split_row
from . import config
from .models import Card, Stats, Wishlist
from .names import match_key

_START = re.compile(config.START_PATTERN)
_STAND = re.compile(config.STAND_PATTERN)
_TYPE_GROUPS = (*config.TYPE_ORDER, config.OTHER_GROUP)
_HEADING = re.compile(
    rf"## (?:(?:{'|'.join(_TYPE_GROUPS)}) \(\d+\)|{re.escape(config.REMOVED_GROUP)})"
)
# Spalten, die nicht als eigener Eintrag zählen
_NOT_OWN = (config.AMOUNT_COLUMN, config.NAME_COLUMN, *config.PRICE_COLUMNS)


@dataclass
class _Row:
    cells: dict[str, str]
    removed: bool
    """Steht in der Tabelle der entfernten Karten."""

    def has_own_entries(self) -> bool:
        return any(v for k, v in self.cells.items() if k not in _NOT_OWN)


@dataclass
class _Old:
    """Inhalt eines vorhandenen Blocks."""

    columns: list[str] = field(default_factory=list)
    specs: dict[str, str] = field(default_factory=dict)
    rows: dict[str, _Row] = field(default_factory=dict)
    stand: str = ""


def _find_block(lines: list[Line]) -> tuple[int, int, str] | None:
    """Zeilen der Start- und Endmarke sowie die Listen-ID."""
    starts: list[tuple[int, str]] = []
    ends: list[int] = []
    for block in scan(lines):
        if block.is_table or block.is_code:
            continue
        text = lines[block.start].text.strip()
        match = _START.fullmatch(text)
        if match:
            starts.append((block.start, match[1]))
        elif text == config.END_MARKER:
            ends.append(block.start)
    if not starts and not ends:
        return None
    if len(starts) != 1 or len(ends) != 1 or ends[0] < starts[0][0]:
        raise MtgUtilsError(
            "Der Wishlist-Block ist unvollständig oder mehrfach vorhanden "
            f"('{config.START_MARKER.format(list_id='<ID>')}' und '{config.END_MARKER}')."
        )
    return starts[0][0], ends[0], starts[0][1]


def _add_row(old: _Old, name: str, row: _Row) -> None:
    key = match_key(name)
    known = old.rows.get(key)
    if known is None:
        old.rows[key] = row
        return
    for column, value in row.cells.items():
        current = known.cells.get(column, "")
        if not current:
            known.cells[column] = value
        elif value and value != current and column not in _NOT_OWN:
            raise MtgUtilsError(
                f'"{name}" steht mehrfach im Block mit unterschiedlichen Einträgen '
                f"in der Spalte '{column}'."
            )
    known.removed = known.removed and row.removed


def _read_table(old: _Old, table: list[Line], number: int, removed: bool) -> None:
    header = split_row(table[0].body)
    if config.NAME_COLUMN not in header or len(set(header)) != len(header):
        raise MtgUtilsError(
            f"Zeile {number}: Tabelle im Wishlist-Block ohne Spalte "
            f"'{config.NAME_COLUMN}' oder mit doppelten Spalten."
        )
    for column, spec in zip(header, split_row(table[1].body)):
        if column not in old.specs:
            old.columns.append(column)
            old.specs[column] = spec
    for offset, line in enumerate(table[2:], start=2):
        values = split_row(line.body)
        if any(values[len(header) :]):
            raise MtgUtilsError(
                f"Zeile {number + offset}: mehr Zellen als Spalten (unmaskiertes '|'?)."
            )
        cells = dict(zip(header, values))
        name = card_name(cells.get(config.NAME_COLUMN, ""))
        if name:
            _add_row(old, name, _Row(cells, removed))
        elif any(values):
            raise MtgUtilsError(f"Zeile {number + offset}: Eintrag ohne Kartennamen.")


def _read_block(lines: list[Line], start: int, end: int) -> _Old:
    old = _Old()
    inner = lines[start + 1 : end]
    removed = False
    for block in scan(inner):
        line = inner[block.start]
        number = start + block.start + 2  # Zeilennummer in der Notiz
        text = line.text.strip()
        plain = not block.is_code and not line.prefix.strip()
        if plain and block.is_table:
            _read_table(old, inner[block.start : block.end], number, removed)
        elif plain and not text:
            continue
        elif plain and _HEADING.fullmatch(text):
            removed = text == f"## {config.REMOVED_GROUP}"
        elif plain and _STAND.fullmatch(text):
            old.stand = old.stand or text
        else:
            raise MtgUtilsError(
                f"Zeile {number}: eigener Inhalt im Wishlist-Block. Bitte nach "
                "außerhalb des Blocks verschieben."
            )
    return old


def _columns(old: _Old) -> list[str]:
    """Vorhandene Spaltenfolge, fehlende Pflichtspalten ergänzt."""
    columns = list(old.columns)
    if config.AMOUNT_COLUMN not in columns:
        columns.insert(0, config.AMOUNT_COLUMN)
    if config.NAME_COLUMN not in columns:
        columns.insert(columns.index(config.AMOUNT_COLUMN) + 1, config.NAME_COLUMN)
    if config.FUNCTION_COLUMN not in columns:
        columns.insert(columns.index(config.NAME_COLUMN) + 1, config.FUNCTION_COLUMN)
    return columns


def group_of(type_line: str) -> str:
    """Typgruppe nach der Vorderseite."""
    types = type_line.split("//")[0].split("—")[0].split()
    return next((t for t in config.TYPE_ORDER if t in types), config.OTHER_GROUP)


def _link(card: Card) -> str:
    url = card.url.replace("(", "%28").replace(")", "%29")
    return escape_cell(f"[{card.name}]({url})")


def _merge(
    wishlist: Wishlist, cards: Mapping[str, Card], old: _Old
) -> tuple[dict[str, dict[str, dict[str, str]]], Stats]:
    """Zeilen je Gruppe und Kartenschlüssel."""
    amounts: dict[str, int] = {}
    names: dict[str, str] = {}
    for entry in wishlist.entries:
        key = match_key(entry.name)
        amounts[key] = amounts.get(key, 0) + entry.amount
        names.setdefault(key, entry.name)

    stats = Stats(cards=sum(amounts.values()))
    groups: dict[str, dict[str, dict[str, str]]] = {}
    for key, amount in amounts.items():
        card = cards.get(key)
        previous = old.rows.get(key)
        cells = dict(previous.cells) if previous else {}
        cells[config.AMOUNT_COLUMN] = str(amount)
        if card:
            name, group = card.name, group_of(card.type_line)
            cells[config.NAME_COLUMN] = _link(card)
        else:
            name, group = names[key], config.OTHER_GROUP
            cells[config.NAME_COLUMN] = escape_cell(name)
            stats.unknown.append(name)
        if previous is None or previous.removed:
            stats.added.append(name)
        groups.setdefault(group, {})[key] = cells

    for key, row in old.rows.items():
        if key in amounts:
            continue
        if not row.removed:
            stats.removed.append(card_name(row.cells[config.NAME_COLUMN]))
        if row.has_own_entries():
            groups.setdefault(config.REMOVED_GROUP, {})[key] = row.cells
    return groups, stats


def _render(groups: dict[str, dict[str, dict[str, str]]], old: _Old) -> list[str]:
    """Zeilen innerhalb des Blocks."""
    columns = _columns(old)
    specs = [old.specs.get(c, "---") for c in columns]
    result: list[str] = []
    for group in (*_TYPE_GROUPS, config.REMOVED_GROUP):
        if group not in groups:
            continue
        rows = [cells for _, cells in sorted(groups[group].items())]
        heading = f"## {group}"
        if group != config.REMOVED_GROUP:
            heading += f" ({sum(int(c[config.AMOUNT_COLUMN]) for c in rows)})"
        table = [[cells.get(c, "") for c in columns] for cells in rows]
        # Gleicher Aufbau wie nach `prices`, damit ein zweiter Lauf nichts ändert.
        result += [heading, *render(columns, specs, table), ""]
        if old.stand:
            result += [old.stand, ""]
    return result


def update(text: str, wishlist: Wishlist, cards: Mapping[str, Card]) -> tuple[str, Stats]:
    """Wishlist-Block ersetzen oder ans Ende anhängen."""
    bom, lines, newline = split_lines(text)
    found = _find_block(lines)
    old = _Old()
    if found:
        start, end, list_id = found
        if list_id != wishlist.list_id:
            raise MtgUtilsError(
                f"Der Block in der Notiz gehört zur Liste {list_id}, die Datei "
                f"enthält Liste {wishlist.list_id}."
            )
        old = _read_block(lines, start, end)

    groups, stats = _merge(wishlist, cards, old)
    block = [Line(t, newline) for t in _render(groups, old)]
    if found:
        result = [*lines[: start + 1], *block, *lines[end:]]
    else:
        result = list(lines)
        if result:
            result[-1] = Line(result[-1].text, result[-1].end or newline)
            if result[-1].text.strip():
                result.append(Line("", newline))
        marker = config.START_MARKER.format(list_id=wishlist.list_id)
        result += [Line(marker, newline), *block, Line(config.END_MARKER, newline)]
    return bom + "".join(line.text + line.end for line in result), stats
