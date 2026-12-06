"""Kartennamen einer Notiz mit Scryfall verlinken (ohne Netzwerkzugriff).

Verlinkt wird ein Name nur, wenn er allein am Anfang einer Zeile oder eines
Listenpunkts steht (auch in Kombos wie `A + B`) oder in der Tabellenspalte `Name`.
Fließtext bleibt unverändert, weil viele Wörter auch Kartennamen sind.
"""

import re
from collections.abc import Callable

from .markdown import (
    Line,
    escape_cell,
    frontmatter_end,
    render,
    scan,
    split_lines,
    split_row,
)

NAME_COLUMN = "Name"

# Liefert zu einem möglichen Kartennamen den Ersatztext, sonst None
Replace = Callable[[str], str | None]

_LIST = re.compile(r"(?:[-*+]|\d+[.)])[ \t]+(?:\[.\][ \t]+)?")
_AMOUNT = re.compile(r"\d+x?[ \t]+")
_COMBO = re.compile(r"([ \t]+\+[ \t]+)")
# Beginn eines Kommentars hinter dem Namen
_COMMENT = re.compile(r"[ \t]*\(|[ \t]+[-–—][ \t]|:[ \t]")


def link(name: str, url: str) -> str:
    return f"[{name}]({url.replace('(', '%28').replace(')', '%29')})"


def _name(text: str, replace: Replace) -> tuple[str, bool]:
    """`text` mit verlinktem Namen am Anfang; True, wenn dahinter ein Kommentar steht."""
    # Erst der ganze Text, dann ohne Kommentar: Namen dürfen selbst `: ` enthalten.
    ends = [len(text), *(m.start() for m in _COMMENT.finditer(text))]
    for end in ends:
        name = text[:end].rstrip()
        if not name or "[" in name:
            continue
        new = replace(name)
        if new is not None:
            return new + text[len(name) :], end < len(text)
    # Der Satz geht hinter dem Namen weiter. Einzelne Wörter zählen hier nicht,
    # zu viele Satzanfänge wären sonst Karten.
    words = list(re.finditer(r"\S+", text))
    for count in range(len(words) - 1, 1, -1):
        name = text[: words[count - 1].end()]
        if not words[count].group()[0].islower() or "[" in name:
            continue
        new = replace(name)
        if new is not None:
            return new + text[len(name) :], True
    return text, _COMMENT.search(text) is not None


def _line(body: str, replace: Replace) -> str:
    start = 0
    for pattern in (_LIST, _AMOUNT):
        match = pattern.match(body, start)
        if match:
            start = match.end()
    parts = _COMBO.split(body[start:])
    for index in range(0, len(parts), 2):
        parts[index], commented = _name(parts[index], replace)
        if commented:  # Ein `+` im Kommentar gehört nicht zur Kombo.
            break
    return body[:start] + "".join(parts)


def _table(table: list[Line], replace: Replace) -> list[Line]:
    header = split_row(table[0].body)
    if NAME_COLUMN not in header:
        return table
    column = header.index(NAME_COLUMN)
    rows = [split_row(line.body) for line in table[2:]]
    # Fehlerhafte Zeilen nicht neu ausgeben, sonst gingen Zellen verloren.
    if any(len(row) > len(header) for row in rows):
        return table
    changed = False
    for row in rows:
        row += [""] * (len(header) - len(row))
        name = row[column]
        new = replace(name) if name and "[" not in name else None
        if new is not None:
            row[column] = escape_cell(new)
            changed = True
    if not changed:
        return table
    rendered = render(header, split_row(table[1].body), rows)
    return [Line(old.prefix + new, old.end) for old, new in zip(table, rendered)]


def transform(text: str, replace: Replace) -> str:
    bom, lines, _ = split_lines(text)
    top = frontmatter_end(lines)
    result: list[Line] = []
    for block in scan(lines):
        part = lines[block.start : block.end]
        if block.start >= top:
            if block.is_table:
                part = _table(part, replace)
            else:
                line = part[0]
                nested = block.is_indented and _LIST.match(line.body)
                if (not block.is_code or nested) and not line.body.startswith("#"):
                    new = line.prefix + _line(line.body, replace)
                    part = [Line(new, line.end)]
        result.extend(part)
    return bom + "".join(line.text + line.end for line in result)
