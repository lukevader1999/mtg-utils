"""Tag-Abschnitte in eine Notiz schreiben (ohne Netzwerk).

Erzeugt werden eine Statuszeile und zwei Abschnitte mit festen Überschriften, je mit
einer Tabelle. Beim erneuten Lauf werden sie ersetzt, alles andere bleibt erhalten.
"""

import re
from dataclasses import dataclass
from urllib.parse import quote, unquote

from ..markdown import (
    Line,
    escape_cell,
    frontmatter_end,
    render,
    scan,
    split_lines,
    split_row,
)
from ..tags.models import Tag
from . import config
from .models import CardMatch, DeckStats, TagCount

_STATUS = re.compile(config.STATUS_PATTERN)
_HEADINGS = (config.DIRECT_HEADING, config.INHERITED_HEADING)
_SPECS = ["---", "---:", "---:", "---"]
_SLUG = re.compile(r"otag%3A([^+)\s]+)")


@dataclass(frozen=True)
class _Section:
    start: int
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
        text = lines[block.start].text.rstrip()
        if not (
            any(text == f"## {h}" for h in _HEADINGS)
            or text.startswith(f"## {config.CARDS_PREFIX}")
        ):
            continue
        rest = [b for b in blocks[position + 1 :] if lines[b.start].text.strip()]
        if rest and rest[0].is_table and not lines[rest[0].start].prefix:
            sections.append(_Section(block.start, _skip_blank(lines, rest[0].end)))
    return sections


def _row(count: TagCount, total: int, colors: str, marked: bool) -> list[str]:
    url = config.TAG_URL_TEMPLATE.format(
        slug=quote(count.tag.slug, safe="-"), colors=colors.lower() or config.COLORLESS
    )
    label = escape_cell(count.tag.label)
    return [f"[{label}]({url})", str(count.cards), f"{round(100 * count.cards / total)} %",
            config.MARK_MARK if marked else ""]


def _section(
    heading: str, counts: list[TagCount], stats: DeckStats, top: int, newline: str
) -> list[Line]:
    header = [config.TAG_COLUMN, config.COUNT_COLUMN, config.SHARE_COLUMN, config.MARK_COLUMN]
    wanted = {tag.id for tag, _ in stats.matches}
    # Markierte Tags bleiben auch außerhalb der Top-Zeilen sichtbar, sonst ginge die Markierung verloren.
    shown = counts[:top] + [c for c in counts[top:] if c.tag.id in wanted]
    rows = [_row(c, stats.total, stats.colors, c.tag.id in wanted) for c in shown]
    lines = [Line(f"## {heading}", newline)]
    lines.extend(Line(t, newline) for t in render(header, _SPECS, rows))
    lines.append(Line("", newline))
    return lines


def _cards_section(
    tag: Tag, matches: list[CardMatch], newline: str
) -> list[Line]:
    header = [config.NAME_COLUMN, config.COPIES_COLUMN, config.DIRECT_COLUMN]
    rows = [
        [
            escape_cell(f"[{m.name}]({m.url.replace('(', '%28').replace(')', '%29')})"),
            str(m.copies),
            config.DIRECT_MARK if m.direct else "",
        ]
        for m in matches
    ]
    lines = [Line("## " + config.CARDS_HEADING.format(label=tag.label), newline)]
    lines.extend(Line(t, newline) for t in render(header, ["---", "---:", "---"], rows))
    lines.append(Line("", newline))
    return lines


def _put_status(lines: list[Line], status: str, newline: str) -> list[Line]:
    for block in scan(lines):
        if not (block.is_table or block.is_code) and _STATUS.fullmatch(
            lines[block.start].text.strip()
        ):
            result = list(lines)
            result[block.start] = Line(status, lines[block.start].end)
            return result
    position = _skip_blank(lines, frontmatter_end(lines))
    added = [Line(status, newline)]
    if position < len(lines) and lines[position].text.strip():
        added.append(Line("", newline))
    result = list(lines)
    result[position:position] = added
    return result


def marked_slugs(text: str) -> list[str]:
    """Slugs der Tags, deren Zeile in der Spalte `Anzeigen` etwas stehen hat."""
    _, lines, _ = split_lines(text)
    slugs: list[str] = []
    for section in _find_sections(lines):
        if lines[section.start].text.startswith(f"## {config.CARDS_PREFIX}"):
            continue
        table = [l for l in lines[section.start + 1 : section.end] if l.text.strip()]
        header = split_row(table[0].body)
        if config.MARK_COLUMN not in header or config.TAG_COLUMN not in header:
            continue
        mark, tag = header.index(config.MARK_COLUMN), header.index(config.TAG_COLUMN)
        for line in table[2:]:
            cells = split_row(line.body)
            found = _SLUG.search(cells[tag]) if tag < len(cells) else None
            if found and mark < len(cells) and cells[mark].strip():
                slugs.append(unquote(found[1]))
    return slugs


def update(text: str, stats: DeckStats, top: int) -> str:
    """Statuszeile und Abschnitte ersetzen oder anlegen."""
    bom, lines, newline = split_lines(text)
    sections = _find_sections(lines)
    body = _section(config.DIRECT_HEADING, stats.direct, stats, top, newline)
    if stats.inherited:
        body += _section(config.INHERITED_HEADING, stats.inherited, stats, top, newline)
    for tag, matches in stats.matches:
        body += _cards_section(tag, matches, newline)

    result = list(lines)
    if sections:
        first = sections[0].start
        for section in reversed(sections):
            del result[section.start : section.end]
        result[first:first] = body
    else:
        if result and result[-1].text.strip():
            result.append(Line("", newline))
        result.extend(body)
    while result and not result[-1].text.strip():
        result.pop()
    for index, line in enumerate(result):
        if not line.end:
            result[index] = Line(line.text, newline)
    result = _put_status(
        result, config.STATUS_TEMPLATE.format(total=stats.total, tagged=stats.tagged), newline
    )
    return bom + "".join(line.text + line.end for line in result)
