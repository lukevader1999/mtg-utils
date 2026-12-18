# Spezifikation: `links` – Kartennamen mit Scryfall verlinken

Diese Funktionalität ist entstanden um Kartennamen in Obsidian mit Links auf die Karten in Scryfall zu ersetzen.

Stand: umgesetzt. Gemeinsame Regeln stehen in [SPEC.md](../SPEC.md).

## Aufruf
    python -m mtg_utils links <notiz.md> [--dry-run] [--refresh]

`prices` führt denselben Schritt vor den Preisen aus (`--no-links` schaltet ihn ab).

## Regeln
Aus `Name` wird `[Name](<Scryfall-URL>)`; der Linktext bleibt wie geschrieben.

Verlinkt wird ein Name nur
- am Anfang einer Zeile oder eines Listenpunkts (mit Checkbox, Anzahl, Einrückung, Zitat),
- in Kombos `A + B + C`,
- in der Tabellenspalte `Name`.

Hinter dem Namen darf ein Kommentar folgen: `(...)`, ` - ...` oder `: ...`. Läuft der Satz
ohne Trenner weiter, zählen nur Namen aus mindestens zwei Wörtern, auf die ein klein
geschriebenes Wort folgt (`The Millennium Calendar is ...`).
Frontmatter, Codeblöcke, Überschriften, vorhandene Links und Wikilinks bleiben unverändert.

## Abgleich
- Kandidaten werden lokal am Cardmarket-Produktkatalog geprüft (exakt, Groß-/Kleinschreibung
  zählt). Nur Treffer gehen an Scryfall, das die URL liefert.
- Kein Fuzzy-Matching: Tippfehler, deutsche Namen und Spitznamen bleiben unverlinkt.
