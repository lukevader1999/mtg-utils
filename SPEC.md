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

## 3. Aufruf
    python -m mtg_prices <pfad/zur/notiz.md> [--dry-run] [--refresh]

- `--dry-run`: Änderungen als Diff ausgeben, Datei nicht schreiben
- `--refresh`: Cache ignorieren und neu herunterladen

## 4. Tabellenverarbeitung
- Bearbeitet werden alle Markdown-Tabellen mit einer Spalte `Name`.
- Andere Tabellen und sämtlicher übriger Text bleiben unverändert.
- Zielspalten: `Preis low` und `Preis Trend`.
- Fehlende Zielspalten werden rechts angefügt.
- Eine vorhandene Spalte `Preis` wird durch die zwei Zielspalten ersetzt.
  Enthält sie Werte, werden diese verworfen.
- Vorhandene Werte in den Zielspalten werden bei jedem Lauf überschrieben.
- Zeilen mit leerem Namen bleiben leer.
- Die Spaltenreihenfolge der übrigen Spalten bleibt erhalten.
- Bearbeitete Tabellen werden sauber ausgerichtet ausgegeben.

## 5. Namensabgleich
- Der Name muss exakt mit dem Katalognamen übereinstimmen.
- Erlaubte Normalisierung: führende und nachfolgende Leerzeichen entfernen.
- Kein Fuzzy-Matching, keine automatische Korrektur.
- Ohne Treffer steht in beiden Preisfeldern: `Nichts gefunden zu "<Name>"`
- Ein `|` im eingetragenen Text muss maskiert werden.

## 6. Preisermittlung
- Alle Produkte mit passendem Namen (alle Drucke) berücksichtigen.
- `Preis low`: kleinster `low`-Wert über alle Drucke.
- `Preis Trend`: kleinster `trend`-Wert über alle Drucke.
- Beide Werte dürfen von verschiedenen Drucken stammen.
- Nur Non-Foil-Felder verwenden.
- Werte, die `null`, fehlend oder <= 0 sind, ignorieren.
- Karte gefunden, aber kein gültiger Wert: `Kein Preis verfügbar`
- Format: `1,56 €`

## 7. Stand der Daten
Direkt unter jeder bearbeiteten Tabelle steht:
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

- `pricing.py` und `markdown.py` arbeiten ohne Netzwerkzugriff.
- Abhängigkeiten möglichst nur Standardbibliothek; `pytest` für Tests.
- Python 3.11 oder neuer, Type Hints.

## 9. Cache und Fehlerbehandlung
- Downloads in einem Cache-Ordner ablegen (in `.gitignore`), 24 Stunden gültig.
- Bei Downloadfehler, ungültigem JSON oder unerwarteter Struktur:
  verständliche Meldung, Exit-Code != 0, Notiz bleibt unverändert.
- Die Notiz erst schreiben, wenn alles verarbeitet ist (temporäre Datei, dann ersetzen).
- UTF-8 und vorhandene Zeilenenden (LF/CRLF) beibehalten.
- Am Ende ausgeben: Anzahl Tabellen, gefundene Karten, nicht gefundene Namen.

## 10. Tests und Abnahme
Tests mit kleinen lokalen JSON- und Markdown-Fixtures:
- Tabelle mit `Preis`-Spalte, ohne Preisspalte und mit bereits gefüllten Zielspalten
- unbekannter Name (z. B. `Sodde Verdure`) ergibt die "Nichts gefunden"-Meldung
- leerer Name bleibt leer
- Karte mit mehreren Drucken ergibt die korrekten Minima
- Text außerhalb der Tabellen bleibt unverändert
- zweiter Lauf mit gleichen Daten ändert nichts

## 11. Nicht im Umfang
Foil-Preise, Filter nach Sprache, Zustand oder Verkäuferland, Auswahl bestimmter
Editionen, Zeitplanung, Obsidian-Plugin, Preisverlauf.