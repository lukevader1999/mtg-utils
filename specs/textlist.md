# Spezifikation: `textlist` – Moxfield-CSV als Textliste

Stand: umgesetzt. Gemeinsame Regeln stehen in [SPEC.md](../SPEC.md).

## 1. Ziel
Wandelt eine Moxfield-CSV (Deck- oder Sammlungs-Export) in eine Textliste um, die man in
Moxfield bei einem Deck unter „Import“ bzw. „Bulk Edit“ einfügen kann.

## 2. Aufruf
    python -m mtg_utils textlist <datei.csv> [--output <datei.txt>] [--stdout] [--no-proxies] [--dry-run]

- Ohne Option entsteht `<csv-name>.txt` im Ordner der CSV (`~` ist erlaubt). `--output` / `-o`
  wählt eine andere Zieldatei; eine vorhandene Datei wird ersetzt. Die CSV selbst wird nie
  überschrieben (Fehler).
- `--stdout` und `--dry-run` geben die Liste aus, statt zu schreiben.
- Proxys zählen mit; `--no-proxies` lässt Karten mit `Proxy=True` weg.
- Ausgabe: `<Zeilen> Zeilen (<Karten> Karten) -> <Datei>`.

## 3. Format
Eine Zeile `<Anzahl> <Name>`, nach Name sortiert (ohne Beachtung der Groß-/Kleinschreibung),
UTF-8, Zeilenende LF. Dieselbe Karte in mehreren Drucken oder Zeilen wird zusammengezählt
(Edition, Sammlernummer, Sprache und Foil entfallen); der Name steht so wie beim ersten
Vorkommen, auch `Vorderseite // Rückseite`.

## 4. Fehler
Datei fehlt oder ist nicht UTF-8, Spalten `Count`/`Name` fehlen, ungültige Zeile, keine Karten,
Ausgabe wäre die CSV selbst. Meldung auf stderr, Exit-Code != 0, nichts wird geschrieben.

## 5. Module
`mtg_utils/collection/textlist.py` (`to_text`, ohne Dateizugriff); Dateizugriff und Argumente in
`cli.py`. Das Einlesen übernimmt `collection/moxfield.py`.

## 6. Tests
`tests/test_textlist.py`: Sortierung und Zusammenzählen, Standardziel, `--output`, `--stdout`,
`--dry-run`, `--no-proxies`, Fehlerfälle.

## 7. Nicht im Umfang
Editionen/Sammlernummern in der Liste, andere Quellen als Moxfield, Netzwerk (es werden keine
Daten bei Scryfall abgefragt).
