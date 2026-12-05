"""Markdown-Tabellen finden, ändern und wieder ausgeben (ohne Netzwerkzugriff)."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from . import config
from .models import MtgPricesError, RowValues, Stats

Lookup = Callable[[str], RowValues]

# Einrückung und Zitatzeichen (auch Obsidian-Callouts) vor einer Zeile
_PREFIX = re.compile(r"[ \t]*(?:>[ \t]*)*")
_FENCE = re.compile(r"(`{3,}|~{3,})(.*)")
_CELL = re.compile(r"(?:\\.|[^|\\])*\\?")
_DELIMITER = re.compile(r":?-+:?")
_STAND = re.compile(config.STAND_PATTERN)


@dataclass
class _Line:
    text: str
    end: str

    @property
    def prefix(self) -> str:
        return _PREFIX.match(self.text).group()

    @property
    def body(self) -> str:
        return self.text[len(self.prefix) :]


def _depth(prefix: str) -> int:
    return prefix.count(">")


def _split_lines(text: str) -> list[_Line]:
    lines = []
    for raw in re.findall(r"[^\n]*\n|[^\n]+\Z", text):
        content = raw.rstrip("\r\n")
        lines.append(_Line(content, raw[len(content) :]))
    return lines


def split_row(row: str) -> list[str]:
    """Zeile an unmaskierten `|` trennen; die Zellen bleiben maskiert."""
    row = row.strip()
    cells = []
    pos = 0
    while True:
        match = _CELL.match(row, pos)
        cells.append(match.group())
        pos = match.end()
        if pos >= len(row):
            break
        pos += 1  # das trennende `|`
    if len(cells) > 1 and row.startswith("|"):
        cells = cells[1:]
    if len(cells) > 0 and row.endswith("|") and cells[-1] == "":
        cells = cells[:-1]
    return [c.strip() for c in cells]


def _has_pipe(text: str) -> bool:
    return re.search(r"(?<!\\)(?:\\\\)*\|", text) is not None


def escape_cell(text: str) -> str:
    return re.sub(r"(?<!\\)\|", r"\\|", text)


def _closing(text: str, start: int, opening: str, closing: str) -> int:
    """Position der Klammer, die `text[start]` schließt, sonst -1."""
    depth = 0
    pos = start
    while pos < len(text):
        char = text[pos]
        if char == "\\":
            pos += 2
            continue
        if char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
            if depth == 0:
                return pos
        pos += 1
    return -1


def card_name(cell: str) -> str:
    """Kartenname einer Zelle: reiner Text oder Linktext eines einzelnen Links."""
    cell = cell.strip()
    if cell.startswith("["):
        label_end = _closing(cell, 0, "[", "]")
        if label_end > 0 and cell[label_end + 1 : label_end + 2] == "(":
            if _closing(cell, label_end + 1, "(", ")") == len(cell) - 1:
                cell = cell[1:label_end]
    return cell.replace("\\|", "|").strip()


def _delimiter_cells(line: _Line) -> list[str] | None:
    if not _has_pipe(line.body):
        return None
    cells = split_row(line.body)
    return cells if all(_DELIMITER.fullmatch(c) for c in cells) else None


def _is_indented_code(prefix: str) -> bool:
    indent = prefix.split(">")[0]
    return len(indent.expandtabs(4)) >= 4


def _table_end(lines: list[_Line], start: int) -> int | None:
    """Index hinter der Tabelle, die bei `start` beginnt, sonst None."""
    header = lines[start]
    if start + 1 >= len(lines) or not _has_pipe(header.body):
        return None
    if _is_indented_code(header.prefix):
        return None
    delimiter = lines[start + 1]
    if _depth(delimiter.prefix) != _depth(header.prefix):
        return None
    cells = _delimiter_cells(delimiter)
    if cells is None or len(cells) != len(split_row(header.body)):
        return None
    end = start + 2
    while (
        end < len(lines)
        and _depth(lines[end].prefix) == _depth(header.prefix)
        and _has_pipe(lines[end].body)
    ):
        end += 1
    return end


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


def _align(cell: str, width: int, delimiter: str) -> str:
    left, right = delimiter.startswith(":"), delimiter.endswith(":")
    if left and right:
        return cell.center(width)
    return cell.rjust(width) if right else cell.ljust(width)


def _delimiter(spec: str, width: int) -> str:
    left = ":" if spec.startswith(":") else ""
    right = ":" if spec.endswith(":") else ""
    return left + "-" * (width - len(left) - len(right)) + right


def _render(header: list[str], specs: list[str], rows: list[list[str]]) -> list[str]:
    widths = [max(3, *(len(r[i]) for r in [header, *rows])) for i in range(len(header))]

    def line(cells: list[str]) -> str:
        padded = (_align(c, w, s) for c, w, s in zip(cells, widths, specs))
        return "| " + " | ".join(padded) + " |"

    rule = [_delimiter(s, w) for s, w in zip(specs, widths)]
    return [line(header), "| " + " | ".join(rule) + " |", *map(line, rows)]


def _rewrite_table(
    table: list[_Line], first_line_number: int, lookup: Lookup, stats: Stats
) -> list[_Line]:
    header = split_row(table[0].body)
    specs = split_row(table[1].body)
    new_header, sources = _target_columns(header)
    name_index = header.index(config.NAME_COLUMN)

    rows = []
    for offset, line in enumerate(table[2:], start=2):
        cells = split_row(line.body)
        if any(cells[len(header) :]):
            raise MtgPricesError(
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
    rendered = _render(new_header, new_specs, rows)
    return [_Line(old.prefix + new, old.end) for old, new in zip(table, rendered)]


def _add_stand(
    lines: list[_Line], position: int, prefix: str, stand: str, newline: str
) -> tuple[list[_Line], int]:
    """Stand-Zeile hinter der Tabelle. Liefert die neuen Zeilen und die Anzahl
    der dabei verbrauchten alten Zeilen ab `position`."""

    def is_blank(line: _Line) -> bool:
        return not line.body.strip() and _depth(line.prefix) == _depth(prefix)

    blank = _Line(prefix.rstrip(), newline)
    probe = position
    while probe < len(lines) and is_blank(lines[probe]):
        probe += 1
    if probe < len(lines) and _STAND.fullmatch(lines[probe].body.strip()):
        gap = lines[position:probe] or [blank]
        return [*gap, _Line(prefix + stand, lines[probe].end)], probe - position + 1

    added = [blank, _Line(prefix + stand, newline)]
    if position < len(lines) and not is_blank(lines[position]):
        added.append(_Line(blank.text, newline))
    return added, 0


def transform(text: str, lookup: Lookup, stand_date: date) -> tuple[str, Stats]:
    """Alle Tabellen mit Spalte `Name` aktualisieren."""
    bom = "﻿" if text.startswith("﻿") else ""
    lines = _split_lines(text[len(bom) :])
    newline = "\r\n" if "\r\n" in text else "\n"
    stand = config.STAND_TEMPLATE.format(date=stand_date.strftime("%d.%m.%Y"))
    stats = Stats()
    result: list[_Line] = []
    fence: tuple[str, int] | None = None  # Fence-Zeichenfolge und Zitattiefe
    index = 0

    while index < len(lines):
        line = lines[index]
        fence_match = _FENCE.match(line.body)
        if fence is not None and _depth(line.prefix) < fence[1]:
            fence = None
        if fence is not None:
            if (
                fence_match
                and fence_match[1].startswith(fence[0])
                and not fence_match[2].strip()
            ):
                fence = None
        elif fence_match and not (fence_match[1][0] == "`" and "`" in fence_match[2]):
            fence = (fence_match[1], _depth(line.prefix))
        else:
            end = _table_end(lines, index)
            if end is not None:
                table = lines[index:end]
                if config.NAME_COLUMN not in split_row(line.body):
                    result.extend(table)
                    index = end
                    continue
                stats.tables += 1
                result.extend(_rewrite_table(table, index + 1, lookup, stats))
                added, consumed = _add_stand(lines, end, line.prefix, stand, newline)
                if not result[-1].end:
                    # Datei endet ohne Zeilenumbruch: das bleibt so.
                    result[-1].end = newline
                    added[-1].end = ""
                result.extend(added)
                index = end + consumed
                continue
        result.append(line)
        index += 1

    return bom + "".join(line.text + line.end for line in result), stats
