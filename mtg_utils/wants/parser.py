"""Gespeicherte Wishlist-Seite lesen (ohne Netzwerkzugriff)."""

import re
from html.parser import HTMLParser

from ..errors import MtgUtilsError
from .models import Entry, Wishlist

_SECTION_ID = "WantsListTable"
_LIST_LINK = re.compile(r"/Wants/(\d+)(?:/|$)")


class _Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.counter = ""
        self.rows: list[dict[str, str]] = []
        self.list_ids: set[str] = set()
        self._sections = 0  # Verschachtelungstiefe ab dem gesuchten Abschnitt
        self._in_counter = False
        self._in_body = False
        self._in_link = False
        self._row: dict[str, str] | None = None
        self._cell: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key: value or "" for key, value in attrs}
        if tag == "section" and (self._sections or attributes.get("id") == _SECTION_ID):
            self._sections += 1
        if not self._sections:
            return
        if tag == "h2" and not self.counter:
            self._in_counter = True
        elif tag == "tbody":
            self._in_body = True
        elif tag == "tr" and self._in_body:
            self._row = {}
        elif tag == "td" and self._row is not None:
            classes = attributes.get("class", "").split()
            self._cell = next((c for c in ("amount", "name") if c in classes), None)
            if self._cell:
                self._row.setdefault(self._cell, "")
        elif tag == "a" and self._row is not None:
            self._in_link = True
            match = _LIST_LINK.search(attributes.get("href", ""))
            if match:
                self.list_ids.add(match[1])

    def handle_endtag(self, tag: str) -> None:
        if not self._sections:
            return
        if tag == "section":
            self._sections -= 1
        elif tag == "h2":
            self._in_counter = False
        elif tag == "tbody":
            self._in_body = False
        elif tag == "tr" and self._row is not None:
            if "name" in self._row:
                self.rows.append(self._row)
            self._row = None
        elif tag == "td":
            self._cell = None
        elif tag == "a":
            self._in_link = False

    def handle_data(self, data: str) -> None:
        if self._in_counter:
            self.counter += data
        elif self._row is not None and self._cell:
            if self._cell == "amount" or self._in_link:
                self._row[self._cell] += data


def parse(html: str) -> Wishlist:
    page = _Page()
    page.feed(html)
    page.close()
    if not page.rows:
        raise MtgUtilsError(
            "Keine Karten in der Datei gefunden. Ist es die gespeicherte Wishlist-Seite "
            "(eingeloggt, nicht die Login-Seite)?"
        )
    entries = []
    for row in page.rows:
        name = " ".join(row["name"].split())
        amount = row.get("amount", "").strip()
        if not name or not amount.isdecimal() or int(amount) < 1:
            raise MtgUtilsError("Wishlist-Seite: Zeile ohne lesbaren Namen oder Anzahl.")
        entries.append(Entry(name, int(amount)))

    numbers = [int(n) for n in re.findall(r"\d+", page.counter)]
    if len(numbers) != 2:
        raise MtgUtilsError("Wishlist-Seite: Zähler zum Gegenprüfen nicht gefunden.")
    total = sum(e.amount for e in entries)
    if numbers != [len(entries), total]:
        raise MtgUtilsError(
            f"Wishlist-Seite unvollständig: laut Zähler {numbers[0]} Einträge mit "
            f"{numbers[1]} Karten, gelesen {len(entries)} mit {total}."
        )
    if len(page.list_ids) != 1:
        raise MtgUtilsError("Wishlist-Seite: Listen-ID nicht eindeutig erkennbar.")
    return Wishlist(page.list_ids.pop(), tuple(entries))
