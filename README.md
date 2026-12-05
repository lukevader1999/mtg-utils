# mtg-prices

Trägt Cardmarket-Preise (Magic: The Gathering) in die Tabellen einer Markdown-Notiz ein.
Die Details stehen in [SPEC.md](SPEC.md).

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

## Aufruf

    .venv\Scripts\python -m mtg_prices <notiz.md> [--dry-run] [--refresh]    # Windows
    .venv/bin/python -m mtg_prices <notiz.md> [--dry-run] [--refresh]        # macOS

- `--dry-run` zeigt die Änderungen als Diff und schreibt nichts.
- `--refresh` lädt die Daten neu, sonst gilt der Cache in `.cache/` 24 Stunden.

## Was in der Notiz passiert

- Bearbeitet werden Tabellen mit einer Spalte `Name`, als Text oder `[Name](url)`.
- Die Spalten `Preis low`, `Preis Trend` und `Link` werden bei jedem Lauf überschrieben,
  auch eine schon vorhandene eigene Spalte `Link`. Eine Spalte `Preis` wird ersetzt.
- Die Preise sind ungefilterte Richtwerte: das Minimum über alle Drucke, ohne
  Rücksicht auf Sprache, Zustand oder Verkäuferland.

## Obsidian

1. Das Plugin [Shell commands](obsidian://show-plugin?id=obsidian-shellcommands)
   installieren und aktivieren.
2. In den Plugin-Einstellungen einen neuen Befehl anlegen und je Betriebssystem
   den passenden Text hinterlegen (`<Projekt>` durch den absoluten Pfad ersetzen):

       <Projekt>\.venv\Scripts\python.exe -m mtg_prices "{{file_path:absolute}}"    # Windows (CMD)
       <Projekt>/.venv/bin/python -m mtg_prices {{file_path:absolute}}              # macOS

   Die Kommentare mit `#` gehören nicht zum Befehl.
3. Die Ausgabe als Benachrichtigung anzeigen lassen und bei Bedarf einen Hotkey vergeben.
4. Mit einer Testnotiz prüfen, deren Pfad Leerzeichen und Umlaute enthält, am besten
   zuerst mit `--dry-run`.
   - Unter Windows sind die Anführungszeichen nötig, weil das Plugin bei CMD nichts
     maskiert. Ohne sie meldet das Script `unrecognized arguments`.
   - Unter macOS maskiert das Plugin selbst, daher ohne Anführungszeichen (ungetestet).
   - Ein Projektpfad mit Leerzeichen muss ebenfalls in Anführungszeichen stehen.

## Tests

    .venv\Scripts\python -m pytest     # Windows
    .venv/bin/python -m pytest         # macOS
