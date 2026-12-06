# Spezifikation: `wants` – Cardmarket-Wishlist in eine Notiz übernehmen

Stand: umgesetzt. Gemeinsame Regeln stehen in [SPEC.md](../SPEC.md).

## 1. Ziel
Das Utility überträgt eine Cardmarket-Wishlist (Wants-Liste) als Tabellen in eine
Markdown-Notiz, gruppiert nach Kartentyp, mit Scryfall-Links und einer eigenen Spalte
für die Funktion jeder Karte.

## 2. Aufruf
    python -m mtg_utils wants <notiz.md> [--page <gespeicherte.html>] [--no-prices] [--refresh] [--dry-run]

- `--page`: Pfad zur gespeicherten Seite; hat Vorrang vor dem Frontmatter
- `--no-prices`: keine Preise eintragen
- `--refresh`: Preisdaten neu laden, Cache ignorieren
- `--dry-run`: Änderungen als Diff ausgeben, Datei nicht schreiben

Nach der Übernahme wird [`prices`](prices.md) auf die ganze Notiz angewendet, also auf
alle Tabellen mit Spalte `Name`, auch außerhalb der Wishlist-Abschnitte. Die Notiz wird einmal
geschrieben. Scheitert das Laden der Preisdaten, bleibt sie unverändert. Die
Verkettung liegt in `cli.py`, `wants` selbst importiert `prices` nicht.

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
- Gelesen werden Kartenname und Anzahl.
- Nur die HTML-Datei wird gelesen, ein mitgespeicherter Ordner `*_files` ist unnötig.
- Gespeicherte Seiten können persönliche Daten enthalten und werden nicht committet.

Aufbau der Seite (geprüft am 05.12.2026 an einer Liste mit 39 Einträgen):

| Angabe    | Fundstelle |
| --------- | ---------- |
| Tabelle   | die Tabelle im Abschnitt `section#WantsListTable`, ein `tbody tr` je Eintrag |
| Anzahl    | Zelle mit Klasse `amount` |
| Name      | Linktext in der Zelle mit Klasse `name` |
| Zähler    | Überschrift `h2` des Abschnitts, z. B. `39 Wants - 39 Cards` |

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
    ## Creature (1)
    | Anzahl | Name                  | Funktion |
    | ------ | --------------------- | -------- |
    | 1      | [<Kartenname>](<url>) |          |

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

### 4.1 Trend-Summe
Oben in der Notiz, unter der Stand-Zeile, steht `*Wishlist Trend-Summe: 12,34 €*`.

- Summe aus `Anzahl` mal `Preis Trend` über alle Karten der Wishlist, ohne die Tabelle
  `Nicht mehr auf der Wishlist` und ohne andere Tabellen der Notiz.
- Karten ohne Preis werden gezählt und genannt: `12,34 €, ohne 2 Karten ohne Preis`.
- `Preis Trend` ist je Karte der kleinste Trend über alle Drucke (siehe `prices`).
- Eine vorhandene Zeile wird an ihrer Stelle aktualisiert, auch von `prices` allein.
- Ohne Preisspalte wird keine Zeile angelegt.
- Die Summe wird zusätzlich ausgegeben.

## 5. Erneuter Export
- Die Zuordnung zu vorhandenen Zeilen erfolgt je Karte, auch über Tabellen hinweg.
- Neu geschrieben werden nur `Anzahl` und `Name`. Alle übrigen Spalten (`Funktion`,
  eigene Spalten, Preisspalten) bleiben erhalten.
- Die Preis-Stand-Zeile steht einmal oben in der Notiz (siehe `prices`). Mit
  `--no-prices` haben neue Karten bis zum nächsten Lauf von `prices` keine Preise.
- Entfernte Karten, bei denen in `Funktion` oder einer eigenen Spalte etwas steht,
  wandern in die Tabelle `## Nicht mehr auf der Wishlist`. Alle anderen entfallen.
  Preisspalten zählen nicht als eigener Eintrag.
- Kommt eine Karte zurück auf die Wishlist, werden ihre Einträge wieder übernommen.
- Ein zweiter Lauf mit gleichen Daten ändert nichts.

## 6. Erkennung und Schutz der Notiz
- Es gibt keine Marken in der Notiz. Ein Wishlist-Abschnitt ist eine erzeugte Überschrift
  (`## <Typ> (<Anzahl>)` oder `## Nicht mehr auf der Wishlist`) mit der folgenden
  Tabelle.
- Alles andere bleibt erhalten, auch eigener Text unter einer solchen Überschrift oder
  zwischen den Abschnitten. Text zwischen Abschnitten bleibt hinter dem Abschnitt, dem
  er folgt.
- Ohne vorhandene Abschnitte wird ans Ende angehängt. Eine fehlende Notiz wird angelegt.
- Die Marken `%% mtg-wants:... %%` früherer Versionen werden entfernt.
- Die Notiz speichert keine Listen-ID. Zeigt der Pfad auf eine andere Wishlist, gelten
  alle bisherigen Karten als entfernt.
- Abbruch ohne Schreiben, wenn eine Tabelle eines Abschnitts keine Spalte `Name` hat,
  eine Zeile Einträge ohne Namen enthält oder dieselbe Karte mit widersprüchlichen
  Einträgen mehrfach vorkommt.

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
      parser.py     gespeicherte Seite -> Kartenliste
      cards.py      Abfrage der Kartendaten (nutzt `mtg_utils/scryfall.py`)
      models.py     Datenklassen
      note.py       Abschnitte lesen, zusammenführen, ausgeben

`parser.py` und `note.py` arbeiten ohne Netzwerkzugriff.

## 9. Tests
- Parser mit gekürzter, anonymisierter Beispielseite
- Typgruppen, auch Artefaktkreatur, Artefaktland und doppelseitige Karte
- mehrfach vorhandene Karte wird addiert
- `Funktion`, eigene Spalten und Preisspalten überleben den erneuten Export
- entfernte Karte mit und ohne eigene Einträge, zurückgekehrte Karte
- zweiter Lauf ändert nichts
- eigener Inhalt zwischen den Abschnitten bleibt erhalten, alte Marken verschwinden
- alle Abbruchfälle aus Abschnitt 6 und 7
- `--dry-run` schreibt nichts
- Trend-Summe: Rechnung, Position, Aktualisierung
- Preise werden direkt eingetragen, `--no-prices`, Fehler beim Preisdownload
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
