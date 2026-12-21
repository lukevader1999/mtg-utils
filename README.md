# mtg-utils

Lokale Web-Oberfläche rund um Magic: The Gathering: Funktions-Tags eines Decks mit Kartenbildern
durchklicken, Deckaufbau-Übersicht, Karten der Sammlung ohne Deck, die ganze Sammlung mit Filtern,
alle Karten eines Tags, EDHREC-Empfehlungen, Treatments eines Sets mit Cardmarket-Preisen, Kartensuche.

Die Details stehen in [SPEC.md](SPEC.md) und [specs/web.md](specs/web.md).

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

1. „Neues Deck“: Moxfield-CSV oder Textliste (`1 Sol Ring`) einfügen, eine Datei wählen oder
   aus dem Explorer/Finder auf die Seite ziehen, einen Namen vergeben. Beim Ziehen erscheinen zwei
   Flächen: „Als Deck“ und „Als Sammlung“. Nennt die Liste einen Druck (Textzeile `2x Wrath (C21) 263`
   oder die CSV-Spalten `Edition` und `Collector Number`), zeigen die Kartenbilder genau diesen Druck, sonst den
   Standarddruck von Scryfall. Auch der Preis ist dann der Cardmarket-Trend genau dieses Drucks, bei Foil
   (CSV-Spalte `Foil`, Textliste `*F*`) der Foil-Preis (Plakette „F“); Foil-Karten haben einen Glanz auf dem Bild. Steht eine Karte in mehreren Drucken im Deck,
   gilt der erste.
2. Im Tab „Tags“ wählt der Umschalter über der Ansicht „Im Deck“ oder „In Sammlung, nicht im Deck“.
   Links einen Tag anklicken: rechts klappen seine Karten mit Bildern auf, nochmal klicken
   schließt ihn. Mehrere Tags können offen sein, jeder in einem eigenen Block. Der Regler
   „Größe“ steuert die Ansicht, ein Klick auf eine Karte
   zeigt Details und ihre Tags. Der Link am Tag öffnet die Scryfall-Suche (nach EDHREC-Rang).
3. Die Blacklist blendet unbrauchbare Tags aus: „⊘ Deck“ nur für das aktuelle Deck, „⊘ immer“
   für alle Decks. Der Knopf „Blacklist“ bearbeitet beide Listen als Text (`*` als Muster).
4. Decks, Blacklists und Kategorien liegen im Ordner `data/web/` (in `.gitignore`) und sind damit in jedem
   Browser gleich. Es gibt keine Anmeldung: nur lokal oder im Homelab betreiben, nicht ins
   offene Netz stellen.
5. Das Suchfeld oben rechts findet Karten im Deck und in der Sammlung oder bei Scryfall (auch
   beliebige Karten, Name darf ungenau sein) und zeigt ihre Tags und Oberkategorien.
6. „Deck-Analyse“ beginnt mit einer Suche im Deck in der **Scryfall-Syntax** (z. B.
   `t:legendary t:artifact`, `o:"draw a card"`, `otag:ramp`, `c:g mv<=2`); sie läuft bei Scryfall,
   beschränkt auf die Karten des Decks (gesendet werden nur diese Namen und dein Suchausdruck).
   Dazu Kartentypen (Artefakt, Kreatur, …) als sofortige Filter, die zugleich gelten. Darunter stehen die
   Kategorien (Länder, Ramp, Karten ziehen, Removal, Board Wipes, Schutz, Recursion, Tutoren)
   nur mit ihrer Anzahl, dazu Kartentypen und Manakurve. Ein Klick auf eine Kategorie zeigt ihre
   Karten. „Kategorien anpassen“ ändert Tags und Typ je Deck. Sie werden wie die Blacklist auf
   dem Server gespeichert.
7. „EDHREC“ (ganz rechts): Commander wählen (je Deck gespeichert), dann stehen die beliebtesten
   Karten dieses Commanders bei EDHREC nach Typ sortiert da, absteigend nach **Lift** (oder
   Synergie/Verbreitung; der Pfeil neben jeder Sortierung kehrt die Richtung um), mit „Im Deck“ und „Besitz“; „Bei EDHREC ansehen“ öffnet die Seite des Commanders. Führt der Commander einen Precon an,
   blendet „Precon-Karten ausblenden“ dessen Karten aus (Liste von [MTGJSON](https://mtgjson.com)). Filter zeigen z. B. nur Karten, die du
   besitzt, aber nicht im Deck hast. Die Gruppierung nach Typ lässt sich ausschalten (eine Liste). EDHREC hat keine offizielle Schnittstelle: Die Daten werden
   je Commander dauerhaft in `data/web/edhrec/` gespeichert, nach 7 Tagen neu geladen, und bleiben
   nutzbar, falls EDHREC nicht mehr antwortet.
8. „Exportieren“ am Tag gibt die Karten als Textliste (`1 Sol Ring`)
   zum Kopieren oder als `.txt` aus, zum Einfügen in Moxfield (Deck → Import/Bulk Edit).
   Beim Deck zählt die Anzahl im Deck, bei der Sammlung immer 1.
9. Im Tab „Tags“ stellt „In Sammlung, nicht im Deck“ dieselbe Tag-Ansicht für Karten dar, die du
   besitzt, aber nicht im Deck hast, standardmäßig nur in der Farbidentität des Decks (ohne
   Basic Lands). Die Sammlung ist der neueste Moxfield-Export in `data/`,
   oder `--collection <csv>`. Beim ersten Start lädt der Server im Hintergrund den Scryfall-Bulk
   `all_cards` (ca. 217 MB) und baut daraus `.cache/cards.sqlite` (Stand: `GET /api/index`);
   bis dahin fragt er Scryfall einzeln ab, danach läuft alles lokal. Der Index gilt 7 Tage.
   Aktualisieren: „Collection bei Moxfield“ (Kopfzeile) öffnet Moxfield, dort die Collection als CSV
   exportieren; „Sammlung hochladen“ (oder die CSV auf „Als Sammlung“ ziehen) prüft die CSV und legt sie als neue Datei
   `data/moxfield-<Zeitstempel>.csv` ab. Sie gilt ab dann als Sammlung, auch wenn der Server mit
   `--collection` gestartet wurde (bis zum nächsten Neustart). Ältere Exporte bleiben liegen und
   werden nie überschrieben oder gelöscht.
10. „Treatments“ zeigt zu einem Set (z. B. `blb`) alle Varianten: Showcase, Extended Art, Borderless,
    Full Art, Inverted, Surge Foil, Serialized usw. Die Tabelle nennt je Treatment Anzahl, günstigste
    und teuerste Karte und die Summe der Cardmarket-Trendpreise. Ein Klick auf eine Zeile zeigt die Karten
    mit Bildern und Preis, sortiert nach Preis, Nummer oder Name, filterbar nach Seltenheit. Die Preise stammen
    pro Druck aus dem Cardmarket Price Guide. „Preis“ schaltet zwischen
    Non-Foil, Foil und beiden Preisen nebeneinander um. Geöffnete Treatments schließt das „×“, mit „⊘“ in der
    Tabelle blendet man uninteressante Treatments dauerhaft aus („Ausgeblendet (n)“ holt sie zurück). Mit „Besitz abgleichen“
    erscheint je Karte, ob du genau diesen Druck oder nur eine andere Version besitzt, und man kann auf
    fehlende Drucke filtern (nutzt die Moxfield-CSV aus `data/`).
11. „Sammlung durchsuchen“ hat oben den Umschalter „Meine Sammlung / Alle Karten eines Tags“: „alle Karten eines Tags“ zeigt statt der Sammlung alle Karten eines
    Tags (Tag über „↗ alle“, die Suche oder die Tags einer Karte wählen; „Deck“ und „Besitz“ filtern
    danach, so entstehen „nicht im Deck“, „weder im Deck noch in Sammlung“ usw.). „Meine Sammlung“ zeigt deine ganze Sammlung, je Druck und Ausführung (Foil) ein Eintrag. Filter:
    Text (Name, Typ, Regeltext), Tags, Set, Kartentyp, Seltenheit, Farben, Foil, Sprache, im Deck,
    Manawert, Preis, Anzahl. Sortierungen: Name, Preis, Gesamtwert, Anzahl, zuletzt geändert,
    Manawert, Farbe, Kartentyp, Seltenheit, Erscheinungsdatum, Set und Nummer, EDHREC-Rang,
    Kaufpreis, Wertänderung. Für die Daten gehen Set-Code und Sammlernummer deiner Drucke an Scryfall.
12. Alle Karten eines Tags: In der Tag-Ansicht beim Tag „Alle Karten“ (Kopf der aufgeklappten Karten)
    oder beim Überfahren in der Tag-Liste „↗ alle“ anklicken. Es erscheinen alle Karten mit diesem Tag
    oder einem Kind-Tag (nicht nur die im Deck), mit „Im Deck“, Besitz und dem günstigsten
    Cardmarket-Trend aller Drucke. Filter und Sortierungen wie bei „Sammlung durchsuchen“, dazu „nur in
    Sammlung“/„nicht in Sammlung“ und „nur direkt getaggt“; die Farben sind mit der Farbidentität des
    Decks vorbelegt. Darüber eine Auswertung nach Kartentyp und Manawert, ein Klick filtert darauf.
    Auch die Tags im Kartendialog führen hierher. Der Reiter „Tag: …“ bringt einen zurück. Beim ersten
    Mal fragt der Server die Karten bei Scryfall ab (große Tags wie Ramp: bis zu zwei Minuten), danach
    liegen sie 7 Tage in `.cache/web_oracles.json`.
13. „Land-Base“ zeigt ganz oben die Landanzahl des Decks (gesamt, Basics, mehrfarbig, Utility, Fetchlands, farblos; Mehrfarbig, Utility und Fetchlands stammen aus den Scryfall-Tags, ein Land kann in mehreren Gruppen stehen; die Erklärung dazu steht hinter „Wie wird gezählt?“ und ist zugeklappt) und je Farbe die
    Manaquellen mit Anteil und Aufschlüsselung nach Art (Basics, Mehrfarbig, Utility; ein Land kann in mehreren stehen; Fetchlands zählen nicht als
    Quelle, ihre Reichweite steht extra). Darunter die Dual-Land-Tabelle: je Landfamilie (Shocklands, Checklands, Fetchlands,
    Triomes, Thriving-Länder …, nur Familien mit Karten im Deck), welche Farbpaare (Thriving-Länder: Einzelfarben)
    abgedeckt sind; die zweite, frei gewählte Farbe eines Thriving-Lands zählt als Quelle in allen Deckfarben. Die Paare ergeben sich aus der
    Farbidentität des Commanders (sonst der Deck-Karten). Eine Lücke anklicken zeigt passende Karten, nach Preis
    sortiert; „–“ heißt, dass es im gewählten Format (oder Budget) keine passende Karte gibt. Weitere Familien
    lassen sich einblenden, ein Aufklapper zeigt Landanzahl und Manaquellen je Farbe (Fetchlands zählen nicht).
    Darunter steht der Katalog aller Familien mit Spielbedingung, Karten und Durchschnittspreis
    (Cardmarket-Trend, jede Karte einmal), filterbar nach Farben, Familie, Format und Budget. Der Katalog geht
    auch ohne Deck. Den Formatfilter braucht die Legalität aus dem Kartenindex: Ein Index, der vor dieser
    Funktion gebaut wurde, hat sie nicht; dann ist der Filter aus, bis der Index neu gebaut ist (`--refresh`).
14. Die Bilder lädt der Browser direkt von Scryfall, an Scryfall gehen nur Kartennamen, an EDHREC nur
    der Name des gewählten Commanders. Von MTGJSON werden nur Precon-Listen geladen.

## Tests

    .venv\Scripts\python -m pytest     # Windows
    .venv/bin/python -m pytest         # macOS
