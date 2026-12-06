"""Wishlist-Abschnitte einer Notiz lesen, zusammenführen und ausgeben (ohne Netzwerk).

Ein Abschnitt ist eine erzeugte Überschrift wie `## Land (5)` mit der folgenden Tabelle.
Alles andere gehört den Nutzern und bleibt erhalten.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from ..errors import MtgUtilsError
from ..markdown import (
    Block,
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
from ..cards import Card
from .models import Stats, Wishlist
from ..names import match_key

_OLD_MARKER = re.compile(config.OLD_MARKER_PATTERN)
_PRICE = re.compile(config.PRICE_PATTERN)
_TOTAL = re.compile(config.TOTAL_PATTERN)
_STAND = re.compile(config.STAND_PATTERN)
_ANY_HEADING = re.compile(r"#{1,6} ")
_TYPE_GROUPS = (*config.TYPE_ORDER, config.OTHER_GROUP)
_HEADING = re.compile(
    rf"## (?:({'|'.join(_TYPE_GROUPS)}) \(\d+\)|({re.escape(config.REMOVED_GROUP)}))"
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
    """Inhalt der vorhandenen Abschnitte."""

    columns: list[str] = field(default_factory=list)
    specs: dict[str, str] = field(default_factory=dict)
    rows: dict[str, _Row] = field(default_factory=dict)
    intro: dict[str, list[Line]] = field(default_factory=dict)
    """Eigene Zeilen zwischen Überschrift und Tabelle, je Gruppe."""
    trailing: dict[str, list[Line]] = field(default_factory=dict)
    """Eigene Zeilen zwischen diesem und dem nächsten Abschnitt, je Gruppe."""


@dataclass(frozen=True)
class _Section:
    group: str
    start: int
    table: Block
    end: int
    """Hinter der Tabelle und den folgenden Leerzeilen."""


def _remove_old_markers(lines: list[Line]) -> list[Line]:
    markers = {
        b.start
        for b in scan(lines)
        if not (b.is_table or b.is_code)
        and _OLD_MARKER.fullmatch(lines[b.start].text.strip())
    }
    return [line for i, line in enumerate(lines) if i not in markers]


def _skip_blank(lines: list[Line], index: int) -> int:
    while index < len(lines) and not lines[index].text.strip():
        index += 1
    return index


def _find_sections(lines: list[Line]) -> list[_Section]:
    blocks = list(scan(lines))
    sections: list[_Section] = []
    for position, block in enumerate(blocks):
        if block.is_table or block.is_code:
            continue
        heading = _HEADING.fullmatch(lines[block.start].text.rstrip())
        if not heading:
            continue
        for table in blocks[position + 1 :]:
            line = lines[table.start]
            if table.is_table or (not table.is_code and _ANY_HEADING.match(line.text)):
                break
        else:
            continue
        if not table.is_table or lines[table.start].prefix:
            continue
        end = _skip_blank(lines, table.end)
        group = heading[1] or heading[2]
        sections.append(_Section(group, block.start, table, end))
    return sections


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
                f'"{name}" steht mehrfach in der Wishlist mit unterschiedlichen Einträgen '
                f"in der Spalte '{column}'."
            )
    known.removed = known.removed and row.removed


def _read_table(old: _Old, table: list[Line], number: int, removed: bool) -> None:
    header = split_row(table[0].body)
    if config.NAME_COLUMN not in header or len(set(header)) != len(header):
        raise MtgUtilsError(
            f"Zeile {number}: Wishlist-Tabelle ohne Spalte "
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


def _read_sections(lines: list[Line], sections: list[_Section]) -> _Old:
    old = _Old()
    following = [s.start for s in sections[1:]]
    for index, section in enumerate(sections):
        table = lines[section.table.start : section.table.end]
        removed = section.group == config.REMOVED_GROUP
        _read_table(old, table, section.table.start + 1, removed)
        intro = lines[section.start + 1 : section.table.start]
        old.intro.setdefault(section.group, []).extend(intro)
        if index < len(following):
            between = lines[section.end : following[index]]
            old.trailing.setdefault(section.group, []).extend(between)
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


def _render(
    groups: dict[str, dict[str, dict[str, str]]], old: _Old, newline: str
) -> list[Line]:
    """Alle Abschnitte samt den eigenen Zeilen dazwischen."""
    columns = _columns(old)
    specs = [old.specs.get(c, "---") for c in columns]
    result: list[Line] = []

    def add(*texts: str) -> None:
        result.extend(Line(text, newline) for text in texts)

    for group in (*_TYPE_GROUPS, config.REMOVED_GROUP):
        rows = [cells for _, cells in sorted(groups.get(group, {}).items())]
        if rows:
            heading = f"## {group}"
            if group != config.REMOVED_GROUP:
                heading += f" ({sum(int(c[config.AMOUNT_COLUMN]) for c in rows)})"
            add(heading)
        result += old.intro.get(group, [])
        if rows:
            table = [[cells.get(c, "") for c in columns] for cells in rows]
            # Gleicher Aufbau wie nach `prices`, damit ein zweiter Lauf nichts ändert.
            add(*render(columns, specs, table), "")
        result += old.trailing.get(group, [])
    return result


def update(text: str, wishlist: Wishlist, cards: Mapping[str, Card]) -> tuple[str, Stats]:
    """Wishlist-Abschnitte ersetzen oder ans Ende anhängen."""
    bom, lines, newline = split_lines(text)
    lines = _remove_old_markers(lines)
    sections = _find_sections(lines)
    old = _read_sections(lines, sections)
    groups, stats = _merge(wishlist, cards, old)
    body = _render(groups, old, newline)

    if sections:
        before, after = lines[: sections[0].start], lines[sections[-1].end :]
    else:
        before, after = list(lines), []
        if before and before[-1].text.strip():
            before.append(Line("", newline))
    result = [*before, *body, *after]
    if not after:
        while result and not result[-1].text.strip():
            result.pop()
    for index, line in enumerate(result):
        if not line.end and (index < len(result) - 1 or not after):
            result[index] = Line(line.text, newline)
    return bom + "".join(line.text + line.end for line in result), stats


def _total(lines: list[Line]) -> str | None:
    """Anzahl mal Trend über alle Karten der Wishlist, None ohne Preisspalte."""
    cents = missing = 0
    priced = False
    for section in _find_sections(lines):
        if section.group == config.REMOVED_GROUP:
            continue
        table = lines[section.table.start : section.table.end]
        header = split_row(table[0].body)
        priced = priced or config.TREND_COLUMN in header
        for line in table[2:]:
            cells = dict(zip(header, split_row(line.body)))
            amount = cells.get(config.AMOUNT_COLUMN, "")
            if not amount.isdecimal():
                continue
            price = _PRICE.fullmatch(cells.get(config.TREND_COLUMN, ""))
            if price:
                cents += int(amount) * (int(price[1]) * 100 + int(price[2]))
            else:
                missing += int(amount)
    if not priced:
        return None
    total = f"{cents // 100},{cents % 100:02d} €"
    if missing:
        total = config.TOTAL_MISSING_TEMPLATE.format(total=total, count=missing)
    return total


def _insert_total(lines: list[Line], new: str, newline: str) -> None:
    """Oben einfügen: hinter dem Frontmatter und gegebenenfalls der Stand-Zeile."""
    position = frontmatter_end(lines)
    probe = _skip_blank(lines, position)
    added = [new]
    if probe < len(lines) and _STAND.fullmatch(lines[probe].text.strip()):
        position = _skip_blank(lines, probe + 1)
        if position == probe + 1:
            added.insert(0, "")
    if position < len(lines) and lines[position].text.strip():
        added.append("")
    lines[position:position] = [Line(text, newline) for text in added]


def set_total(text: str, add: bool = True) -> tuple[str, str | None]:
    """Zeile mit der Trend-Summe aktualisieren, mit `add` auch neu anlegen."""
    bom, lines, newline = split_lines(text)
    existing = next(
        (
            b.start
            for b in scan(lines)
            if not (b.is_table or b.is_code)
            and _TOTAL.fullmatch(lines[b.start].text.strip())
        ),
        None,
    )
    if existing is None and not add:
        return text, None
    total = _total(lines)
    if total is None:
        return text, None
    new = config.TOTAL_TEMPLATE.format(total=total)
    if existing is None:
        final_end = lines[-1].end
        _insert_total(lines, new, newline)
        for line in lines[:-1]:
            line.end = line.end or newline
        lines[-1].end = final_end
    else:
        lines[existing] = Line(new, lines[existing].end)
    return bom + "".join(line.text + line.end for line in lines), total
