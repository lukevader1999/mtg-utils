# Spezifikation: Cardmarket-Preise in Markdown-Notizen eintragen

## 1. Ziel
Ein Python-Kommandozeilenscript liest eine beliebige Markdown-Notiz, sucht zu jedem
Kartennamen in Tabellen die Cardmarket-Preise (Magic: The Gathering) und trägt sie
in die Tabellen ein. Ein Aufruf entspricht einem einmaligen Abruf.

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
    python -m mtg_prices <pfad/zur/notiz.md> [--dry-run] [--refresh]

- `--dry-run`: Änderungen als Diff ausgeben, Datei nicht schreiben
- `--refresh`: Cache ignorieren und neu herunterladen

### 3.1 Setup mit venv
Das Script läuft unter Windows und macOS und ist nicht an ein Betriebssystem gebunden.
Voraussetzung ist Python 3.11 oder neuer. Installation im Projektordner:

Windows (PowerShell):

    py -m venv .venv
    .venv\Scripts\python -m pip install -e ".[dev]"

macOS:

    python3 -m venv .venv
    .venv/bin/python -m pip install -e ".[dev]"

- Das venv muss nicht aktiviert werden, der Aufruf nutzt direkt dessen Python.
- Durch die Installation funktioniert `python -m mtg_prices` aus jedem Arbeitsverzeichnis.
- Jeder Rechner bekommt ein eigenes `.venv` (in `.gitignore`).

### 3.2 Aufruf aus Obsidian
Das Script soll aus einer Notiz heraus über das Plugin
[Shell commands](obsidian://show-plugin?id=obsidian-shellcommands) ausführbar sein.
Der Befehl verarbeitet die gerade geöffnete Notiz. Je Betriebssystem wird im Plugin
der passende Befehl hinterlegt (`<Projekt>` = absoluter Pfad zum Projektordner):

- Windows (CMD): `<Projekt>\.venv\Scripts\python.exe -m mtg_prices "{{file_path:absolute}}"`
  Die Anführungszeichen sind nötig, weil das Plugin bei CMD nichts maskiert.
- macOS: `<Projekt>/.venv/bin/python -m mtg_prices {{file_path:absolute}}`
  Ohne Anführungszeichen, weil das Plugin hier selbst maskiert (noch zu testen).

Anforderungen:
- Pfade mit Leerzeichen und Umlauten funktionieren. Das Quoting, auch eines
  Projektpfads mit Leerzeichen, ist auf beiden Systemen im Plugin zu testen.
- Keine Rückfragen oder Eingaben während des Laufs.
- Die Ausgabe ist kurz, damit sie als Obsidian-Benachrichtigung lesbar ist.
  Fehlermeldungen gehen nach stderr.
- Die Ausgabe ist auch unter Windows korrekt kodiert (`€`, Umlaute).
- Die README beschreibt die Einrichtung im Plugin.

## 4. Tabellenverarbeitung
- Bearbeitet werden alle Markdown-Tabellen mit einer Spalte `Name` (genau so geschrieben).
- Tabellen in Codeblöcken, andere Tabellen und sämtlicher übriger Text bleiben unverändert.
- Zielspalten: `Preis low`, `Preis Trend` und `Link`.
- Fehlende Zielspalten werden rechts angefügt.
- Eine vorhandene Spalte `Preis` wird an derselben Position durch `Preis low` und
  `Preis Trend` ersetzt. Enthält sie Werte, werden diese verworfen.
- Vorhandene Werte in den Zielspalten werden bei jedem Lauf überschrieben.
- Bei Zeilen mit leerem Namen bleiben die Zielspalten leer.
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
Unter jeder bearbeiteten Tabelle steht, durch eine Leerzeile getrennt:
`*Cardmarket-Preise, Stand: TT.MM.JJJJ*`
(Datum aus `createdAt` des Price Guide). Bei erneutem Lauf wird die Zeile
aktualisiert, nicht doppelt angelegt.

## 8. Architektur (modular)
    mtg_prices/
      __main__.py     Einstiegspunkt
      cli.py          Argumente, Ablauf, Ausgabe
      config.py       URLs, Spaltennamen, Cache-Einstellungen
      downloader.py   Download und Cache
      catalog.py      JSON laden, Index Name -> Produkt-IDs
      pricing.py      Preisermittlung und Formatierung
      markdown.py     Tabellen parsen, ändern, serialisieren
      models.py       Datenklassen
    tests/
    pyproject.toml    Paketdefinition, Extra `dev` mit pytest
    README.md         Setup und Obsidian-Einrichtung

- Plattformunabhängig: Pfade über `pathlib`, keine betriebssystemspezifischen Befehle.
- `pricing.py` und `markdown.py` arbeiten ohne Netzwerkzugriff.
- Abhängigkeiten möglichst nur Standardbibliothek; `pytest` für Tests.
- Python 3.11 oder neuer, Type Hints.

## 9. Cache und Fehlerbehandlung
- Downloads im Ordner `.cache/` des Projekts ablegen (in `.gitignore`), 24 Stunden gültig.
  Der Pfad hängt nicht vom Arbeitsverzeichnis ab.
- Bei Downloadfehler, ungültigem JSON oder unerwarteter Struktur:
  verständliche Meldung, Exit-Code != 0, Notiz bleibt unverändert.
- Die Notiz erst schreiben, wenn alles verarbeitet ist (temporäre Datei, dann ersetzen).
- UTF-8 und vorhandene Zeilenenden (LF/CRLF) beibehalten.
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
- zweiter Lauf mit gleichen Daten ändert nichts, auch nicht an der Stand-Zeile

Manuelle Abnahme unter Windows und macOS:
- Installation nach 3.1 in einem frischen venv
- Aufruf aus Obsidian nach 3.2 mit einer Notiz, deren Pfad Leerzeichen und Umlaute enthält
- Die geöffnete Notiz zeigt danach die neuen Preise

## 11. Nicht im Umfang
Foil-Preise, Filter nach Sprache, Zustand oder Verkäuferland (auch nicht im Link),
Auswahl bestimmter Editionen, Zeitplanung, ein eigenes Obsidian-Plugin, Preisverlauf.
