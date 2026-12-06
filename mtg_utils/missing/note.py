"""Abschnitte mit fehlenden Karten in einer Notiz lesen und ausgeben (ohne Netzwerk).

Ein Abschnitt ist eine erzeugte Überschrift wie `## Mythic (5)` mit der folgenden
Tabelle. Alles andere gehört den Nutzern und bleibt erhalten.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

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
from ..names import match_key
from . import config
from .models import SetCard, Stats

_GROUPS = [r.capitalize() for r in config.RARITY_ORDER]
_HEADING = re.compile(rf"## ({'|'.join(_GROUPS)}) \(\d+\)")
_PRICE = re.compile(config.PRICE_PATTERN)
_TOTAL = re.compile(config.TOTAL_PATTERN)
_STATUS = re.compile(config.STATUS_PATTERN)
_STAND = re.compile(r"\*Cardmarket-Preise, Stand: \d{2}\.\d{2}\.\d{4}\*")


@dataclass(frozen=True)
class _Section:
    group: str
    start: int
    table_start: int
    end: int
    """Hinter der Tabelle und den folgenden Leerzeilen."""


def _skip_blank(lines: list[Line], index: int) -> int:
    while index < len(lines) and not lines[index].text.strip():
        index += 1
    return index


def _find_sections(lines: list[Line]) -> list[_Section]:
    blocks = list(scan(lines))
    sections = []
    for position, block in enumerate(blocks):
        if block.is_table or block.is_code:
            continue
        heading = _HEADING.fullmatch(lines[block.start].text.rstrip())
        if not heading:
            continue
        rest = [b for b in blocks[position + 1 :] if lines[b.start].text.strip()]
        if rest and rest[0].is_table and not lines[rest[0].start].prefix:
            sections.append(
                _Section(heading[1], block.start, rest[0].start, _skip_blank(lines, rest[0].end))
            )
    return sections


def _table_rows(lines: list[Line], section: _Section) -> tuple[list[str], list[str], list[dict[str, str]]]:
    end = section.end
    while end > section.table_start and not lines[end - 1].text.strip():
        end -= 1
    table = lines[section.table_start : end]
    header = split_row(table[0].body)
    if config.NAME_COLUMN not in header or len(set(header)) != len(header):
        raise MtgUtilsError(
            f"Zeile {section.table_start + 1}: Tabelle ohne Spalte "
            f"'{config.NAME_COLUMN}' oder mit doppelten Spalten."
        )
    specs = split_row(table[1].body)
    rows = []
    for offset, line in enumerate(table[2:], start=2):
        values = split_row(line.body)
        if any(values[len(header) :]):
            raise MtgUtilsError(
                f"Zeile {section.table_start + 1 + offset}: mehr Zellen als Spalten "
                "(unmaskiertes '|'?)."
            )
        cells = dict(zip(header, values))
        if not card_name(cells.get(config.NAME_COLUMN, "")):
            if any(values):
                raise MtgUtilsError(
                    f"Zeile {section.table_start + 1 + offset}: Eintrag ohne Kartennamen."
                )
            continue
        rows.append(cells)
    return header, specs, rows


def _link(card: SetCard) -> str:
    url = card.url.replace("(", "%28").replace(")", "%29")
    return escape_cell(f"[{card.name}]({url})")


def update(
    text: str, set_code: str, total: int, missing: Sequence[SetCard]
) -> tuple[str, Stats]:
    """Abschnitte ersetzen oder ans Ende anhängen; eigene Spalten bleiben erhalten."""
    bom, lines, newline = split_lines(text)
    sections = _find_sections(lines)

    columns: list[str] = []
    specs: dict[str, str] = {}
    old: dict[str, dict[str, str]] = {}
    bought: dict[str, str] = {}
    """Stand der Spalte `Kaufen` je Karte, auch leer (= bewusst nicht markiert)."""
    for section in sections:
        header, header_specs, rows = _table_rows(lines, section)
        for column, spec in zip(header, header_specs):
            if column not in specs:
                columns.append(column)
                specs[column] = spec
        for cells in rows:
            key = match_key(card_name(cells[config.NAME_COLUMN]))
            old.setdefault(key, {}).update({k: v for k, v in cells.items() if v})
            bought[key] = bought.get(key) or cells.get(config.BUY_COLUMN, "")
    for index, column in enumerate((config.BUY_COLUMN, config.NAME_COLUMN)):
        if column not in columns:
            columns.insert(index, column)

    stats = Stats(total=total, missing=len(missing), owned=total - len(missing))
    groups: dict[str, list[tuple[str, dict[str, str]]]] = {}
    keys = set()
    for card in missing:
        key = match_key(card.name)
        keys.add(key)
        cells = dict(old.get(key, {}))
        cells[config.BUY_COLUMN] = bought.get(key, config.BUY_MARK)
        cells[config.NAME_COLUMN] = _link(card)
        if key not in old:
            stats.added.append(card.name)
        groups.setdefault(card.rarity.capitalize(), []).append((key, cells))
    stats.removed = [
        card_name(cells[config.NAME_COLUMN]) for key, cells in old.items() if key not in keys
    ]

    body: list[Line] = []
    table_specs = [specs.get(c, "---") for c in columns]
    for group in _GROUPS:
        rows = sorted(groups.get(group, []), key=lambda item: item[0])
        if not rows:
            continue
        table = [[cells.get(c, "") for c in columns] for _, cells in rows]
        body.append(Line(f"## {group} ({len(rows)})", newline))
        body.extend(Line(t, newline) for t in render(columns, table_specs, table))
        body.append(Line("", newline))

    if sections:
        first = sections[0].start
        result = list(lines)
        for section in reversed(sections):
            del result[section.start : section.end]
        result[first:first] = body
    else:
        result = list(lines)
        if result and result[-1].text.strip():
            result.append(Line("", newline))
        result.extend(body)
    while result and not result[-1].text.strip():
        result.pop()
    for index, line in enumerate(result):
        if not line.end:
            result[index] = Line(line.text, newline)
    result = _put(result, _STATUS, config.STATUS_TEMPLATE.format(
        set=set_code.lower(), owned=stats.owned, total=stats.total, missing=stats.missing
    ), newline)
    return bom + "".join(line.text + line.end for line in result), stats


def _put(lines: list[Line], pattern: re.Pattern[str], new: str, newline: str) -> list[Line]:
    """Zeile ersetzen oder oben einfügen: hinter Frontmatter, Stand- und Status-Zeile."""
    for block in scan(lines):
        if not (block.is_table or block.is_code) and pattern.fullmatch(
            lines[block.start].text.strip()
        ):
            result = list(lines)
            result[block.start] = Line(new, lines[block.start].end)
            return result
    position = _skip_blank(lines, frontmatter_end(lines))
    while position < len(lines) and (
        _STAND.fullmatch(lines[position].text.strip())
        or (pattern is _TOTAL and _STATUS.fullmatch(lines[position].text.strip()))
    ):
        position = _skip_blank(lines, position + 1)
    added = [Line(new, newline)]
    if position < len(lines) and lines[position].text.strip():
        added.append(Line("", newline))
    result = list(lines)
    result[position:position] = added
    return result


def _cents(cells: list[str], column: int) -> int | None:
    price = _PRICE.fullmatch(cells[column]) if column < len(cells) else None
    return int(price[1]) * 100 + int(price[2]) if price else None


def sort_by_price(text: str) -> str:
    """Zeilen je Abschnitt nach `Preis Trend` absteigend, ohne Preis zuletzt."""
    bom, lines, _ = split_lines(text)
    for section in _find_sections(lines):
        end = section.end
        while end > section.table_start and not lines[end - 1].text.strip():
            end -= 1
        table = lines[section.table_start : end]
        header = split_row(table[0].body)
        if config.TREND_COLUMN not in header:
            continue
        column = header.index(config.TREND_COLUMN)

        def key(line: Line) -> tuple[bool, int, str]:
            cells = split_row(line.body)
            cents = _cents(cells, column)
            name = match_key(card_name(cells[header.index(config.NAME_COLUMN)]))
            return cents is None, -(cents or 0), name

        lines[section.table_start + 2 : end] = sorted(table[2:], key=key)
    return bom + "".join(line.text + line.end for line in lines)


def _rows(lines: list[Line]) -> list[dict[str, str]]:
    return [cells for section in _find_sections(lines) for cells in _table_rows(lines, section)[2]]


def _marked(lines: list[Line]) -> list[dict[str, str]]:
    """Zeilen mit nicht leerer Spalte `Kaufen`."""
    return [c for c in _rows(lines) if c.get(config.BUY_COLUMN, "").strip()]


def _sum(rows: list[dict[str, str]]) -> str:
    """Summe der Trend-Preise; Karten ohne Preis werden genannt."""
    cents = unpriced = 0
    for cells in rows:
        price = _PRICE.fullmatch(cells.get(config.TREND_COLUMN, ""))
        if price:
            cents += int(price[1]) * 100 + int(price[2])
        else:
            unpriced += 1
    total = f"{cents // 100},{cents % 100:02d} €"
    if unpriced:
        total = config.TOTAL_MISSING_TEMPLATE.format(total=total, count=unpriced)
    return total


def set_total(text: str) -> tuple[str, str | None]:
    """Trend-Summen (markiert und alle fehlenden) eintragen, None ohne Preisspalte."""
    bom, lines, newline = split_lines(text)
    sections = _find_sections(lines)
    if not sections or not any(
        config.TREND_COLUMN in split_row(lines[s.table_start].body) for s in sections
    ):
        return text, None
    marked, everything = _sum(_marked(lines)), _sum(_rows(lines))
    summary = config.TOTAL_TEMPLATE.format(marked=marked, all=everything)
    result = _put(lines, _TOTAL, summary, newline)
    for line in result[:-1]:
        line.end = line.end or newline
    return bom + "".join(line.text + line.end for line in result), summary.strip("*")


def marked_names(text: str) -> list[str]:
    """Namen der Zeilen mit nicht leerer Spalte `Kaufen`."""
    _, lines, _ = split_lines(text)
    return [card_name(c[config.NAME_COLUMN]) for c in _marked(lines)]
