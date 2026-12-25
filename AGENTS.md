# mtg-utils

Lokale Web-Anwendung rund um Magic: The Gathering (Deck-Tags, Sammlung, EDHREC, Treatments,
Land-Base, KI-Chat). Python 3.11+ nur mit Standardbibliothek, im Browser Vanilla-JS.
Einziger Unterbefehl: `python -m mtg_utils serve`.

## Befehle

Windows (PowerShell); unter macOS `.venv/bin/python` statt `.venv\Scripts\python`:

    py -m venv .venv
    .venv\Scripts\python -m pip install -e ".[dev]"
    .venv\Scripts\python -m pytest
    .venv\Scripts\python -m mtg_utils serve

Weitere Optionen (`--port`, `--data-dir`, `--collection`, `--refresh`) stehen in [README.md](README.md).

## Wo was steht

Die fachlichen Regeln stehen je Thema in `specs/`; [specs/README.md](specs/README.md) listet alle Specs
mit ihrem Stand.

Vor einer Änderung die passende Spec lesen.

- `mtg_utils/` – Fachlogik und Datenquellen (Scryfall, EDHREC, MTGJSON, Cardmarket, Codex-Chat)
- `mtg_utils/web/app.py` – Routen ohne HTTP; `server.py` ist die dünne HTTP-Schicht
- `mtg_utils/web/static/` – Oberfläche ohne Build-Schritt; die Skripte teilen sich den globalen
  Namensraum, die Reihenfolge der `<script>`-Tags in `index.html` zählt
- `cli.py` – baut alle Bausteine zusammen
- `tests/` – pytest, Fixtures in `tests/fixtures/`

## Regeln für den Code

- Keine Laufzeit-Abhängigkeiten (`dependencies = []`); nur `pytest` als Dev-Extra.
- Fachlogik arbeitet auf Daten und Text, ohne `argparse`, `print` oder Netzwerkzugriff.
  Abrufe werden als Funktion eingespeist.
- Quellen (Adapter) und Auswertung bleiben getrennt: `collection/` liefert ein neutrales Modell.
- Für Nutzer verständliche Fehler sind `MtgUtilsError`, nie ein Traceback. Fehler beim Start: Meldung auf
  stderr, Exit-Code != 0.
- Dateien atomar schreiben (temporäre Datei, dann ersetzen).
- URLs, Spaltennamen, Texte und Grenzwerte gehören in die jeweilige `config.py`.
- **Karten im Besitz erscheinen in jeder Ansicht im eigenen Druck** (Bild, Foil, Preis): erst der im Deck genannte Druck,
  dann der eigene, sonst der Standarddruck. Auch neue Ansichten nutzen dafür `web/own_prints.py`; Regel und Ausnahmen
  stehen in `specs/web.md` („Welcher Druck“).
- Downloads über `cache.load`, Scryfall-Anfragen über `scryfall.py`; dessen Pausen nicht entfernen.
- Pfade über `pathlib`, lauffähig unter Windows, macOS und Linux (Docker).
- Type Hints. Oberflächentexte, Fehlermeldungen, Kommentare, Specs und Commits sind deutsch.
- Ein neues Unterpaket in `pyproject.toml` unter `packages` eintragen, sonst fehlt es im Image.

## Daten und Datenschutz

- `data/` enthält persönliche Daten (Sammlung, Decks) und gespeicherte EDHREC-/Precon-Daten:
  nie automatisch löschen oder überschreiben, nie committen, nie ins Image.
- `.cache/` darf jederzeit neu geladen werden.
- An externe Dienste gehen nur Kartennamen, `oracle_id`, Set-Code/Sammlernummer, Suchausdruck
  bzw. Commander-Name (siehe `specs/data-sources.md`). `User-Agent` bleibt generisch. Ausnahme ist der KI-Chat, der den Deck-Kontext
  (auf Wunsch auch Sammlungskarten) an Codex übergibt.
- Die App hat keine Anmeldung und ist nur für localhost, LAN oder Tailscale gedacht.

## Tests

- Tests laufen ohne Netzwerk, mit kleinen Fixtures und gefälschten Abruffunktionen.
- Neue Logik bekommt Tests. Die Oberfläche hat keine automatischen Tests: im Browser prüfen
  oder sagen, dass sie ungeprüft ist. Abgenommen wird sie unter Windows und macOS in Chrome und Firefox.

## Dokumentation

Specs, Status-Angaben und README sind **immer aktuell zu halten**. Sie werden in derselben Änderung
wie der Code angepasst, nicht später.

- Verhalten geändert: passende Spec anpassen, bei API-Änderungen deren Routentabelle,
  bei für Nutzer Sichtbarem auch `README.md`.
- Jedes Thema hat seine eigene Spec, samt Routen und Oberfläche. `specs/web.md` nimmt nur auf, was
  keinem Thema gehört; ein größeres neues Feature bekommt eine eigene Datei.
- `README.md` gibt nur den Überblick (Installation, Start, je Reiter eine Zeile); Details gehören in die
  Specs und werden dort nicht doppelt geführt.
- Die Zeile `Stand:` oben in der Spec und die Status-Spalte in `specs/README.md` nachziehen: `umgesetzt`,
  `teilweise` (mit Angabe, was fehlt) oder `geplant`.
- Neue Spec: in die Tabelle in `specs/README.md` eintragen.
- Widerspricht eine Spec dem Code, nicht stillschweigend übergehen: korrigieren. Ist unklar, ob der
  Code oder die Spec falsch ist, nachfragen.

## Git und Release

- Entwickelt wird auf `feature/<name>`, danach Merge nach `main`.
- Jeder Push auf `main` baut das Image und setzt nach bestandenem Smoke-Test `:prod`.
- Release: Version in `pyproject.toml` erhöhen, Commit `Version X.Y.Z`, Git-Tag `vX.Y.Z`
  (Tag und Version müssen übereinstimmen, sonst bricht die CI ab).
- Committen, pushen und taggen nur auf ausdrücklichen Wunsch.
