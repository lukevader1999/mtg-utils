# Spezifikation: `links` – Kartennamen mit Scryfall verlinken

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

Hinter dem Namen darf nur ein Kommentar folgen: `(...)`, ` - ...` oder `: ...`.
Frontmatter, Codeblöcke, Überschriften, vorhandene Links und Wikilinks bleiben unverändert.

## Abgleich
- Kandidaten werden lokal am Cardmarket-Produktkatalog geprüft (exakt, Groß-/Kleinschreibung
  zählt). Nur Treffer gehen an Scryfall, das die URL liefert.
- Kein Fuzzy-Matching: Tippfehler, deutsche Namen und Spitznamen bleiben unverlinkt.
