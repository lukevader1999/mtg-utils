# Spezifikation: mtg-utils

## 1. Ziel
Eine lokale Web-Anwendung rund um Magic: The Gathering (Python, nur Standardbibliothek,
Vanilla-JS im Browser). Gestartet wird sie mit `python -m mtg_utils serve`. Diese Datei
beschreibt, was für alles gilt; die fachlichen Regeln stehen in eigenen Dateien.

| Thema | Spec | Stand |
| ----- | ---- | ----- |
| `serve`: Deck-Tags mit Kartenbildern, Deckaufbau-Übersicht, Sammlung ohne Deck, Meine Sammlung, Alle Karten eines Tags, EDHREC, Treatments eines Sets mit Cardmarket-Preisen, Land-Base (Manaquellen, Dual-Land-Familien), Kartensuche, Export | [specs/web.md](specs/web.md) | umgesetzt |
| Funktions-Tags (Scryfall Oracle Tags) laden und indizieren | [specs/tags.md](specs/tags.md) | umgesetzt |
| Datenquellen: Herkunft, Gültigkeit, Ablage, Ausfallverhalten | [specs/data-sources.md](specs/data-sources.md) | Entwurf |
| Betrieb als Docker-Container (Umgebungsvariablen, `/healthz`, Image, CI); noch nichts davon im Code | [specs/deploy.md](specs/deploy.md) | Entwurf |

## 2. Aufruf
    python -m mtg_utils serve [--host 127.0.0.1] [--port 8000] [--data-dir <ordner>] [--collection <csv>] [--refresh]

Es gibt nur diesen Unterbefehl. Optionen und Verhalten stehen in [specs/web.md](specs/web.md).

### 2.1 Setup mit venv
Windows und macOS, Python 3.11 oder neuer. Im Projektordner:

Windows (PowerShell):

    py -m venv .venv
    .venv\Scripts\python -m pip install -e ".[dev]"

macOS:

    python3 -m venv .venv
    .venv/bin/python -m pip install -e ".[dev]"

- Das venv muss nicht aktiviert werden, der Aufruf nutzt direkt dessen Python.
- Jeder Rechner bekommt ein eigenes `.venv` (in `.gitignore`).

## 3. Architektur
    mtg_utils/
      __main__.py     Einstiegspunkt
      cli.py          Unterbefehl `serve`, Zusammenbau der Bausteine
      errors.py       Fehlertyp mit verständlicher Meldung
      files.py        Dateien lesen, atomar schreiben
      names.py        Kartennamen vergleichbar machen
      cards.py        Karten bei Scryfall nach Namen suchen
      scryfall.py     gemeinsamer Scryfall-Zugang (Anfrage, Fehler, URL-Bereinigung)
      cache.py        gemeinsamer Download mit Cache (`.cache/`, 24 h)
      edhrec.py       EDHREC-Empfehlungen je Commander, dauerhafter Speicher (specs/web.md)
      precons.py      Precon-Kartenlisten von MTGJSON, dauerhafter Speicher (specs/web.md)
      sets.py         Sets und ihre Drucke bei Scryfall, Zwischenspeicher (specs/web.md)
      treatments.py   Treatments eines Drucks: Showcase, Borderless, Surge Foil … (specs/web.md)
      lands.py        Landfamilien (Shock-, Check-, Fetchlands …), Farben, Manaquellen, Katalog (specs/lands.md)
      franchises.py   SLD-Franchises als Nummernbereiche, von Hand gepflegt (specs/web.md)
      collection/     Sammlung: neutrales Modell, Adapter für den Moxfield-Export
      deck/           Tag-Zählung eines Decks, Standard-Blacklist
      prices/         Cardmarket-Katalog und Price Guide
      tags/           Funktions-Tags: Bulk-Datei, Index oracle_id -> Tags (specs/tags.md)
      web/            api, app (Routen), browse (Sammlung, Tag-Ansicht), store (Speicher),
                      lookup (Kartenspeicher), source, server, static/ (specs/web.md)
    specs/            Spezifikationen
    tests/
    pyproject.toml    Paketdefinition, Extra `dev` mit pytest

- Die Fachlogik arbeitet auf Daten und Text, ohne `argparse`, `print` oder
  Netzwerkzugriff. Kommandozeile, Dateizugriff und Download sind dünne Schichten darum.
- Quellen (Adapter) und Auswertung sind getrennt: `collection/` liefert ein neutrales Modell.
- Spaltennamen, Texte, Reihenfolgen und URLs stehen in der `config.py` des Pakets.
- Plattformunabhängig: Pfade über `pathlib`, keine betriebssystemspezifischen Befehle.
- Abhängigkeiten möglichst nur Standardbibliothek; `pytest` für Tests.
- Python 3.11 oder neuer, Type Hints.

## 4. Schreiben und Fehlerbehandlung
- Dateien erst schreiben, wenn alles verarbeitet ist (temporäre Datei, dann ersetzen).
- Fehler beim Start: verständliche Meldung auf stderr, Exit-Code != 0.
- Persönliche Daten (Sammlung, Decks) gehen nie in Anfragen an externe Dienste; an Scryfall
  gehen nur Kartennamen bzw. Set-Code und Sammlernummer (siehe [specs/data-sources.md](specs/data-sources.md)).

## 5. Tests und Abnahme
Automatische Tests laufen ohne Netzwerk, mit kleinen lokalen Fixtures
(`python -m pytest`). Die Testfälle stehen in den Specs. Die Oberfläche wird manuell
abgenommen (Windows und macOS, Chrome und Firefox).
