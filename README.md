# mtg-utils

Lokale Web-Oberfläche rund um Magic: The Gathering: Funktions-Tags eines Decks mit Kartenbildern
durchklicken, Deckaufbau-Übersicht, Karten der Sammlung ohne Deck, die ganze Sammlung mit Filtern,
alle Karten eines Tags, EDHREC-Empfehlungen, Treatments eines Sets mit Cardmarket-Preisen, Kartensuche.

Die Details stehen in den Specs, eine Übersicht in [specs/README.md](specs/README.md).

## Installation

Voraussetzung: Python 3.11 oder neuer. Im Projektordner:

Windows (PowerShell):

    py -m venv .venv
    .venv\Scripts\python -m pip install -e ".[dev]"

macOS:

    python3 -m venv .venv
    .venv/bin/python -m pip install -e ".[dev]"

`python3 --version` zeigt unter macOS, ob die Version reicht. Meldet der Download dort
einen Zertifikatsfehler (Python von python.org), einmal `Install Certificates.command`
im Python-Programmordner ausführen.

## Start

Windows (unter macOS `.venv/bin/python`):

    .venv\Scripts\python -m mtg_utils serve [--host 127.0.0.1] [--port 8000] [--data-dir <ordner>] [--collection <csv>] [--refresh]

Dann `http://127.0.0.1:8000/` im Browser öffnen. Der Start dauert beim ersten Mal einen
Moment (Tag-Daten werden geladen). Beenden mit Strg+C. Fürs Homelab `--host 0.0.0.0`.
`--refresh` lädt Tag-, Preis- und Kartendaten neu, sonst gilt der Cache in `.cache/` 24 Stunden.

## Docker

Das Image läuft als Nutzer 1000:1000 und lauscht auf Port 8000. Daten und Cache liegen in den
Volumes `/data` (Decks, Blacklists, Sammlung) und `/cache` (Tag-, Preis- und Kartendaten):

    docker build -t mtg-utils .
    docker run -p 8000:8000 -v mtg-data:/data -v mtg-cache:/cache mtg-utils

Dann `http://localhost:8000/` öffnen. Die CI veröffentlicht Images unter
`ghcr.io/lukevader1999/mtg-utils` (Tag `vX.Y.Z` je Release, passend zur Version in `pyproject.toml`).
Einstellungen per Umgebungsvariable statt Kommandozeile: `MTG_UTILS_DATA_DIR`, `MTG_UTILS_CACHE_DIR`,
`MTG_UTILS_HOST` (im Image `0.0.0.0`) und `MTG_UTILS_PORT`. Der Healthcheck fragt `/healthz` ab.
Der KI-Chat (Reiter-übergreifendes Panel rechts) nutzt die im Image enthaltene Codex-CLI; die Anmeldung mit
dem ChatGPT-Konto erfolgt einmal im Panel und bleibt in `/data/codex` erhalten. Lokal genügt `npm install -g @openai/codex`.
Auch hier gibt es keine Anmeldung, den Container nicht ins offene Netz stellen.

## Bedienung

1. „Neues Deck“: nur den Commander nennen und im Deckbau weiterbauen, oder Moxfield-CSV oder Textliste (`1 Sol Ring`) einfügen, als Datei wählen oder auf die Seite ziehen.
2. Sammlung: Bei Moxfield als CSV exportieren und über „Sammlung hochladen“ laden (oder nach `data/` legen).

| Reiter | Zweck | Details |
| --- | --- | --- |
| Tags | Karten des Decks bzw. der Sammlung nach Funktions-Tags, Blacklist, Export | [web.md](specs/web.md) |
| Sammlung durchsuchen | Eigene Sammlung oder alle Karten eines Tags filtern und sortieren | [browse.md](specs/browse.md) |
| Deck-Analyse | Suche im Deck (Scryfall-Syntax), Kategorien, Typen, Manakurve | [web.md](specs/web.md) |
| EDHREC-Tipps | Beliebte Karten deines Commanders | [edhrec.md](specs/edhrec.md) |
| Deckbau | Deck um einen Commander zusammenstellen: Kandidaten aus EDHREC, Sammlung und allen Karten, mit Besitz | [deckbau.md](specs/deckbau.md) |
| Treatments | Varianten eines Sets mit Preisen und Besitzabgleich | [treatments.md](specs/treatments.md) |
| Sideboard | Zweite Kartenliste je Deck | [web.md](specs/web.md) |
| Land-Base | Manaquellen und Dual-Lands | [lands.md](specs/lands.md) |
| KI-Chat (Panel rechts) | Fragen zum Deck, über Codex | [ai_chat.md](specs/ai_chat.md) |

Gut zu wissen:

- Beim ersten Start lädt der Server im Hintergrund die Kartendaten von Scryfall (ca. 217 MB).
- Decks, Blacklists und Sammlung liegen in `data/` (in `.gitignore`).
- Es gibt keine Anmeldung: nur lokal oder im Homelab betreiben, nicht ins offene Netz stellen.
- An Scryfall gehen nur Kartenangaben und Suchausdrücke, an EDHREC nur der Commander-Name. Der KI-Chat übergibt
  den Deck-Kontext (auf Wunsch auch Sammlungskarten) an Codex. Näheres in [data-sources.md](specs/data-sources.md).

## Tests

    .venv\Scripts\python -m pytest     # Windows
    .venv/bin/python -m pytest         # macOS
