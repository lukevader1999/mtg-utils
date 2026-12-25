"""Kopien in einem Decktext ändern: Text rein, Text raus (Moxfield-CSV oder Textliste).

Zeilen, die eine Änderung nicht betrifft, bleiben Zeichen für Zeichen gleich.
"""

import csv
import io
import re
from dataclasses import dataclass, field

from ..collection import config as columns
from ..collection.moxfield import BOM
from ..errors import MtgUtilsError
from ..names import match_key
from . import config
from .text import FOIL_MARK, LINE, PRINTING, PRINTING_PARTS, is_moxfield_csv

_FINISHES = {"f": "foil", "e": "etched"}


@dataclass(frozen=True)
class _Entry:
    """Eine Kartenzeile: Name und Druckangabe, ohne Anzahl."""

    name: str
    set: str = ""
    number: str = ""
    finish: str = ""
    proxy: bool = False
    suffix: str = ""
    """Druckangabe im Wortlaut (nur Textliste)."""
    columns: dict[str, str] = field(default_factory=dict)
    """Alle Spalten (nur CSV)."""

    @property
    def printed(self) -> bool:
        return bool(self.set or self.finish or self.proxy)

    def same_print(self, other: "_Entry") -> bool:
        def key(e: _Entry) -> tuple[object, ...]:
            return match_key(e.name), e.set, e.number, e.finish, e.proxy
        return key(self) == key(other)


class _TextList:
    def __init__(self, text: str) -> None:
        self.lines = text.splitlines(keepends=True)

    def entries(self) -> list[tuple[int, int, _Entry]]:
        """(Zeilenindex, Anzahl, Karte) je Kartenzeile."""
        found = []
        for index, raw in enumerate(self.lines):
            line = raw.strip()
            if not line or line.startswith(config.LIST_IGNORED_PREFIXES):
                continue
            match = LINE.match(PRINTING.sub("", line))
            if not match:
                continue
            tail, parts, foil = PRINTING.search(line), PRINTING_PARTS.search(line), FOIL_MARK.search(line)
            number = (parts.group(2) or "").lower() if parts else ""
            found.append((index, int(match.group(1) or 1), _Entry(
                match.group(2), parts.group(1).lower() if parts else "", "" if number.startswith("*") else number,
                _FINISHES[foil.group(1).lower()] if parts and foil else "", suffix=tail.group() if tail else "")))
        return found

    def set_count(self, index: int, count: int) -> None:
        raw = self.lines[index]
        start = len(raw) - len(raw.lstrip())
        match = LINE.match(PRINTING.sub("", raw.strip()))
        if match and match.group(1):
            self.lines[index] = raw[:start] + str(count) + raw[start + match.end(1):]
        else:  # Zeile ohne Anzahl
            self.lines[index] = f"{raw[:start]}{count} {raw[start:]}"

    def append(self, entry: _Entry) -> None:
        suffix = entry.suffix
        if not suffix and entry.set:
            mark = {"foil": " *F*", "etched": " *E*"}.get(entry.finish, "")
            suffix = f" ({entry.set.upper()})" + (f" {entry.number}" if entry.number else "") + mark
        _append(self.lines, f"1 {entry.name}{suffix}")


class _Csv:
    def __init__(self, text: str) -> None:
        self.lines: list[str] = []
        pending = ""
        for part in re.findall(r"[^\n]*\n|[^\n]+", text):  # Felder in Anführungszeichen dürfen Zeilenumbrüche enthalten
            pending += part
            if pending.count('"') % 2 == 0:
                self.lines.append(pending)
                pending = ""
        if pending:
            self.lines.append(pending)
        self.header = self._fields(self.lines[0].removeprefix(BOM))
        self.quoting = csv.QUOTE_ALL if self.lines[0].removeprefix(BOM).startswith('"') else csv.QUOTE_MINIMAL

    @staticmethod
    def _fields(line: str) -> list[str]:
        return next(csv.reader(io.StringIO(line, newline="")), [])

    def _format(self, row: list[str]) -> str:
        out = io.StringIO()
        csv.writer(out, quoting=self.quoting, lineterminator="").writerow(row)
        return out.getvalue()

    def entries(self) -> list[tuple[int, int, _Entry]]:
        found = []
        for index, line in enumerate(self.lines[1:], start=1):
            row = dict(zip(self.header, self._fields(line)))
            name, count = row.get(columns.MOXFIELD_NAME, "").strip(), row.get(columns.MOXFIELD_COUNT, "").strip()
            if name and count.isdecimal():
                found.append((index, int(count), _Entry(
                    name, row.get(columns.MOXFIELD_EDITION, "").strip().lower(),
                    row.get(columns.MOXFIELD_NUMBER, "").strip().lower(),
                    row.get(columns.MOXFIELD_FOIL, "").strip().lower(),
                    row.get(columns.MOXFIELD_PROXY, "").strip().lower() == "true", columns=row)))
        return found

    def set_count(self, index: int, count: int) -> None:
        line = self.lines[index]
        row = self._fields(line)
        row[self.header.index(columns.MOXFIELD_COUNT)] = str(count)
        self.lines[index] = self._format(row) + line[len(line.rstrip("\r\n")):]

    def append(self, entry: _Entry) -> None:
        row = entry.columns or {
            columns.MOXFIELD_EDITION: entry.set, columns.MOXFIELD_NUMBER: entry.number, columns.MOXFIELD_FOIL: entry.finish}
        row = {**row, columns.MOXFIELD_COUNT: "1", columns.MOXFIELD_NAME: entry.name}
        _append(self.lines, self._format([row.get(c, "") for c in self.header]))


def _append(lines: list[str], line: str) -> None:
    """Zeile anhängen, mit dem Zeilenende der vorhandenen Zeilen."""
    end = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += end
    lines.append(line + end)


def _open(text: str) -> _TextList | _Csv:
    return _Csv(text) if is_moxfield_csv(text) else _TextList(text)


def _put(text: str, entry: _Entry) -> str:
    """Eine Kopie dazu: vorhandene Zeile erhöhen (bei einer Druckangabe nur die desselben Drucks), sonst neue Zeile."""
    deck = _open(text)
    for index, count, other in deck.entries():
        if entry.same_print(other) if entry.printed else match_key(entry.name) == match_key(other.name):
            deck.set_count(index, count + 1)
            break
    else:
        deck.append(entry)
    return "".join(deck.lines)


def _take(text: str, name: str) -> tuple[str, _Entry]:
    deck = _open(text)
    for index, count, entry in deck.entries():
        if count and match_key(entry.name) == match_key(name):
            if count > 1:
                deck.set_count(index, count - 1)
            else:
                del deck.lines[index]
            return "".join(deck.lines), entry
    raise MtgUtilsError(f"„{name}“ steht nicht in dieser Liste.")


def add(text: str, name: str, printing: tuple[str, str, str] | None = None) -> str:
    """Eine Kopie hinzufügen. `printing` (Set, Sammlernummer, Ausführung) gilt nur für eine neue Zeile."""
    known = any(match_key(entry.name) == match_key(name) for _, _, entry in _open(text).entries())
    return _put(text, _Entry(name) if known or printing is None else _Entry(name, *printing))


def remove(text: str, name: str) -> str:
    """Eine Kopie aus der ersten passenden Zeile entfernen; bei 0 entfällt die Zeile."""
    return _take(text, name)[0]


def move(source: str, target: str, name: str) -> tuple[str, str]:
    """Eine Kopie samt Druckangabe verschieben: (neue Quelle, neues Ziel).

    Ein leeres Ziel übernimmt das Format der Quelle, damit keine CSV-Spalte verloren geht.
    """
    rest, entry = _take(source, name)
    if not target.strip() and is_moxfield_csv(source):
        header = _Csv(source).lines[0].removeprefix(BOM)
        target = header if header.endswith("\n") else header + "\n"
    return rest, _put(target, entry)
