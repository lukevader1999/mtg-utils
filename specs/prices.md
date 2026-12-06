# Spezifikation: `prices` – Cardmarket-Preise in Markdown-Notizen eintragen

Stand: umgesetzt. Gemeinsame Regeln stehen in [SPEC.md](../SPEC.md).

## 1. Ziel
Das Utility liest eine beliebige Markdown-Notiz, sucht zu jedem Kartennamen in Tabellen
die Cardmarket-Preise (Magic: The Gathering) und trägt sie in die Tabellen ein.
Ein Aufruf entspricht einem einmaligen Abruf.

## 2. Datenquelle
Öffentliche Cardmarket-Downloads, ohne Login oder API-Key. Kein Scraping.

- Produktkatalog: https://downloads.s3.cardmarket.com/productCatalog/productList/products_singles_1.json
- Price Guide: https://downloads.s3.cardmarket.com/productCatalog/priceGuide/price_guide_1.json

Struktur (geprüft am 05.12.2026):
- Katalog: `{version, createdAt, products: [{idProduct, name, idCategory, categoryName, idExpansion, idMetacard, dateAdded}]}`
- Price Guide: `{version, createdAt, priceGuides: [{idProduct, idCategory, avg, low, trend, avg1, avg7, avg30, avg-foil, low-foil, trend-foil, ...}]}`
- Größe: ca. 21 MB (Katalog) und 27 MB (Price Guide)
- Verknüpfung über `idProduct`

Einschränkungen:
- Preise gibt es nur zusammengefasst je Druck (`idProduct`). Sie lassen sich nicht
  nach Sprache, Zustand, Verkäuferland oder Händlertyp filtern.
- Die offizielle API ist keine Alternative: Laut
  [Cardmarket-Hilfe](https://help.cardmarket.com/en/cardmarket-api) werden derzeit
  keine neuen Anträge angenommen.

## 3. Aufruf
    python -m mtg_utils prices <pfad/zur/notiz.md> [--no-links] [--no-sort] [--dry-run] [--refresh]

- Vor den Preisen werden Kartennamen verlinkt ([links.md](links.md)), `--no-links` schaltet
  das ab. Damit ändern sich auch Zellen der Spalte `Name` und Zeilen außerhalb von Tabellen.

- `--dry-run`: Änderungen als Diff ausgeben, Datei nicht schreiben
- `--refresh`: Cache ignorieren und neu herunterladen

Aus Obsidian (siehe [SPEC.md](../SPEC.md), 3.2) verarbeitet der Befehl die gerade
geöffnete Notiz:

- Windows (CMD): `<Projekt>\.venv\Scripts\python.exe -m mtg_utils prices "{{file_path:absolute}}"`
- macOS: `<Projekt>/.venv/bin/python -m mtg_utils prices {{file_path:absolute}}`

## 4. Tabellenverarbeitung
- Bearbeitet werden alle Markdown-Tabellen mit einer Spalte `Name` (genau so geschrieben).
- Tabellen in Codeblöcken, andere Tabellen und sämtlicher übriger Text bleiben unverändert.
- Zielspalten: `Preis low`, `Preis Trend` und `Link`.
- Fehlende Zielspalten werden rechts angefügt.
- Der Befehl `prices` fügt rechts eine leere Spalte `Bemerkungen` an, wenn weder sie noch
  `Bemerkung` vorhanden ist. Ihr Inhalt wird nie geändert. `wants` und `missing` legen sie
  nicht an.
- Eine vorhandene Spalte `Preis` wird an derselben Position durch `Preis low` und
  `Preis Trend` ersetzt. Enthält sie Werte, werden diese verworfen.
- Vorhandene Werte in den Zielspalten werden bei jedem Lauf überschrieben.
- Bei Zeilen mit leerem Namen bleiben die Zielspalten leer.
- Der Befehl `prices` sortiert die Zeilen jeder Tabelle nach `Preis Trend` absteigend,
  Zeilen ohne Preis zuletzt, bei Gleichstand in der bisherigen Reihenfolge. `--no-sort`
  schaltet das ab. `wants` und `missing` behalten ihre eigene Sortierung.
- Die Spaltenreihenfolge der übrigen Spalten bleibt erhalten.
- Bearbeitete Tabellen werden sauber ausgerichtet ausgegeben.

## 5. Namensabgleich
Namen sind englische Kartennamen und stehen in einer von zwei Formen in der Zelle:
- reiner Text: `Sol Ring`
- Markdown-Link: `[Sol Ring](<url>)`, z. B. zu Scryfall oder Cardmarket

Bei einem Link wird nur der Linktext für den Abgleich verwendet. Das Linkziel wird
nicht ausgewertet. Die Zelle `Name` bleibt unverändert, der Link bleibt also erhalten.
Das gilt, wenn die Zelle aus genau einem Link besteht. Auch URLs mit Klammern oder
Query-Parametern werden korrekt erkannt. In Meldungen (`Nichts gefunden zu "<Name>"`,
Zusammenfassung) erscheint nur der Linktext.

Andere Formatierung (z. B. `[[Wikilinks]]` oder Fettdruck) und deutsche Namen werden
nicht aufgelöst.

Führende und nachfolgende Leerzeichen werden entfernt. Danach gilt in dieser Reihenfolge:
1. Exakter Treffer mit dem Katalognamen.
2. ` / ` und ` // ` werden gleichbehandelt.
3. Vorderseitenname (Teil vor dem Schrägstrich), nur wenn er zu genau einem vollen
   Namen führt.

Beispiele aus dem Katalog: `Delver of Secrets / Insectile Aberration` (doppelseitig),
`Fire // Ice` (Split-Karte).

- Kein Fuzzy-Matching, keine automatische Korrektur.
- Ohne Treffer steht in beiden Preisfeldern: `Nichts gefunden zu "<Name>"`
- Ein `|` im eingetragenen Text muss maskiert werden.

## 6. Preisermittlung
- Alle Produkte der gefundenen Karte (alle Drucke) berücksichtigen.
- `Preis low`: kleinster `low`-Wert über alle Drucke.
- `Preis Trend`: kleinster `trend`-Wert über alle Drucke.
- Beide Werte dürfen von verschiedenen Drucken stammen.
- Nur Non-Foil-Felder verwenden.
- Werte, die `null`, fehlend oder <= 0 sind, ignorieren.
- Karte gefunden, aber kein gültiger Wert: `Kein Preis verfügbar`
- Format: `1,56 €`
- Die Werte sind ungefilterte Richtwerte. Ausreißer beim Minimum werden bewusst
  akzeptiert (Beispiel Counterspell am 05.12.2026: kleinster `trend` 0,02 €,
  Median der Drucke 3,65 €).

### 6.1 Link
- Für jede gefundene Karte steht in der Spalte `Link`: `[Cardmarket](<url>)`
- Der Link enthält keine voreingestellten Filter. Er dient zum Prüfen der echten Angebote.
- Ohne Treffer oder bei leerem Namen bleibt die Zelle leer.
- Die URL-Vorlage liegt in `config.py`, der Katalogname wird URL-kodiert eingesetzt.
- Vorlage (im Browser geprüft):
  `https://www.cardmarket.com/en/Magic/Products/Search?searchString=<Name>`

## 7. Stand der Daten
Jede Notiz mit bearbeiteten Tabellen hat ganz oben, hinter einem Frontmatter, genau
eine Zeile, durch eine Leerzeile vom Folgenden getrennt:
`*Cardmarket-Preise, Stand: TT.MM.JJJJ*`
(Datum aus `createdAt` des Price Guide). Bei erneutem Lauf wird die Zeile
aktualisiert, nicht doppelt angelegt. Weitere Stand-Zeilen außerhalb von Codeblöcken,
etwa unter Tabellen aus früheren Versionen, werden entfernt.

## 8. Module
    mtg_utils/prices/
      config.py       URLs, Spaltennamen, Texte, Cache-Einstellungen
      downloader.py   Download und Cache
      catalog.py      JSON laden, Index Name -> Produkt-IDs
      pricing.py      Preisermittlung und Formatierung
      table.py        Preise in Tabellen eintragen
      models.py       Datenklassen

`pricing.py` und `table.py` arbeiten ohne Netzwerkzugriff.

## 9. Cache und Fehlerbehandlung
- Downloads im Ordner `.cache/` des Projekts ablegen (in `.gitignore`), 24 Stunden gültig.
  Der Pfad hängt nicht vom Arbeitsverzeichnis ab.
- Bei Downloadfehler, ungültigem JSON oder unerwarteter Struktur:
  verständliche Meldung, Exit-Code != 0, Notiz bleibt unverändert.
- Am Ende ausgeben: Anzahl Tabellen, gefundene Karten, nicht gefundene Namen.

## 10. Tests und Abnahme
Tests mit kleinen lokalen JSON- und Markdown-Fixtures:
- Tabelle mit `Preis`-Spalte, ohne Preisspalte und mit bereits gefüllten Zielspalten
- unbekannter Name (z. B. `Sodde Verdure`) ergibt die "Nichts gefunden"-Meldung und keinen Link
- leerer Name bleibt leer
- Name als reiner Text und als Markdown-Link ergibt dieselben Preise
- Link im Namen (auch mit Klammern oder Query-Parametern in der URL) bleibt unverändert
- unbekannter Name als Link: Meldung enthält nur den Linktext
- Karte mit mehreren Drucken ergibt die korrekten Minima
- Vorderseitenname findet die doppelseitige Karte
- ` / ` und ` // ` finden dieselbe Karte
- mehrdeutiger Vorderseitenname ergibt die "Nichts gefunden"-Meldung
- Linkspalte enthält den URL-kodierten Katalognamen
- Tabelle im Codeblock bleibt unverändert
- Text außerhalb der Tabellen bleibt unverändert
- genau eine Stand-Zeile oben, hinter dem Frontmatter; alte unter Tabellen verschwinden
- zweiter Lauf mit gleichen Daten ändert nichts, auch nicht an der Stand-Zeile

Manuelle Abnahme zusätzlich zu [SPEC.md](../SPEC.md), 6:
- Die geöffnete Notiz zeigt nach dem Aufruf aus Obsidian die neuen Preise.

## 11. Nicht im Umfang
Foil-Preise, Filter nach Sprache, Zustand oder Verkäuferland (auch nicht im Link),
Auswahl bestimmter Editionen, Zeitplanung, ein eigenes Obsidian-Plugin, Preisverlauf.
