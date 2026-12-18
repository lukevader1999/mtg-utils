# Spezifikation: mtg-utils

## 1. Ziel
Eine Sammlung kleiner Python-Kommandozeilenwerkzeuge rund um Magic: The Gathering, die
vor allem Markdown-Notizen in Obsidian bearbeiten. Diese Datei beschreibt, was für alle
Utilities gilt. Die fachlichen Regeln stehen je Utility in einer eigenen Datei.

| Utility  | Zweck                                       | Spec                               | Stand |
| -------- | ------------------------------------------- | ---------------------------------- | ----- |
| `prices` | Cardmarket-Preise in Notizen eintragen      | [specs/prices.md](specs/prices.md) | umgesetzt |
| `links`  | Kartennamen mit Scryfall verlinken | [specs/links.md](specs/links.md) | umgesetzt |
| `wants`  | Cardmarket-Wishlist in eine Notiz übernehmen | [specs/wants.md](specs/wants.md)   | umgesetzt |
| `missing` | Fehlende Rares/Mythics eines Sets aus der Moxfield-Sammlung | [specs/missing.md](specs/missing.md) | umgesetzt |
| `deck` | Häufigste Funktions-Tags eines Decks (Moxfield-CSV) | [specs/deck.md](specs/deck.md) | umgesetzt |
| `textlist` | Moxfield-CSV als Textliste für den Moxfield-Import | [specs/textlist.md](specs/textlist.md) | umgesetzt |
| – | Datenquellen: Herkunft, Gültigkeit, Ablage, Ausfallverhalten | [specs/data-sources.md](specs/data-sources.md) | Entwurf |
| `serve` | Web-Oberfläche: Deck-Tags mit Kartenbildern, Deckaufbau-Übersicht, Sammlung ohne Deck, Treatments eines Sets mit Cardmarket-Preisen, Kartensuche, Export | [specs/web.md](specs/web.md) | umgesetzt |

## 2. Aufruf
    python -m mtg_utils <unterbefehl> <argumente> [optionen]

Optionen mit gleicher Bedeutung heißen in allen Utilities gleich:
- `--dry-run`: Änderungen als Diff ausgeben, nichts schreiben

## 3. Nutzung
Obsidian ist der Hauptweg, aber nur ein Aufrufer der Kommandozeile.

- Alle Eingaben kommen als Argumente oder Optionen. Im Code stehen keine persönlichen
  Pfade, Listen-IDs, Vault- oder Ordnernamen. Solche Werte gehören in den Obsidian-Befehl.
- Keine Rückfragen oder Eingaben während des Laufs.
- Die Ausgabe ist kurz, damit sie als Obsidian-Benachrichtigung lesbar ist.
  Fehlermeldungen gehen nach stderr, der Exit-Code ist dann != 0.
- Die Ausgabe ist auch unter Windows korrekt kodiert (`€`, Umlaute).
- Die Utilities funktionieren aus jedem Arbeitsverzeichnis und ohne Obsidian.
  Obsidian-eigene Syntax kommt nur in der erzeugten Notiz vor.

### 3.1 Setup mit venv
Die Utilities laufen unter Windows und macOS und sind nicht an ein Betriebssystem
gebunden. Voraussetzung ist Python 3.11 oder neuer. Installation im Projektordner:

Windows (PowerShell):

    py -m venv .venv
    .venv\Scripts\python -m pip install -e ".[dev]"

macOS:

    python3 -m venv .venv
    .venv/bin/python -m pip install -e ".[dev]"

- Das venv muss nicht aktiviert werden, der Aufruf nutzt direkt dessen Python.
- Durch die Installation funktioniert `python -m mtg_utils` aus jedem Arbeitsverzeichnis.
- Jeder Rechner bekommt ein eigenes `.venv` (in `.gitignore`).

### 3.2 Aufruf aus Obsidian
Jedes Utility ist aus einer Notiz heraus über das Plugin
[Shell commands](obsidian://show-plugin?id=obsidian-shellcommands) ausführbar.
Je Betriebssystem wird im Plugin der passende Befehl hinterlegt
(`<Projekt>` = absoluter Pfad zum Projektordner). Die gerade geöffnete Notiz:

- Windows (CMD): `<Projekt>\.venv\Scripts\python.exe -m mtg_utils <unterbefehl> "{{file_path:absolute}}"`
  Die Anführungszeichen sind nötig, weil das Plugin bei CMD nichts maskiert.
- macOS: `<Projekt>/.venv/bin/python -m mtg_utils <unterbefehl> {{file_path:absolute}}`
  Ohne Anführungszeichen, weil das Plugin hier selbst maskiert (noch zu testen).

Anforderungen:
- Pfade mit Leerzeichen und Umlauten funktionieren. Das Quoting, auch eines
  Projektpfads mit Leerzeichen, ist auf beiden Systemen im Plugin zu testen.
- Die README beschreibt die Einrichtung im Plugin.

## 4. Architektur (modular)
    mtg_utils/
      __main__.py     Einstiegspunkt
      cli.py          Unterbefehle, Argumente, Ausgabe
      errors.py       Fehlertyp mit verständlicher Meldung
      files.py        Notiz lesen, sicher schreiben, Diff
      markdown.py     gemeinsame Tabellenfunktionen
      names.py        Kartennamen vergleichbar machen
      cards.py        Karten nach Namen bei Scryfall suchen
      links.py        Kartennamen in Notizen verlinken
      scryfall.py     gemeinsamer Scryfall-Zugang (Anfrage, Fehler, URL-Bereinigung)
      cache.py        gemeinsamer Download mit Cache (`.cache/`, 24 h)
      edhrec.py       EDHREC-Empfehlungen je Commander, dauerhafter Speicher (specs/web.md)
      sets.py         Sets und ihre Drucke bei Scryfall, Zwischenspeicher (specs/web.md)
      treatments.py   Treatments eines Drucks: Showcase, Borderless, Surge Foil … (specs/web.md)
      collection/     Sammlung: neutrales Modell, Adapter je Quelle (Moxfield), Textliste
      missing/        fehlende Karten eines Sets, mit eigener config.py
      deck/           Tag-Auswertung eines Decks, mit eigener config.py
      prices/         Preise, mit eigener config.py
      tags/           Funktions-Tags: Bulk-Datei, Index oracle_id -> Tags (specs/tags.md)
      wants/          Wishlist-Import, mit eigener config.py
      web/            Web-Oberfläche (`serve`): api, app (Routen), store (Speicher), lookup (Kartenspeicher), source, server, static/ (specs/web.md)
    specs/            eine Spec je Utility
    tests/
    pyproject.toml    Paketdefinition, Extra `dev` mit pytest
    README.md         Setup und Obsidian-Einrichtung

- Die Fachlogik arbeitet auf Daten und Text, ohne `argparse`, `print` oder
  Netzwerkzugriff. Kommandozeile, Dateizugriff und Download sind dünne Schichten darum.
- Utilities importieren nur Gemeinsames (`names`, `cards`, `scryfall`, `markdown`, `collection`, `cache`, `tags`), nicht einander.
- Quellen (Adapter) und Auswertung sind getrennt: `collection/` liefert ein neutrales Modell, `missing/` kennt nur dieses.
- Spaltennamen, Texte, Reihenfolgen und URLs stehen in der `config.py` des Utilities.
- Konfigurationsdateien oder weitere Ausgabeformate werden erst gebaut, wenn sie
  gebraucht werden.
- Plattformunabhängig: Pfade über `pathlib`, keine betriebssystemspezifischen Befehle.
- Abhängigkeiten möglichst nur Standardbibliothek; `pytest` für Tests.
- Python 3.11 oder neuer, Type Hints.

Ein neues Utility bekommt eine Datei in `specs/`, ein Unterpaket, einen Unterbefehl und
eine Zeile in der Tabelle in Abschnitt 1.

## 5. Schreiben und Fehlerbehandlung
- Die Notiz erst schreiben, wenn alles verarbeitet ist (temporäre Datei, dann ersetzen).
- Bei Fehlern: verständliche Meldung, Exit-Code != 0, Notiz bleibt unverändert.
- UTF-8 und vorhandene Zeilenenden (LF/CRLF) beibehalten.

## 6. Tests und Abnahme
Automatische Tests laufen ohne Netzwerk, mit kleinen lokalen Fixtures. Die Testfälle
stehen in den Specs der Utilities.

Manuelle Abnahme unter Windows und macOS:
- Installation nach 3.1 in einem frischen venv
- Aufruf aus Obsidian nach 3.2 mit einer Notiz, deren Pfad Leerzeichen und Umlaute enthält
