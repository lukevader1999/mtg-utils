# Spezifikation: `deck` – häufigste Funktions-Tags eines Decks

Stand: umgesetzt. Gemeinsame Regeln stehen in [SPEC.md](../SPEC.md).

## 1. Ziel
Liest ein Deck aus einer Moxfield-CSV und schreibt in eine Notiz, welche Funktions-Tags
(Scryfall Oracle Tags, siehe [tags.md](tags.md)) im Deck am häufigsten vorkommen.

## 2. Aufruf
    python -m mtg_utils deck <notiz.md> [--deck <csv>] [--top 25] [--tag <tags>] [--colors <wubrg>] [--exclude <tags>] [--no-blacklist] [--refresh] [--dry-run]

- Deck: `--deck`, sonst Frontmatter `deck-file` (relativ zur Notiz, `~` erlaubt), sonst Fehler.
- `--top`: Zeilen je Tabelle (Standard 25). `--refresh`: Tag-Daten neu laden.
- Die Notiz wird angelegt, falls sie fehlt.

## 3. Eingabe
Moxfield-CSV (Spalten `Count`, `Name`), gelesen über `collection/moxfield.py`. Anders als bei
der Sammlung zählen Proxys mit. Die Karten werden bei Scryfall nach Namen abgefragt
(`oracle_id`); es gehen nur Kartennamen raus.

## 4. Zählregeln
- Jede Kopie zählt (`Count`). Anteil = Karten mit Tag / Karten des Decks, die Scryfall kennt.
- Abschnitt „Tags (direkt)“: direkte Tags der Karten.
- Abschnitt „Oberkategorien“: Tags, die eine Karte nur über Eltern-Tags erreicht (ohne ihre
  eigenen direkten Tags), damit sich beide Abschnitte ergänzen.
- Blacklist: Tags, die Namen, Kartenreihen oder Zählweisen statt Funktion beschreiben
  (`cycle-*`, `synergy-*`, `card-names`, `activated-ability`, …), werden nicht ausgegeben.
  Die Standardliste steht in `deck/config.py` (`DEFAULT_BLACKLIST`, Slugs oder Muster mit `*`).
  `--exclude a,b-*` ergänzt sie, `--no-blacklist` schaltet sie ab. Die Zahl „mit Tags“ in der
  Statuszeile zählt unabhängig davon.
- Die Tabellen haben eine Spalte `Anzeigen`. Wer dort etwas einträgt (z. B. `x`) und den Befehl
  erneut ausführt, bekommt unter den Tabellen den Abschnitt mit den Karten dieses Tags. Die
  Markierung bleibt erhalten; markierte Tags bleiben auch außerhalb der Top-Zeilen in der Tabelle.
  Löscht man sie, verschwindet der Abschnitt beim nächsten Lauf. Das ist der Weg aus Obsidian.
- `--tag removal,ramp` markiert zusätzlich per Kommandozeile. Je Tag entsteht ein Abschnitt
  `## Karten: <Tag>` mit den Karten des Decks (Name als Scryfall-Link, Anzahl, `Direkt` = der Tag hängt direkt an der Karte, sonst über einen Kind-Tag).
  Gesucht wird nach Slug oder Alias, auch Oberkategorien gehen; die Blacklist gilt hier nicht.
  Unbekannter Tag in `--tag`: Fehler. Die Abschnitte werden bei jedem Lauf neu erzeugt.
- Sortierung: Anzahl absteigend, dann Name.
- Links: Der Tag ist ein Link auf die Scryfall-Suche `otag:<slug> id<=<farben>`, sortiert nach EDHREC-Rang (`order=edhrec`, beliebteste zuerst). Die Farben
  sind die Vereinigung der Farbidentitäten aller Deckkarten (= Commander-Farben bei einem
  Commander-Deck), farblos ergibt `id<=c`. `--colors rg` überschreibt das.

## 5. Ausgabe
    *Deck: 94 Karten, 88 mit Tags*

    ## Tags (direkt)
    | Tag | Karten | Anteil | Anzeigen |
    ## Oberkategorien
    | Tag | Karten | Anteil | Anzeigen |
    ## Karten: <Tag>        (nur für markierte Tags)
    | Name | Anzahl | Direkt |

Alle diese Abschnitte und die Statuszeile werden beim erneuten Lauf ersetzt, ein zweiter Lauf
ändert nichts, übriger Text bleibt. Auf der Konsole stehen außerdem unbekannte Namen und
Karten ohne Tags. Fehler: keine Deck-Datei, leeres Deck, keine Karte bei Scryfall gefunden.

## 6. Aufruf aus Obsidian
Wie bei den anderen Utilities (siehe [SPEC.md](../SPEC.md), 3.2): Shell-Befehl
`mtg-utils deck "{{file_path:absolute}}"`, die Deck-CSV über `deck-file` im Frontmatter.
Abgenommen unter Windows mit dem Plugin Shell commands.

## 7. Module
    mtg_utils/deck/   config.py, models.py, count.py (Zählung), note.py (Notiz)
`count.py` und `note.py` arbeiten ohne Netzwerk. `tags` und `collection` sind gemeinsame Bausteine.

## 8. Tests
`tests/test_deck.py`, offline mit der Fixture `oracle_tags_sample.jsonl`: Zählung (Kopien, direkt
vs. Oberkategorien, Proxys, unbekannte Karten), Blacklist und `--exclude`, Farbfilter in den
Links, Karten-Abschnitte per Markierung und `--tag`, Idempotenz, CRLF, Frontmatter, CLI.

## 9. Nicht im Umfang
Rollen/Whitelist, Textlisten als Eingabe, Gewichte der Taggings.
