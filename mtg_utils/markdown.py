"""Gemeinsame Funktionen für Markdown-Tabellen (ohne Dateizugriff)."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

BOM = "﻿"

# Einrückung und Zitatzeichen (auch Obsidian-Callouts) vor einer Zeile
_PREFIX = re.compile(r"[ \t]*(?:>[ \t]*)*")
_FENCE = re.compile(r"(`{3,}|~{3,})(.*)")
_CELL = re.compile(r"(?:\\.|[^|\\])*\\?")
_DELIMITER = re.compile(r":?-+:?")


@dataclass
class Line:
    text: str
    end: str

    @property
    def prefix(self) -> str:
        return _PREFIX.match(self.text).group()

    @property
    def body(self) -> str:
        return self.text[len(self.prefix) :]


@dataclass(frozen=True)
class Block:
    """Eine Tabelle oder eine einzelne andere Zeile: `lines[start:end]`."""

    start: int
    end: int
    is_table: bool = False
    is_code: bool = False
    is_indented: bool = False
    """Nur wegen der Einrückung Code, etwa auch ein verschachtelter Listenpunkt."""


def depth(prefix: str) -> int:
    return prefix.count(">")


def split_lines(text: str) -> tuple[str, list[Line], str]:
    """BOM, Zeilen samt Zeilenende und das Zeilenende für neue Zeilen."""
    bom = BOM if text.startswith(BOM) else ""
    lines = []
    for raw in re.findall(r"[^\n]*\n|[^\n]+\Z", text[len(bom) :]):
        content = raw.rstrip("\r\n")
        lines.append(Line(content, raw[len(content) :]))
    return bom, lines, "\r\n" if "\r\n" in text else "\n"


def frontmatter_end(lines: list[Line]) -> int:
    """Index der ersten Zeile hinter dem Frontmatter, 0 ohne Frontmatter."""
    if lines and lines[0].text.rstrip() == "---":
        for index, line in enumerate(lines[1:], start=1):
            if line.text.rstrip() == "---":
                return index + 1
    return 0


def frontmatter_value(text: str, key: str) -> str:
    """Einzeiliger Textwert aus dem Frontmatter, "" wenn er fehlt oder leer ist."""
    lines = [line.rstrip() for line in text.removeprefix(BOM).splitlines()]
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return ""
    for line in lines[1 : lines.index("---", 1)]:
        name, colon, value = line.partition(":")
        if colon and name == key:
            return _unquote(value.strip())
    return ""


def _unquote(value: str) -> str:
    """Anführungszeichen entfernen, auch mitkopierte wie bei "Als Pfad kopieren".

    Backslashes bleiben erhalten, außer sie sind in `"..."` verdoppelt.
    """
    if len(value) > 1 and value[0] == value[-1] == '"':
        value = re.sub(r'\\(["\\])', r"\1", value[1:-1])
    elif len(value) > 1 and value[0] == value[-1] == "'":
        value = value[1:-1].replace("''", "'")
    if len(value) > 1 and value[0] == value[-1] == '"':
        value = value[1:-1]
    return value.strip()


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
    level = 0
    pos = start
    while pos < len(text):
        char = text[pos]
        if char == "\\":
            pos += 2
            continue
        if char == opening:
            level += 1
        elif char == closing:
            level -= 1
            if level == 0:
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


def _delimiter_cells(line: Line) -> list[str] | None:
    if not _has_pipe(line.body):
        return None
    cells = split_row(line.body)
    return cells if all(_DELIMITER.fullmatch(c) for c in cells) else None


def _is_indented_code(prefix: str) -> bool:
    indent = prefix.split(">")[0]
    return len(indent.expandtabs(4)) >= 4


def _table_end(lines: list[Line], start: int) -> int | None:
    """Index hinter der Tabelle, die bei `start` beginnt, sonst None."""
    header = lines[start]
    if start + 1 >= len(lines) or not _has_pipe(header.body):
        return None
    if _is_indented_code(header.prefix):
        return None
    delimiter = lines[start + 1]
    if depth(delimiter.prefix) != depth(header.prefix):
        return None
    cells = _delimiter_cells(delimiter)
    if cells is None or len(cells) != len(split_row(header.body)):
        return None
    end = start + 2
    while (
        end < len(lines)
        and depth(lines[end].prefix) == depth(header.prefix)
        and _has_pipe(lines[end].body)
    ):
        end += 1
    return end


def scan(lines: list[Line]) -> Iterator[Block]:
    """Zeilen in Tabellen, Codeblock-Zeilen und sonstige Zeilen einteilen."""
    fence: tuple[str, int] | None = None  # Fence-Zeichenfolge und Zitattiefe
    index = 0
    while index < len(lines):
        line = lines[index]
        match = _FENCE.match(line.body)
        if fence is not None and depth(line.prefix) < fence[1]:
            fence = None
        if fence is not None:
            if match and match[1].startswith(fence[0]) and not match[2].strip():
                fence = None
            yield Block(index, index + 1, is_code=True)
        elif match and not (match[1][0] == "`" and "`" in match[2]):
            fence = (match[1], depth(line.prefix))
            yield Block(index, index + 1, is_code=True)
        else:
            end = _table_end(lines, index)
            if end is not None:
                yield Block(index, end, is_table=True)
                index = end
                continue
            indented = _is_indented_code(line.prefix)
            yield Block(index, index + 1, is_code=indented, is_indented=indented)
        index += 1


def _align(cell: str, width: int, delimiter: str) -> str:
    left, right = delimiter.startswith(":"), delimiter.endswith(":")
    if left and right:
        return cell.center(width)
    return cell.rjust(width) if right else cell.ljust(width)


def _delimiter(spec: str, width: int) -> str:
    left = ":" if spec.startswith(":") else ""
    right = ":" if spec.endswith(":") else ""
    return left + "-" * (width - len(left) - len(right)) + right


def render(header: list[str], specs: list[str], rows: list[list[str]]) -> list[str]:
    """Ausgerichtete Tabelle. `specs` sind die Trennzellen (für die Ausrichtung)."""
    widths = [max(3, *(len(r[i]) for r in [header, *rows])) for i in range(len(header))]

    def line(cells: list[str]) -> str:
        padded = (_align(c, w, s) for c, w, s in zip(cells, widths, specs))
        return "| " + " | ".join(padded) + " |"

    rule = [_delimiter(s, w) for s, w in zip(specs, widths)]
    return [line(header), "| " + " | ".join(rule) + " |", *map(line, rows)]
