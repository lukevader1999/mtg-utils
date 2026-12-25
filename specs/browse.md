# Sammlung durchsuchen und alle Karten eines Tags

Stand: umgesetzt (Abgleich mit dem Code am 25.12.2026).
Gemeinsame Regeln stehen in [AGENTS.md](../AGENTS.md), die übrige Web-Oberfläche in [web.md](web.md).

## 1. Ziel
Die eigene Sammlung bzw. alle Karten eines Tags filtern, sortieren und auswerten. Beide Ansichten
teilen sich Oberfläche und Code.

## 2. Meine Sammlung
- **Meine Sammlung:** `GET /api/collection/cards` liefert je Druck und Ausführung der neuesten CSV
  (ohne Proxys) eine Karte mit `set`, `set_name`, `number`, `released`, `rarity`, `colors`,
  `color_identity`, `oracle_text`, `finish`, `languages`, `copies`, `modified`, `paid` (mittlerer
  Kaufpreis) und `price` (Cardmarket-Trend der Ausführung), dazu `tags`, `unknown`, `price_date`,
  `source`. Die Druckdaten kommen aus dem Kartenindex (Set und Nummer), sonst von Scryfall
  `cards/collection`; unbekannte Drucke werden über den Namen gefunden. Filtern und Sortieren
  passiert im Browser; je 200 Karten, „Mehr anzeigen“ lädt weitere. Karten ohne Wert für die
  Sortierung stehen am Ende. „Exportieren“ fasst Drucke einer Karte zusammen.

Filter: Text (Name, Typ, Regeltext), Tags, Set, Kartentyp, Seltenheit, Farben, Foil, Sprache, im Deck,
Manawert, Preis, Anzahl. Sortierungen: Name, Preis, Gesamtwert, Anzahl, zuletzt geändert, Manawert,
Farbe, Kartentyp, Seltenheit, Erscheinungsdatum, Set und Nummer, EDHREC-Rang, Kaufpreis, Wertänderung.
In „Alle Karten eines Tags“ entfallen die Angaben zum Druck; dazu kommen die Filter „nur in
Sammlung“/„nicht in Sammlung“ und „nur direkt getaggt“ sowie die Sortierung nach Besitz.

## 3. Schnittstelle
Antworten und Fehlerformat wie in [web.md](web.md), Abschnitt 4.

| Route | Zweck |
| --- | --- |
| `GET /api/collection/cards` | Alle Drucke der Sammlung mit Preis und Tags („Meine Sammlung“, siehe Abschnitt 3); ohne Sammlung `400` |
| `GET /api/tags/<slug>/cards` | Alle Karten eines Tags samt Kind-Tags (siehe Abschnitt 4); unbekannter Tag `400` |

## 4. Alle Karten eines Tags
- **Alle Karten eines Tags:** `GET /api/tags/<slug>/cards` liefert alle Karten mit dem Tag oder
  einem seiner Nachfahren (laut Tag-Datei) mit den Feldern von „Meine Sammlung“ (Druck: der eigene,
  sonst der von Scryfall gewählte, siehe „Welcher Druck“ in [web.md](web.md)), dazu `direct` (direkt getaggt), `owned` (Anzahl in der Sammlung, `null` ohne
  Sammlung) und `price` (Cardmarket-Trend des eigenen Drucks, sonst der kleinste aller Produkte des Namens laut Katalog), sowie
  `tag` `{slug, label, search_uri}`, `tags`, `missing` (von Scryfall nicht gelieferte Karten),
  `owned_known`, `price_date`. Unbekannter Tag: `400`. Die Karten kommen nach `oracle_id`
  aus dem Kartenindex, sonst von Scryfall `cards/collection`. In der Oberfläche
  (`source=tag&tag=<slug>`) teilen sich die Ansicht und „Meine Sammlung“ Filter und Sortierungen;
  jede Ansicht hat aber ihren eigenen Zustand. Einstiege: „Alle Karten“ im Kopf eines Tags, „↗ alle“
  in der Tag-Liste, Tag-Chips im Kartendialog (außer in Deck- und Sammlungsansicht, dort öffnen sie
  den Tag links). Die Farben sind mit der Farbidentität des Decks vorbelegt, Standardsortierung ist
  der EDHREC-Rang. Die Auswertung (Typen, Manakurve ohne Länder) bezieht sich auf die gefilterten
  Karten; ein Klick filtert darauf.

## 5. Module
    mtg_utils/web/browse.py         Drucke und Karten, Preise, Tags
    mtg_utils/web/static/browse.js  Filter, Sortierung, Auswertung

## 6. Tests
`tests/test_browse.py`, ohne Netz: Sammlung und Tag-Ansicht.
