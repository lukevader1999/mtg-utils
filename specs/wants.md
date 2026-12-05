# Spezifikation: `wants` – Cardmarket-Wishlist in eine Notiz übernehmen

Stand: umgesetzt. Gemeinsame Regeln stehen in [SPEC.md](../SPEC.md).

## 1. Ziel
Das Utility überträgt eine Cardmarket-Wishlist (Wants-Liste) als Tabellen in eine
Markdown-Notiz, gruppiert nach Kartentyp, mit Scryfall-Links und einer eigenen Spalte
für die Funktion jeder Karte.

## 2. Aufruf
    python -m mtg_utils wants <notiz.md> [--page <gespeicherte.html>] [--dry-run]

- `--page`: Pfad zur gespeicherten Seite; hat Vorrang vor dem Frontmatter
- `--dry-run`: Änderungen als Diff ausgeben, Datei nicht schreiben

Ohne `--page` steht der Pfad im Frontmatter der Notiz:

    ---
    wants-page: C:\Users\<Name>\Downloads\wishlist.html
    ---

- Ein relativer Pfad gilt ab dem Ordner der Notiz, `~` steht für den Benutzerordner.
- Anführungszeichen um den Wert sind erlaubt.
- Fehlt die Angabe, bricht der Lauf mit einem Hinweis auf die Eigenschaft ab.

Aus Obsidian (siehe [SPEC.md](../SPEC.md), 3.2) genügt damit ein Befehl für alle Notizen:

- Windows (CMD): `<Projekt>\.venv\Scripts\python.exe -m mtg_utils wants "{{file_path:absolute}}"`
- macOS: `<Projekt>/.venv/bin/python -m mtg_utils wants {{file_path:absolute}}`

## 3. Datenquellen

### 3.1 Wishlist
- Eingabe ist die im eingeloggten Browser mit Strg+S gespeicherte Seite der Wishlist.
- Das Utility ruft nichts von Cardmarket ab.
- Gelesen werden Kartenname, Anzahl und Listen-ID.
- Nur die HTML-Datei wird gelesen, ein mitgespeicherter Ordner `*_files` ist unnötig.
- Gespeicherte Seiten können persönliche Daten enthalten und werden nicht committet.

Aufbau der Seite (geprüft am 05.12.2026 an einer Liste mit 39 Einträgen):

| Angabe    | Fundstelle |
| --------- | ---------- |
| Tabelle   | die Tabelle im Abschnitt `section#WantsListTable`, ein `tbody tr` je Eintrag |
| Anzahl    | Zelle mit Klasse `amount` |
| Name      | Linktext in der Zelle mit Klasse `name` |
| Zähler    | Überschrift `h2` des Abschnitts, z. B. `39 Wants - 39 Cards` |
| Listen-ID | Links der Form `/Wants/<ID>/...` in den Zeilen |

- Der Namenslink führt auf `/Magic/Cards/...` oder, bei gewählter Edition, auf
  `/Magic/Products/Singles/...`. Er wird nicht ausgewertet.
- Doppelkarten stehen mit ` // ` oder ` / ` im Namen.
- Der Parser stützt sich auf IDs und Klassen, nicht auf englische Beschriftungen.

### 3.2 Kartendaten
- Scryfall, `POST https://api.scryfall.com/cards/collection`
- Höchstens 75 Namen je Anfrage, 500 ms Pause zwischen Anfragen
- Header `User-Agent` (Name und Version des Projekts) und `Accept`
- Gesendet werden nur Kartennamen.
- Vor der Abfrage werden Versionszusätze wie `(V.1)` entfernt. Bei Doppelkarten wird
  der Vorderseitenname gesendet.
- Verwendet werden Name, `type_line` und `scryfall_uri` (ohne `utm`-Parameter).

## 4. Ausgabe
    %% mtg-wants:start <Listen-ID> %%
    ## Creature (1)
    | Anzahl | Name                  | Funktion |
    | ------ | --------------------- | -------- |
    | 1      | [<Kartenname>](<url>) |          |
    %% mtg-wants:end %%

- Je vorhandenem Kartentyp eine Überschrift mit Tabelle.
- Typgruppe nach der Vorderseite, erster Treffer in dieser Reihenfolge: Land, Creature,
  Planeswalker, Instant, Sorcery, Artifact, Enchantment, Battle, Sonstiges.
  Eine Artefaktkreatur steht also unter Creature.
- Innerhalb einer Tabelle alphabetisch. Kommt eine Karte mehrfach vor, gibt es eine
  Zeile mit addierter Anzahl.
- `Name` ist ein Markdown-Link auf Scryfall. `prices` kann die Tabellen direkt
  verarbeiten.
- `Funktion` wird von Hand gefüllt (z. B. board wipe, card advantage, amass,
  cost reducer). Der Inhalt ist freier Text.

## 5. Erneuter Export
- Die Zuordnung zu vorhandenen Zeilen erfolgt je Karte, auch über Tabellen hinweg.
- Neu geschrieben werden nur `Anzahl` und `Name`. Alle übrigen Spalten (`Funktion`,
  eigene Spalten, Preisspalten) bleiben erhalten.
- Die Preis-Stand-Zeile von `prices` bleibt unter den Tabellen erhalten. Neue Karten
  haben bis zum nächsten Lauf von `prices` keine Preise.
- Entfernte Karten, bei denen in `Funktion` oder einer eigenen Spalte etwas steht,
  wandern in die Tabelle `## Nicht mehr auf der Wishlist`. Alle anderen entfallen.
  Preisspalten zählen nicht als eigener Eintrag.
- Kommt eine Karte zurück auf die Wishlist, werden ihre Einträge wieder übernommen.
- Ein zweiter Lauf mit gleichen Daten ändert nichts.

## 6. Schutz der Notiz
- Text außerhalb des Blocks bleibt unverändert.
- Ohne vorhandenen Block wird er ans Ende angehängt. Eine fehlende Notiz wird angelegt.
- Abbruch ohne Schreiben, wenn
  - im Block anderer Inhalt steht als die erzeugten Überschriften, Tabellen,
    Stand-Zeilen und Leerzeilen,
  - der Block zu einer anderen Listen-ID gehört,
  - der Block unvollständig ist (Start oder Ende fehlt) oder mehrfach vorkommt,
  - eine Tabelle im Block keine Spalte `Name` hat, eine Zeile Einträge ohne Namen
    enthält oder dieselbe Karte mit widersprüchlichen Einträgen mehrfach vorkommt.

## 7. Fehler und Ausgabe
- Keine Karten in der Datei (z. B. gespeicherte Login-Seite): Abbruch mit Meldung.
- Gegenprobe mit dem Zähler: Die erste Zahl muss der Zahl der Zeilen entsprechen, die
  zweite der Summe der Anzahlen. Fehlt der Zähler oder weicht er ab: Abbruch.
- Scryfall nicht erreichbar oder Antwort unerwartet: Abbruch.
- Bei Scryfall unbekannte Namen: Zeile ohne Link unter `Sonstiges`, in der Ausgabe
  genannt.
- Am Ende ausgeben: Anzahl Karten, neue und entfernte Karten, unbekannte Namen.

## 8. Module
    mtg_utils/wants/
      config.py     URLs, Spaltennamen, Typreihenfolge, Texte
      parser.py     gespeicherte Seite -> Kartenliste und Listen-ID
      scryfall.py   Abfrage der Kartendaten
      names.py      Kartennamen vergleichbar machen
      models.py     Datenklassen
      note.py       Block lesen, zusammenführen, ausgeben

`parser.py` und `note.py` arbeiten ohne Netzwerkzugriff.

## 9. Tests
- Parser mit gekürzter, anonymisierter Beispielseite
- Typgruppen, auch Artefaktkreatur, Artefaktland und doppelseitige Karte
- mehrfach vorhandene Karte wird addiert
- `Funktion`, eigene Spalten und Preisspalten überleben den erneuten Export
- entfernte Karte mit und ohne eigene Einträge, zurückgekehrte Karte
- zweiter Lauf ändert nichts
- alle Abbruchfälle aus Abschnitt 6 und 7
- `--dry-run` schreibt nichts
- Pfad aus dem Frontmatter (Schreibweisen, relativ, fehlend)

## 10. Nicht im Umfang
Automatische Funktions-Tags (z. B. aus Scryfall-Tags), Edition, Sprache oder Zustand aus
der Wishlist, Zurückschreiben nach Cardmarket, automatischer Abruf der Wishlist.

## 11. Offen
Ob Cardmarket längere Listen auf mehrere Seiten verteilt, ist nicht geprüft. Die
Beispielliste steht vollständig auf einer Seite. Eine unvollständige Seite würde an der
Gegenprobe aus Abschnitt 7 scheitern, sofern der Zähler die ganze Liste zählt.

Die lokale Beispielseite (`tests/wants.html`) ist über `tests/wants*` in `.gitignore`
ausgeschlossen. Die anonymisierte Fixture entsteht unter `tests/fixtures/`.
