# Spezifikation: `serve` – Web-Oberfläche für die Deck-Tag-Auswertung

Stand: umgesetzt (Abgleich mit dem Code am 25.12.2026). Baut auf [tags.md](tags.md) auf.
Gemeinsame Regeln stehen in [AGENTS.md](../AGENTS.md). Eigene Specs haben
[EDHREC](edhrec.md), [Treatments](treatments.md), [Sammlung durchsuchen und alle Karten eines Tags](browse.md),
[Land-Base](lands.md), [Deckbau](deckbau.md) und [KI-Chat](ai_chat.md).

## 1. Ziel
Eine lokale Web-App, in der man ein Deck lädt und die Funktions-Tags interaktiv durchsucht:
Tag anklicken, die Karten dieses Tags klappen mit Kartenbildern auf, nochmal klicken, sie
klappen zu. Dazu kommen eine Übersicht zum Deckbauen (Kategorien, Typen, Manakurve),
die Ansicht der Sammlungskarten, die nicht im Deck sind, eine Kartensuche mit Tags, Export als
Textliste, Links in die Moxfield-Collection und die beliebtesten Karten des Commanders bei EDHREC
(nach Typ, mit Lift). Die Web-Oberfläche ist die einzige Benutzeroberfläche des Projekts.

Die App soll lokal laufen, später auf dem Homelab und irgendwann öffentlich gehostet
werden können. Das bestimmt die Regeln in Abschnitt 3.

## 2. Aufruf
    python -m mtg_utils serve [--host 127.0.0.1] [--port 8000] [--data-dir <ordner>] [--collection <csv>] [--refresh]

- Standard ist nur `localhost`. Fürs Homelab explizit `--host 0.0.0.0`.
- `--data-dir`: Ordner für gespeicherte Decks und Blacklist (Standard `data/web`).
- `--collection`: Moxfield-CSV der Sammlung (Standard: die neueste `data/*.csv`).
- `--refresh`: Tag-Daten und Kartendaten beim Start neu laden (sonst Cache, 24 h).
- Beim Start werden die Tag-Daten geladen, dann ist der Server bereit. Ausgabe: die URL.

## 3. Regeln für den Betrieb
- **Ein Nutzer, Speicher auf dem Server.** Decks und Blacklist liegen als JSON-Dateien im
  Ordner `data/web/` (`--data-dir` ändert ihn; `data/` ist in `.gitignore`): `decks/<id>.json`
  (Name, Text, Commander, deck-eigene Blacklist, eigene Kategorien, Änderungszeit), `blacklist.json` (Liste für alle
  Decks; fehlt die Datei, gilt die Standardliste aus `deck/config.py`) und `treatment_blacklist.json`
  (ausgeblendete Treatments); dazu die dauerhaften Ordner `edhrec/` und `precons/` ([edhrec.md](edhrec.md)). Dadurch sind die Daten
  in jedem Browser und auf jedem Gerät gleich, das auf den Server zugreift.
- **Kein Konto, kein Mehrbenutzerbetrieb.** Wer den Server erreicht, sieht und ändert alles.
  Für den öffentlichen Betrieb wäre getrennter Speicher je Nutzer nötig; das ist bewusst nicht
  gebaut. Bis dahin läuft die App nur lokal oder im Homelab (nicht ins offene Netz stellen).
- **Gespeichert werden nur Eingaben** (Decktext, Name, Blacklists, Kategorien), keine Auswertung. Die Auswertung wird bei jedem Öffnen neu berechnet
  (Tag-Daten sind dann aktuell). Karten kommen aus dem Kartenindex
  (sonst von Scryfall) und bleiben bis zum Neustart im Speicher. Ein fehlerhaftes Deck wird nicht gespeichert;
  schlägt nur die Auswertung eines gespeicherten Decks fehl (Scryfall nicht erreichbar), bleibt
  der Text les- und bearbeitbar.
- **Keine Pfade vom Client.** IDs sind 12 Hex-Zeichen und werden geprüft; der Server liest
  und schreibt nur im Datenordner.
- **Grenzen:** maximal 1 MB Anfrage, 500 Karten je Deck, Namen bis 100 Zeichen, bis 500
  Blacklist-Einträge, bis 30 Kategorien je Deck. Werte in `web/config.py`.
- **Scryfall-Rücksicht.** Nur Kartennamen, `oracle_id`, Set-Code und Sammlernummer sowie Suchausdrücke
  gehen raus (siehe [data-sources.md](data-sources.md) 3.2), mit
  Zwischenspeicher und den Abständen aus `scryfall.py` (große Abfragen in Häppchen, damit andere
  Anfragen nicht warten müssen). Kartenbilder lädt der **Browser direkt** von Scryfall; der
  Server lädt und speichert keine Bilder. Die Seite nennt Scryfall als Quelle.
- **Transport austauschbar.** Routen und Logik stehen in `web/app.py` (ohne HTTP), die
  HTTP-Schicht `web/server.py` ist dünn und kann durch FastAPI/Uvicorn ersetzt werden.
- Für ein späteres Hosting im offenen Netz: Anmeldung/Speicher je Nutzer, Rate-Limit und
  HTTPS (am besten im Reverse Proxy). Nicht im Umfang.

## 4. Schnittstelle
Alle Antworten sind JSON (UTF-8), Fehler `{"error": "<Meldung>"}` mit passendem Statuscode.

| Route | Zweck |
| --- | --- |
| `GET /api/decks` | Liste `{decks: [{id, name, updated}]}`, neueste zuerst |
| `POST /api/decks` | `{name?, text}` → speichert und wertet aus; Antwort `{id, name, updated, blacklist, text, data}` und die Felder aus [deckbau.md](deckbau.md) 6 (`count`, `warnings`, `commander_colors`). Statt `text` genügt `commander` |
| `GET /api/decks/<id>` | wie oben, `data` frisch berechnet; bei Auswertungsfehler `data: null` und `error` |
| `PUT /api/decks/<id>` | beliebig `{name, text, commander, blacklist, categories}` (`categories: null` = Standard, `commander: null` löscht); mit `text` wird neu ausgewertet (`data` in der Antwort) |
| `DELETE /api/decks/<id>` | löscht |
| `POST /api/decks/<id>/cards`, `GET /api/decks/<id>/cardsearch` | Karten ändern und suchen im Deckbau, siehe [deckbau.md](deckbau.md) |
| `GET /api/decks/<id>/collection[?all=1][&with_deck=1]` | Karten der Sammlung, die nicht im Deck stehen, im Format von `data` plus `source` (Dateiname) und `restricted`; `with_deck=1` lässt die Karten des Decks stehen ([deckbau.md](deckbau.md)) |
| `GET /api/collection` | `{source, cards}`: aktuelle Sammlung (Dateiname, Anzahl Karten); ohne Sammlung `400` |
| `PUT /api/collection` | `{text}`: Moxfield-CSV (bis 20 MB) prüfen und als `data/moxfield-<Zeitstempel>.csv` ablegen; sie ist ab dann die aktuelle Sammlung (auch bei `--collection`). Antwort wie `GET`; ungültige CSV: `400` |
| `GET /api/lands[?deck=<id>]` | Reiter „Land-Base“ (Details in [lands.md](lands.md)): `cards` (Katalog aller Landfamilien, je Karte einmal, mit `family`, `colors`, `legal` (Formate oder `null`), `price`, `cardmarket_uri`), `families`, `formats`, `legality_known`, `prices_known`; mit `deck` zusätzlich `deck {colors, colors_source, lands, sources, cards, lands_all}` (Farben des Commanders, sonst der Deck-Karten; Landanzahl, Manaquellen je Farbe, Länder des Decks mit Kategorie; `lands_all` je Land zusätzlich `fixing`, `utility`, `fetch` (Scryfall-Tags, siehe lands.md), `price` (Cardmarket-Trend, bei genanntem Druck dessen Preis) und `foil`). Unbekanntes Deck `404`, Index noch nicht gebaut `400` |
| `GET /api/decks/{id}/sideboard` | Sideboard des Decks: `{count, data}` (`data` im Format von `data` des Decks, mit Tags und Preisen; `null` ohne Sideboard). Gespeichert ist die Liste als Feld `sideboard` (Text) im Deck; `PUT /api/decks/{id}` mit `sideboard` ersetzt sie (`null` oder leer löscht), ungültig `400` (keine Karten, mehr als 500, quoted CSV ohne Spalten Count/Name). Deck-Antworten nennen `sideboard` als Kartenanzahl |
| `GET /api/decks/<id>/search?q=` | Suche im Deck in Scryfall-Syntax: `{q, names}` |
| `GET /api/index` | Stand des Kartenindex: `{state, error, updated_at, rows, built_at}` |
| `GET /api/card?name=<text>` | Eine beliebige Karte nach Namen: genauer Treffer aus dem Kartenindex, sonst unscharfe Suche bei Scryfall (`cards/named?fuzzy=`), im Kartenformat von `data` ohne `id`/`copies`, plus `direct` und `inherited` (Tags `{slug, label}`); Treffer werden zwischengespeichert; unbekannt oder mehrdeutig: `400` |
| `GET /api/blacklist` | `{patterns, default, customized}` |
| `PUT /api/blacklist` | `{patterns: [...]}` setzt die Liste, `null` stellt den Standard wieder her |

- Antworten für Decks enthalten `categories` (die wirksame Liste) und `customized` (`true`, wenn
  das Deck eigene Kategorien hat). Kategorie: `{name, tags: [Slug], type}`; Pflicht sind ein Name und mindestens ein Tag oder
  ein Typ, höchstens 30 Kategorien. Ungültiges: `400`, nichts wird gespeichert.
- Eingabe `text`: Moxfield-CSV (Kopfzeile `Count,Name`, Proxys zählen mit) oder Textliste
  (`1 Sol Ring`, `2x Wrath (C21) 263`, `Plains`; `//` und `#` sind Kommentare).
- **Welcher Druck (Regel für alle Ansichten):** Bild, Foil-Glanz, Preis und Scryfall-Link einer Karte stammen von
  1. dem Druck, den das Deck bzw. Sideboard nennt (nächster Punkt),
  2. sonst dem **eigenen Druck** aus der Sammlung: dem mit den meisten Exemplaren (Ausführungen zusammengezählt), bei
     Gleichstand dem neueren; gezeigt wird seine häufigere Ausführung, bei Gleichstand Non-Foil,
  3. sonst dem Standarddruck mit dem kleinsten Cardmarket-Trend aller Drucke.

  Das gilt für Tags (alle drei Quellen), „Alle Karten eines Tags“, Deck-Analyse, EDHREC-Tipps, Deckbau, Sideboard,
  Land-Base und Kartensuche. Ausnahmen: „Meine Sammlung“ und Treatments zeigen ohnehin jeden Druck einzeln; im
  Landkatalog bleibt der Preis der günstigste, weil Budget und Familien danach vergleichen. Proxys zählen nicht als
  Besitz. Kennt Scryfall einen eigenen Druck nicht, gilt der nächsthäufige; bei einem Fehler beim Abruf der
  Standarddruck. Code: `collection/prints.py` (Auswahl) und `web/own_prints.py` (`OwnPrints`, einmal je App).
  Karten mit bestimmtem Druck tragen `print` (`{set, number, own}`, `own`: aus der Sammlung gewählt), dazu
  `owned_prints` (`[{set, number, finish, count}]`); der Kartendialog listet damit alle eigenen Drucke auf.
- **Druck im Deck:** Nennt das Deck einen Druck (Textzeile `(SET) Nummer`, CSV-Spalten `Edition` und
  `Collector Number`), zeigen `images` und `images_back` dieser Karte den Druck, nicht den Standarddruck
  (`api.deck_printings`, `api.printing_cards`). Die Drucke kommen über `browse.PrintLookup` (Set + Sammlernummer,
  Kartenindex, sonst Scryfall, mit Zwischenspeicher). Steht dieselbe Karte in mehreren Drucken im Deck, gilt der
  erste. Karten ohne Druckangabe folgen der Regel oben; ein unbekannter Druck und ein Fehler beim Abruf lassen den Standarddruck stehen.
  Der Preis (`price`) ist dann der Cardmarket-Trend **genau dieses Drucks** (über seine `cardmarket_id`), bei Foil
  (CSV-Spalte `Foil` = `foil`/`etched`, Textliste `*F*`/`*E*`) der Foil-Trend; die Karte trägt dann `foil: true`. Foil-Karten tragen im Browser einen dezenten, stehenden Glanz (CSS-Regenbogenstreifen über Bild, Hover-Vorschau und Detailansicht).
  Hat der Druck dort keinen Preis, ist `price` `null`; ohne Druck (genannt oder eigen) oder ohne `cardmarket_id` bleibt es der
  kleinste Trend aller Drucke. Tags und Zählung hängen weiter an Name und `oracle_id`. Das gilt für `data` (Tags, Übersicht, Deck-Ansicht)
  und für `lands_all` der Land-Base (`api.lands_of_deck`); Rückgabe sonst unverändert.
- Blacklist-Einträge sind Tag-Slugs oder Muster mit `*` und `?`; gespeichert wird getrimmt,
  ohne Leerzeilen und Dubletten.
- `data`, so gebaut, dass der Browser **ohne weitere Anfragen** filtern kann:

      {
        "total": 94, "tagged": 88, "colors": "RG",
        "cards": [ { "id": 0, "name": "...", "copies": 1, "scryfall_uri": "...",
                     "type_line": "...", "mana_cost": "...", "cmc": 3.0, "color_identity": "RG", "oracle_text": "...", "edhrec_rank": 1234 | null,
                     "images": {"small": "...", "normal": "..."} | null,
                     "images_back": {...} | null } ],
        "tags": [ { "slug": "removal", "label": "Removal", "kind": "direct|inherited",
                    "count": 12, "share": 0.13, "search_uri": "...",
                    "cards": [ { "id": 4, "direct": true } ] } ],
        "unknown": ["..."], "untagged": [0, 7]
      }

- Die Antwort enthält **alle** Tags, auch die der Blacklist. Ausblenden ist Sache des Browsers
  (siehe 5). Zählregeln: jede Kopie zählt; „Direkt“ sind die Tags der Karte selbst, „Oberkategorien“ die nur über Eltern-Tags erreichten (ohne die direkten der Karte); Sortierung nach Anzahl, dann Name (Code in `deck/count.py`).
- Doppelseitige Karten: `images` = Vorderseite, `images_back` = Rückseite (sonst `null`).
- **Sammlung ohne Deck:** Quelle ist der neueste Moxfield-Export `data/*.csv` (`serve --collection <csv>` überschreibt), neu gelesen, wenn sich die
  Datei ändert; Proxys zählen nicht als Besitz. Abgezogen werden alle Karten des Decks (nach
  Namen, jeder Druck). Basic Lands zählen nicht. Standardmäßig bleiben nur Karten in der
  Farbidentität des Decks (`?all=1` hebt das auf). `copies` ist die Anzahl im Besitz.
  Die Auswertung ist die gleiche wie beim Deck (`assemble`). Die Karten kommen aus dem
  Kartenindex; solange er fehlt, von Scryfall, was bei großen Sammlungen wegen der Abstände dauert.
  Ohne Sammlung: Fehler 400 mit Hinweis.
- **Sammlung aktualisieren:** In der Kopfzeile öffnet „Collection bei Moxfield“ die Moxfield-Collection
  (`https://moxfield.com/collection`, neuer Tab); dort per Export die CSV laden. „Sammlung hochladen“
  (oder die Datei auf „Als Sammlung“ ziehen) schickt sie an `PUT /api/collection`; Sammlung und EDHREC-Besitzstatus werden danach neu geladen.
  Gespeichert wird als neue Datei mit Zeitstempel im Ordner `data/` (in `.gitignore`); ältere Exporte
  bleiben unverändert liegen und werden nie gelöscht. Da immer die neueste CSV zählt, gilt die
  hochgeladene danach; eine mit `--collection` gesetzte Datei wird für die laufende Sitzung ersetzt.
  Geprüft wird wie beim Lesen (Spalten `Count`, `Name`, mindestens eine Karte), sonst wird nichts gespeichert.
- **Sortierrichtung:** Neben jeder Sortierung (Tag-Ansicht, EDHREC, Treatments) kehrt ein
  Pfeilknopf die Richtung um; eine andere Sortierung setzt auf deren Standard zurück. Karten ohne
  Preis bzw. EDHREC-Rang stehen immer am Ende.
- **Dateien hineinziehen:** Zieht man eine Datei auf die Seite, erscheinen zwei Ablageflächen:
  „Als Deck“ füllt das Deck-Formular (Name aus dem Dateinamen), „Als Sammlung“ lädt die CSV wie
  „Sammlung hochladen“ hoch. Ist ein Dialog offen, wird die Datei ignoriert.
- `GET /` und `GET /static/...` liefern die Oberfläche aus `mtg_utils/web/static/`.

## 5. Oberfläche
Eine Seite, Vanilla-JS, ohne Framework und ohne Node. Zwei Spalten.

- **Decks:** Auswahlliste im Kopf, „Neues Deck“, „Bearbeiten“ (Name und Text), „Löschen“.
  Ohne Angabe in der URL öffnet sich das zuletzt geänderte Deck. Neues Deck: Name, Commander (genügt allein, siehe [deckbau.md](deckbau.md)), Textfeld,
  Datei-Auswahl (`.csv`, `.txt`) oder Drag-and-drop.
- **Blacklist, zwei Ebenen:** Ein Tag ist ausgeblendet, wenn er in der Liste **für alle Decks**
  oder in der Liste **dieses Decks** steht. Beim Überfahren einer Tag-Zeile erscheinen „⊘ Deck“
  und „⊘ immer“; ausgeblendete Tags (nur über die Suche sichtbar, mit Vermerk der Ebene) haben
  „＋ einblenden“. Wird ein Tag durch ein Muster ausgeblendet, öffnet sich stattdessen der
  Bearbeitungsdialog („Blacklist“-Knopf) mit beiden Listen als Text und „Standard“-Knopf für
  die Liste aller Decks.
- **Tag-Liste (links):** Umschalter „Direkt / Oberkategorien“, Suchfeld, je Zeile Name,
  Anzahl und Anteil als Balken. Sortierung nach Anzahl, dann Name.
- **Karten (rechts):** Klick auf einen Tag öffnet seine Karten **in der Liste darunter**
  (Akkordeon), erneuter Klick schließt. Mehrere Tags können gleichzeitig offen sein. Beim
  Aufklappen gibt es kein Neuladen.
- **Kartenansicht:** Sortierung nach Name, Manawert, EDHREC-Rang oder Preis (Karten ohne Rang bzw. Preis am Ende). Bilder als Raster mit `loading="lazy"` (Größe per Regler),
  Anzahl der Kopien als Marke, Hover oder Klick zeigt die große Karte. Ein Klick auf den
  Namen führt zu Scryfall. Bei Tags: Markierung „direkt“ vs. „über Kind-Tag“.
- **Übersicht (Deckaufbau):** Reiter rechts neben „Deck“ und „Sammlung ohne Deck“, rein im Browser aus
  den Daten des Decks berechnet. (1) **Suche im Deck:** Eingabe in der Scryfall-Syntax (Enter oder „Suchen“, Link zur Syntax-Hilfe).
  `GET /api/decks/{id}/search?q=` fragt `cards/search` bei Scryfall mit `(!"Name" or …) (Ausdruck)` ab,
  in Teilen unter 1000 Zeichen (`mtg_utils/deck_search.py`), und liefert die Namen der passenden Karten.
  Gesendet werden nur die Kartennamen des Decks und der Ausdruck (höchstens 300 Zeichen); Scryfall-Fehler
  (z. B. unbekanntes Stichwort) erscheinen im Wortlaut. Dazu Kartentyp-Knöpfe (Artefakt, Kreatur, Verzauberung,
  Instant, Sorcery, Planeswalker, Land, je mit Anzahl im Deck), die ohne Anfrage
  sofort filtern. Alle Filter gelten zugleich; ohne Filter erscheint nur ein Hinweis, mit Filter die Treffer
  als Kartenliste (Bilder oder Namen, Exportieren).
  (2) **Kategorien** nur mit Anzahl (Kopien); ein Klick klappt die
  Karten der Kategorie auf. Eine Kategorie sind Tags (Slugs,
  Kind-Tags zählen mit, direkt oder über Kind) und/oder ein Kartentyp (Wort in der Typzeile,
  bei doppelseitigen Karten jede Seite); eine Karte zählt in jeder passenden Kategorie, die Summen
  ergeben also nicht 100. Standard (`DEFAULT_CATEGORIES` in `web/config.py`): Länder, Ramp,
  Karten ziehen, Punktuelle Removal, Board Wipes, Schutz, Recursion, Tutoren.
  (3) **Kartentypen**, jede Karte genau einmal nach Hauptart (Land, Kreatur, Planeswalker,
  Schlacht, Instant, Sorcery, Artefakt, Verzauberung; bei doppelseitigen Karten die Vorderseite).
  (4) **Manakurve** 0 bis 7+ ohne Länder, mit Durchschnitt. Hinweis, wenn das Deck nicht 100 Karten hat.
  „Kategorien anpassen“ bearbeitet Name, Tags und Typ, ergänzt und löscht Zeilen
  oder stellt den Standard wieder her. Die Anpassung gilt **je Deck** und liegt im Deck auf
  dem Server (wie die Deck-Blacklist). 
- **Ladeanzeige:** Dauert das Laden der Sammlung (kein Zwischenspeicher), ersetzt eine deutliche
  Anzeige mit Fortschrittsbalken, Sekundenzähler und Hinweis die Ansicht (statt der alten Ansicht
  stehen zu lassen). Ein Wechsel auf „Deck“ ist währenddessen möglich; ein Fehler meldet sich in
  der Statuszeile und springt zurück auf „Deck“.
- **Land-Base-Reiter (ganz rechts):** Ganz oben Landanzahl und Manaquellen je Farbe, aufgeschlüsselt nach Art (Basics, Mehrfarbig, Utility; aus den Scryfall-Tags, siehe lands.md); eine Kategorie anklicken zeigt ihre Länder darunter (immer nur eine). Darunter die Dual-Land-Tabelle des Decks (Lücken je Familie und Farbpaar) und der Katalog nach Landfamilien mit Filtern (Farben, Familie, Format, Budget). Der Katalog geht auch ohne Deck (`#source=lands`). Siehe [lands.md](lands.md).
- **Sammlung ohne Deck:** Reiter „Tags / Sammlung durchsuchen / Deck-Analyse / EDHREC-Tipps / Deckbau / Treatments / Sideboard / Land-Base“; in „Tags“ schaltet „Im Deck / In Sammlung, nicht im Deck / Alle Karten des Tags“ die Quelle um. Dieselbe
  Tag-Ansicht (Akkordeon, Bilder, Blacklist) für die Karten, die du besitzt, aber
  nicht im Deck hast. Ein Haken „nur Farbidentität des Decks“ (Standard an) begrenzt auf spielbare
  Karten. Die Tag-Überschrift zeigt zusätzlich, wie viele Karten dieses Tags schon im Deck sind.
- **Export als Textliste:** Jedes Tag-Feld hat „Exportieren“, „Sammlung durchsuchen“ exportiert die
  gefilterten Karten. Ein Dialog zeigt `<Anzahl> <Name>` je Zeile, sortiert nach Name, zum
  Kopieren oder als `.txt`; das passt zum Import (Bulk Edit) eines Moxfield-Decks. Beim Deck
  gilt die Anzahl im Deck, bei „Sammlung ohne Deck“ immer `1` (Kandidaten zum Hinzufügen). Nur
  im Browser, keine Server-Route.
- **Moxfield-Link:** Jede Karte verlinkt auf die Suche in der eigenen Moxfield-Collection
  (`https://moxfield.com/collection?q=<Name>`, bei doppelseitigen Karten der Vorderseitenname):
  im Detaildialog, im Raster als „M“ beim Überfahren, in der Namensansicht als „↗ Moxfield“.
  Dort sieht man auch, in welchem Binder die Karte liegt (der CSV-Export enthält keine Binder).
  Nur ein Link, keine Daten von Moxfield; das Format ist nicht dokumentiert und kann sich ändern.
- **Kartensuche:** Suchfeld oben rechts. Es findet beim Tippen Karten des Decks und (sofern schon
  geladen) der Sammlung ohne Deck (ohne Rücksicht auf Groß-/Kleinschreibung und Akzente, höchstens
  8 Treffer) und bietet immer „Bei Scryfall suchen“ für beliebige Karten (Name darf ungenau sein,
  nur der Suchtext geht raus). Ein Treffer öffnet den Kartendialog mit **Tags** (direkt) und
  **Oberkategorien**; Blacklist-Tags stehen eingeklappt unter „Ausgeblendet“. Bei Karten aus Deck
  oder Sammlung öffnet ein Klick auf einen Tag ihn in der jeweiligen Ansicht; bei fremden Karten
  verlinken die Tags auf die Scryfall-Suche. Tastatur: Pfeile, Enter, Esc.
- **Karte → Tags:** Klick auf eine Karte öffnet denselben Dialog.
- Link je Tag auf die Scryfall-Suche (`search_uri`, farbbegrenzt auf die Farbidentität des Decks).
- Zustand steht in der URL (`#deck=<id>&open=direct:removal,inherited:ramp&view=names&source=overview`):
  Deck, geöffnete Tags, Ansicht und Reiter. So lässt sich ein Stand weitergeben.
- Tastaturbedienbar, Texte deutsch (wie die übrige App), Layout nutzbar auf dem Handy.

### EDHREC, Deckbau, Treatments, Sammlung durchsuchen
Diese Reiter stehen mit Routen und Oberfläche in [edhrec.md](edhrec.md), [deckbau.md](deckbau.md),
[treatments.md](treatments.md) und [browse.md](browse.md).

### Sideboard
- **Reiter „Sideboard“** (neben „Land-Base“): je Deck eine eigene Kartenliste für Karten, die mal im Deck waren oder noch hinein
  sollen. Quelle ist ein **Binder-Export als Moxfield-CSV** (dieselben Spalten wie die Collection; Edition und Nummer bestimmen
  das Bild und den Preis des Drucks). Import per „CSV wählen/ersetzen“ oder per **Drag-and-drop** auf die Ablagefläche
  „Als Sideboard“ (erscheint neben „Als Deck“ und „Als Sammlung“, nur mit gewähltem Deck). Ein neuer Import **ersetzt** die Liste
  des gewählten Decks (nach Rückfrage, wenn sie nicht leer ist); „Leeren“ löscht sie.
- Die Ansicht ist die Tag-Ansicht des Decks (Tags, Akkordeon, Bilder, Export, Preise). Das Sideboard zählt **nicht** in die
  Statistiken des Decks (Kurve, Kategorien, Mana, Land-Base). Die Kopfzeile nennt, wie viele Karten auch im Deck stehen.

### KI-Chat
Der KI-Chat (Panel rechts in jedem Reiter, Routen unter `/api/chat`) steht vollständig in
[ai_chat.md](ai_chat.md).

## 6. Module
    mtg_utils/web/
      config.py   Grenzen, Standard-Host und -Port, Datenordner
      api.py      Deck-Auswertung zu JSON (ohne HTTP, ohne Netzwerk)
      store.py    Speicher: Decks und Blacklist als JSON-Dateien
      app.py      Routen: (Methode, Pfad, Inhalt) -> (Status, JSON), ohne HTTP
      own_prints.py  eigener Druck je Karte, für alle Ansichten
      browse.py   „Meine Sammlung“ und „Alle Karten eines Tags“: Drucke und Karten, Preise, Tags
      chat_context.py  Deck-Kontext für den KI-Chat
      (im Paketstamm: edhrec.py: EDHREC-Seiten, Parser, dauerhafter Speicher; precons.py: Precon-Listen von MTGJSON;
       sets.py: Sets und Drucke bei Scryfall mit Zwischenspeicher; treatments.py: Treatments eines Drucks;
       franchises.py: SLD-Franchises von Hand; lands.py: Landfamilien und Katalog aus dem Kartenindex)
      lookup.py   Kartenabfrage mit Zwischenspeicher im Speicher
      source.py   Sammlung: neuester Moxfield-Export, mit Zwischenspeicher je Dateiänderung; Cardmarket-Preisliste
      server.py   HTTP-Schicht (`http.server`), Größenlimit, statische Dateien
      static/     index.html, app.js, browse.js (Meine Sammlung, Tag-Ansicht), lands.js (Land-Base), deckbuild.js (Deckbau), chat.js (KI-Chat), style.css
- `api.py` ruft `deck/count.py`, `tags` und `cards` auf und ändert diese nicht, außer dass
  `cards.py` zusätzlich Bild-URIs, Manakosten, Mana-Wert und EDHREC-Rang liefert (Rückseite über
  `card_faces`) und `fetch_named` (eine Karte per unscharfem Namen) bekommt. Bestehende Aufrufer
  und Tests bleiben unverändert.
- `cli.py` bekommt den Unterbefehl `serve`; `scryfall.py` die URL für die Namenssuche.
- `pyproject.toml`: `mtg_utils.web` in `packages`, `static/*` als Paketdaten.

## 7. Tests
`tests/test_web.py`, offline mit den vorhandenen Fixtures und einem gefälschten
Karten-Abfrager:
- `store.py`: Anlegen, Ändern, Löschen, Neustart, ungültige IDs (Pfade), Blacklist.
- `app.py`: Deck-Lebenszyklus, fehlerhaftes Deck wird nicht gespeichert, Auswertungsfehler
  beim Öffnen, Blacklist-Grenzen, Routen und Methoden.
- `tests/test_browse.py` (Sammlung und Tag-Ansicht), `tests/test_precons.py`, `tests/test_treatments.py`
  (Sets, Treatments, Franchises, Fortschritt).
- `tests/test_own_prints.py`: eigener Druck (Auswahl, Rückfälle, alle Routen).
- `tests/test_deckbau.py`: Deckbau (siehe [deckbau.md](deckbau.md)).
- `tests/test_lands.py`: Klassifikation der Landfamilien, Katalog, Manaquellen (Fetchlands und Farbidentität), Route `/api/lands`.
- `lookup.py`: Zwischenspeicher im Speicher und auf der Festplatte (Neustart, Ablauf, `refresh`,
  beschädigte Datei, Fortschritt bei Fehlern).
- `api.py` (Sammlung): Deck abziehen, Basic Lands, Farbidentität, leeres Ergebnis; `source.py`: neueste Datei, fehlende Sammlung.
- `app.py` (Kategorien): Standard, Anpassen, Zurücksetzen, ungültige Werte; (Karte): Route,
  Zwischenspeicher, Fehler; `cards.fetch_named`; `api.card_info`.
- `api.py`: Antwortform, Zählung (Kopien, direkt/Oberkategorien), Textliste und CSV, Farbüberschreibung,
  doppelseitige Karten, Karten ohne Bild, unbekannte und untaggte Karten, Grenzen; Druck im Deck
  (`deck_printings` für Textliste und CSV, Bilder des Drucks, Rückfall ohne Treffer und bei Fehlern).
- `server.py`: echter Server auf freiem Port im Test: Deck-Roundtrip, Fehlerfälle (kaputtes
  JSON, zu groß, unbekannte Route `404`, falsche Methode `405`).
- Statische Dateien werden ausgeliefert, Pfade mit `..` werden abgelehnt.
Die Oberfläche selbst wird manuell abgenommen (Windows und macOS, Chrome und Firefox).

## 8. Nicht im Umfang
Konten und Mehrbenutzerbetrieb, Teilen per Kurzlink, Bild-Proxy oder -Cache,
Rollen/Whitelist,
Filter nach Moxfield-Bindern (der CSV-Export enthält sie nicht), Rate-Limit und HTTPS im Programm selbst.

## 9. Offene Punkte
- Transportschicht: `http.server` genügt lokal. Fürs Homelab prüfen, ob es reicht; sonst
  FastAPI + Uvicorn als Extra `web`.
- Kartenabfragen
  (Vorwärmen der Sammlung beim Start), falls die erste Abfrage nach einem Neustart stört.
- Bilder der Drucke im Deck: Für Karten mit Druckangabe bleibt der Standarddruck nicht stehen (siehe „Druck im
  Deck“ oben). Offen ist nur: Dieselbe Karte in mehreren Drucken im Deck zeigt heute eine Kachel mit dem ersten
  Druck (eine Kachel mit Zähler oder je Druck eine Kachel?; `Collection` zählt pro Name).
