# mtg-utils

Werkzeuge rund um Magic: The Gathering für Markdown-Notizen:

- `prices` trägt Cardmarket-Preise in die Tabellen einer Notiz ein.
- `links` verlinkt Kartennamen einer Notiz mit Scryfall.
- `wants` übernimmt eine Cardmarket-Wishlist als Tabellen in eine Notiz.
- `missing` zeigt, welche Rares/Mythics eines Sets in der Moxfield-Sammlung fehlen.
- `deck` schreibt die häufigsten Funktions-Tags eines Decks in eine Notiz.
- `textlist` wandelt eine Moxfield-CSV in eine Textliste für den Moxfield-Import um.
- `serve` startet eine Web-Oberfläche: Tags eines Decks mit Kartenbildern durchklicken, Deckaufbau-Übersicht, Karten der Sammlung ohne Deck, Treatments eines Sets mit Cardmarket-Preisen, die ganze Sammlung mit Filtern und Sortierungen, Kartensuche.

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

Damit der Befehl `mtg-utils` überall verfügbar ist (z. B. für Obsidian), zusätzlich mit
[pipx](https://pipx.pypa.io) installieren:

    pipx install --editable .

Wer vorher `mtg-prices` installiert hatte, führt den `pip install`-Befehl erneut aus und
ändert den Befehl im Obsidian-Plugin (siehe unten).

## Aufruf

Windows (unter macOS `.venv/bin/python`):

    .venv\Scripts\python -m mtg_utils prices <notiz.md> [--no-links] [--no-sort] [--dry-run] [--refresh]
    .venv\Scripts\python -m mtg_utils links <notiz.md> [--dry-run] [--refresh]
    .venv\Scripts\python -m mtg_utils wants <notiz.md> [--page <wishlist.html>] [--no-prices] [--refresh] [--dry-run]
    .venv\Scripts\python -m mtg_utils missing <notiz.md> [--set <code>] [--collection <csv>] [--rarity rare,mythic] [--no-prices] [--export] [--refresh] [--dry-run]
    .venv\Scripts\python -m mtg_utils deck <notiz.md> [--deck <csv>] [--top 25] [--tag <tags>] [--colors <wubrg>] [--exclude <tags>] [--no-blacklist] [--refresh] [--dry-run]

    .venv\Scripts\python -m mtg_utils textlist <datei.csv> [--output <datei.txt>] [--stdout] [--no-proxies] [--dry-run]
    .venv\Scripts\python -m mtg_utils serve [--host 127.0.0.1] [--port 8000] [--data-dir <ordner>] [--collection <csv>] [--refresh]

- `--dry-run` zeigt die Änderungen als Diff und schreibt nichts.
- `--refresh` lädt die Preis- bzw. Tag-Daten neu, sonst gilt der Cache in `.cache/` 24 Stunden.

## Häufigste Tags eines Decks (`deck`)

1. Das Deck in Moxfield als CSV exportieren. Den Pfad per `--deck <csv>` angeben oder im
   Frontmatter der Notiz `deck-file: <Pfad>` eintragen (relativ zur Notiz).
2. `deck <notiz.md>` schreibt eine Statuszeile und zwei Tabellen (direkte Tags und
   Oberkategorien) mit Anzahl und Anteil. Erneutes Ausführen ersetzt nur diese Abschnitte.
   Namens- und Reihen-Tags wie `cycle-*` oder `card-names` blendet eine Standard-Blacklist aus
   (`deck/config.py`), mit `--exclude` ergänzbar, mit `--no-blacklist` aus.
   Die Tag-Links filtern auf die Farbidentität des Decks (`--colors` überschreibt).
   Um die Karten eines Tags zu sehen, in der Tabelle in der Spalte `Anzeigen` ein `x` setzen
   und `deck` erneut ausführen (auch `--tag removal,ramp` geht). Die Markierung bleibt erhalten.
   An Scryfall gehen nur Kartennamen. Die Tag-Daten stehen 24 Stunden im Cache.

## Moxfield-CSV als Textliste (`textlist`)

    .venv\Scripts\python -m mtg_utils textlist ~/Downloads/deck.csv

Schreibt `deck.txt` neben die CSV mit einer Zeile `<Anzahl> <Name>` je Karte (nach Name
sortiert, mehrere Drucke zusammengezählt). Den Inhalt in Moxfield bei einem Deck unter
„Import“ bzw. „Bulk Edit“ einfügen. Mit `--stdout` wird die Liste nur ausgegeben, mit
`--output` eine andere Datei gewählt, `--no-proxies` lässt Proxys weg. Es werden keine Daten
bei Scryfall abgefragt. Details: [specs/textlist.md](specs/textlist.md).

## Web-Oberfläche (`serve`)

    .venv\Scripts\python -m mtg_utils serve

Dann `http://127.0.0.1:8000/` im Browser öffnen. Der Start dauert beim ersten Mal einen
Moment (Tag-Daten werden geladen). Beenden mit Strg+C. Fürs Homelab `--host 0.0.0.0`.

1. „Neues Deck“: Moxfield-CSV oder Textliste (`1 Sol Ring`) einfügen, eine Datei wählen oder
   aus dem Explorer/Finder auf die Seite ziehen, einen Namen vergeben. Beim Ziehen erscheinen zwei
   Flächen: „Als Deck“ und „Als Sammlung“.
2. Links einen Tag anklicken: rechts klappen seine Karten mit Bildern auf, nochmal klicken
   schließt ihn. Mehrere Tags können offen sein, optional als Schnitt (UND) oder Vereinigung
   (ODER). „Bilder/Namen“ und der Regler „Größe“ steuern die Ansicht, ein Klick auf eine Karte
   zeigt Details und ihre Tags. Der Link am Tag öffnet die Scryfall-Suche (nach EDHREC-Rang).
3. Die Blacklist blendet unbrauchbare Tags aus: „⊘ Deck“ nur für das aktuelle Deck, „⊘ immer“
   für alle Decks. Der Knopf „Blacklist“ bearbeitet beide Listen als Text (`*` als Muster).
4. Decks, Blacklists und Kategorien liegen im Ordner `data/web/` (in `.gitignore`) und sind damit in jedem
   Browser gleich. Es gibt keine Anmeldung: nur lokal oder im Homelab betreiben, nicht ins
   offene Netz stellen. Die Markdown-Ausgabe von `deck` nutzt die Web-Blacklist nicht.
5. Das Suchfeld oben rechts findet Karten im Deck und in der Sammlung oder bei Scryfall (auch
   beliebige Karten, Name darf ungenau sein) und zeigt ihre Tags und Oberkategorien.
6. „Übersicht“ zeigt die Zusammensetzung des Decks: Kategorien (Länder, Ramp, Karten ziehen,
   Removal, Board Wipes, Schutz, Recursion, Tutoren) mit Anzahl, Zielbereich und Ampel
   (Richtwerte für Commander), dazu Kartentypen und Manakurve. Ein Klick auf eine Kategorie
   zeigt ihre Karten. „Kategorien anpassen“ ändert Tags und Zielbereiche je Deck. Sie werden wie
   die Blacklist auf dem Server gespeichert.
7. „EDHREC“ (ganz rechts): Commander wählen (je Deck gespeichert), dann stehen die beliebtesten
   Karten dieses Commanders bei EDHREC nach Typ sortiert da, absteigend nach **Lift** (oder
   Synergie/Verbreitung; der Pfeil neben jeder Sortierung kehrt die Richtung um), mit „Im Deck“ und „Besitz“; „Bei EDHREC ansehen“ öffnet die Seite des Commanders. Führt der Commander einen Precon an,
   blendet „Precon-Karten ausblenden“ dessen Karten aus (Liste von [MTGJSON](https://mtgjson.com)). Filter zeigen z. B. nur Karten, die du
   besitzt, aber nicht im Deck hast. Die Gruppierung nach Typ lässt sich ausschalten (eine Liste). EDHREC hat keine offizielle Schnittstelle: Die Daten werden
   je Commander dauerhaft in `data/web/edhrec/` gespeichert, nach 7 Tagen neu geladen, und bleiben
   nutzbar, falls EDHREC nicht mehr antwortet.
8. „Exportieren“ am Tag (oder „Alle exportieren“) gibt die Karten als Textliste (`1 Sol Ring`)
   zum Kopieren oder als `.txt` aus, zum Einfügen in Moxfield (Deck → Import/Bulk Edit).
   Beim Deck zählt die Anzahl im Deck, bei der Sammlung immer 1.
9. „Sammlung ohne Deck“ (Reiter über der Ansicht) zeigt dieselbe Tag-Ansicht für Karten, die du
   besitzt, aber nicht im Deck hast, standardmäßig nur in der Farbidentität des Decks (ohne
   Basic Lands). Die Sammlung ist der neueste Moxfield-Export in `data/` (wie bei `missing`),
   oder `--collection <csv>`. Der erste Aufruf nach dem Start fragt alle Namen bei Scryfall ab
   und dauert bei großen Sammlungen eine Weile (eine Ladeanzeige zeigt den Fortschritt). Die Karten
   liegen danach in `.cache/web_cards.json` (24 Stunden), auch nach einem Neustart geht es schnell.
   Aktualisieren: „Collection bei Moxfield“ (Kopfzeile) öffnet Moxfield, dort die Collection als CSV
   exportieren; „Sammlung hochladen“ (oder die CSV auf „Als Sammlung“ ziehen) prüft die CSV und legt sie als neue Datei
   `data/moxfield-<Zeitstempel>.csv` ab. Sie gilt ab dann als Sammlung, auch wenn der Server mit
   `--collection` gestartet wurde (bis zum nächsten Neustart). Ältere Exporte bleiben liegen und
   werden nie überschrieben oder gelöscht.
10. „Treatments“ zeigt zu einem Set (z. B. `blb`) alle Varianten: Showcase, Extended Art, Borderless,
    Full Art, Inverted, Surge Foil, Serialized usw. Die Tabelle nennt je Treatment Anzahl, günstigste
    und teuerste Karte und die Summe der Cardmarket-Trendpreise. Ein Klick auf eine Zeile zeigt die Karten
    mit Bildern und Preis, sortiert nach Preis, Nummer oder Name, filterbar nach Seltenheit. Die Preise stammen
    pro Druck aus dem Cardmarket Price Guide (derselbe Download wie bei `prices`). „Preis“ schaltet zwischen
    Non-Foil, Foil und beiden Preisen nebeneinander um. Geöffnete Treatments schließt das „×“, mit „⊘“ in der
    Tabelle blendet man uninteressante Treatments dauerhaft aus („Ausgeblendet (n)“ holt sie zurück). Mit „Besitz abgleichen“
    erscheint je Karte, ob du genau diesen Druck oder nur eine andere Version besitzt, und man kann auf
    fehlende Drucke filtern (nutzt die Moxfield-CSV aus `data/`).
11. „Meine Sammlung“ zeigt deine ganze Sammlung, je Druck und Ausführung (Foil) ein Eintrag. Filter:
    Text (Name, Typ, Regeltext), Tags, Set, Kartentyp, Seltenheit, Farben, Foil, Sprache, im Deck,
    Manawert, Preis, Anzahl. Sortierungen: Name, Preis, Gesamtwert, Anzahl, zuletzt geändert,
    Manawert, Farbe, Kartentyp, Seltenheit, Erscheinungsdatum, Set und Nummer, EDHREC-Rang,
    Kaufpreis, Wertänderung. Für die Daten gehen Set-Code und Sammlernummer deiner Drucke an Scryfall.
12. Alle Karten eines Tags: In der Tag-Ansicht beim Tag „Alle Karten“ (Kopf der aufgeklappten Karten)
    oder beim Überfahren in der Tag-Liste „↗ alle“ anklicken. Es erscheinen alle Karten mit diesem Tag
    oder einem Kind-Tag (nicht nur die im Deck), mit „Im Deck“, Besitz und dem günstigsten
    Cardmarket-Trend aller Drucke. Filter und Sortierungen wie bei „Meine Sammlung“, dazu „nur in
    Sammlung“/„nicht in Sammlung“ und „nur direkt getaggt“; die Farben sind mit der Farbidentität des
    Decks vorbelegt. Darüber eine Auswertung nach Kartentyp und Manawert, ein Klick filtert darauf.
    Auch die Tags im Kartendialog führen hierher. Der Reiter „Tag: …“ bringt einen zurück. Beim ersten
    Mal fragt der Server die Karten bei Scryfall ab (große Tags wie Ramp: bis zu zwei Minuten), danach
    liegen sie 7 Tage in `.cache/web_oracles.json`.
13. Die Bilder lädt der Browser direkt von Scryfall, an Scryfall gehen nur Kartennamen, an EDHREC nur
    der Name des gewählten Commanders. Von MTGJSON werden nur Precon-Listen geladen.

Details: [specs/web.md](specs/web.md).

## Fehlende Karten eines Sets (`missing`)

1. In Moxfield die Collection als CSV exportieren und in `data/` ablegen (der Ordner ist
   in `.gitignore`). Es gilt die neueste `*.csv` dort. Alternativ `--collection <csv>` oder
   im Frontmatter `collection-file: <Pfad>`.
2. `missing <notiz.md> --set <code>` ausführen (z. B. `hob`). Der Set-Code kann auch im
   Frontmatter stehen: `missing-set: hob`.
3. Die Notiz enthält je Seltenheit eine Tabelle der fehlenden Karten mit Scryfall-Link und
   Cardmarket-Preisen, die teuersten oben. Als "vorhanden" zählt jeder Druck der Karte.
4. Neue Karten sind in der Spalte `Kaufen` mit `x` vorgemerkt. Zum Ausschließen das `x`
   löschen, das bleibt beim erneuten Lauf erhalten. Die Trend-Summe oben
   nennt die markierten und alle fehlenden Karten. `missing <notiz.md> --export` schreibt sie als
   `<notiz>-wants.txt` (`1 <Name>` je Zeile) für den Wants-Import auf Cardmarket.
5. Erneutes Ausführen aktualisiert die Tabellen. Markierungen und eigene Spalten bleiben,
   inzwischen vorhandene Karten verschwinden. An Scryfall gehen nur Set-Code und
   Seltenheit, nie die Sammlung.

## Wishlist übernehmen (`wants`)

1. Die Wishlist auf Cardmarket eingeloggt öffnen und mit Strg+S als "Nur HTML" speichern.
2. Den Pfad zur Datei einmal im Frontmatter der Zielnotiz eintragen:

       ---
       wants-page: ~/Downloads/meine-wishlist.html
       ---

3. `wants` auf die Notiz anwenden. Die Preise werden dabei direkt eingetragen, in alle
   Tabellen der Notiz mit Spalte `Name`. `--no-prices` schaltet das ab.

Für ein Update die Seite erneut unter demselben Namen speichern und `wants` wiederholen.
Relative Pfade gelten ab dem Ordner der Notiz. `--page` übergeht das Frontmatter.

- Es entsteht je Kartentyp eine Tabelle, mit Scryfall-Links. Dafür gehen
  die Kartennamen an Scryfall.
- Oben in der Notiz steht die Trend-Summe der Wishlist (Anzahl mal `Preis Trend`).
- Die Spalte `Funktion` füllst du selbst. Sie und eigene Spalten bleiben beim nächsten
  Export erhalten. Entfernte Karten mit Einträgen wandern in eine eigene Tabelle.
- Verwaltet werden nur die Überschriften wie `## Land (5)` mit ihrer Tabelle, daran
  erkennt das Script sie wieder. Sonstiger Inhalt der Notiz bleibt erhalten.
- Die Notiz merkt sich nicht, aus welcher Liste sie stammt. Zeigt `wants-page` auf eine
  andere Liste, gelten die bisherigen Karten als entfernt.
- Die gespeicherte Seite kann persönliche Daten enthalten. Nicht committen.

## Preise eintragen (`prices`)

- Bearbeitet werden Tabellen mit einer Spalte `Name`, als Text oder `[Name](url)`.
- Die Spalten `Preis low`, `Preis Trend` und `Link` werden bei jedem Lauf überschrieben,
  auch eine schon vorhandene eigene Spalte `Link`. Eine Spalte `Preis` wird ersetzt.
- `prices` legt außerdem eine Spalte `Bemerkungen` für eigene Notizen an.
- Die Tabellen werden nach `Preis Trend` absteigend sortiert (`--no-sort` schaltet das ab).
- Der Stand der Preisdaten steht einmal ganz oben in der Notiz.
- Die Preise sind ungefilterte Richtwerte: das Minimum über alle Drucke, ohne
  Rücksicht auf Sprache, Zustand oder Verkäuferland.

## Karten verlinken (`links`)

Aus `- Sol Ring (Ramp)` wird `- [Sol Ring](<Scryfall-URL>) (Ramp)`. `prices` macht das
automatisch mit (abschaltbar mit `--no-links`). Die Regeln stehen in
[specs/links.md](specs/links.md).

- Der Name muss am Anfang einer Zeile oder eines Listenpunkts stehen (auch `A + B`)
  oder in der Tabellenspalte `Name`. Fließtext und Überschriften bleiben unverändert.
- Der Name muss englisch und richtig geschrieben sein, inklusive Groß-/Kleinschreibung.
- An Scryfall gehen nur Namen, die im Cardmarket-Katalog stehen.

## Obsidian

1. Das Plugin [Shell commands](obsidian://show-plugin?id=obsidian-shellcommands)
   installieren und aktivieren.
2. In den Plugin-Einstellungen je Utility einen Befehl anlegen (setzt die
   pipx-Installation von oben voraus).

   Windows (CMD):

       mtg-utils prices "{{file_path:absolute}}"
       mtg-utils links "{{file_path:absolute}}"
       mtg-utils wants "{{file_path:absolute}}"
       mtg-utils missing "{{file_path:absolute}}"
       mtg-utils deck "{{file_path:absolute}}"

   macOS (ungetestet):

       mtg-utils prices {{file_path:absolute}}
       mtg-utils links {{file_path:absolute}}
       mtg-utils wants {{file_path:absolute}}
       mtg-utils missing {{file_path:absolute}}
       mtg-utils deck {{file_path:absolute}}

3. Die Ausgabe als Benachrichtigung anzeigen lassen und bei Bedarf einen Hotkey vergeben.
4. Mit einer Testnotiz prüfen, deren Pfad Leerzeichen und Umlaute enthält, am besten
   zuerst mit `--dry-run`.
   - Unter Windows sind die Anführungszeichen nötig, weil das Plugin bei CMD nichts
     maskiert. Ohne sie meldet das Script `unrecognized arguments`.
   - Unter macOS maskiert das Plugin selbst, daher ohne Anführungszeichen (ungetestet).
   - Findet Obsidian `mtg-utils` nicht, `pipx ensurepath` ausführen und Obsidian neu starten.

## Tests

    .venv\Scripts\python -m pytest     # Windows
    .venv/bin/python -m pytest         # macOS
