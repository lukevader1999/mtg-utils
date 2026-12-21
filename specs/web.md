# Spezifikation: `serve` – Web-Oberfläche für die Deck-Tag-Auswertung

Stand: umgesetzt (Abgleich mit dem Code am 21.12.2026). Baut auf [tags.md](tags.md) auf.
Gemeinsame Regeln stehen in [SPEC.md](../SPEC.md).

## 1. Ziel
Eine lokale Web-App, in der man ein Deck lädt und die Funktions-Tags interaktiv durchsucht:
Tag anklicken, die Karten dieses Tags klappen mit Kartenbildern auf, nochmal klicken, sie
klappen zu. Dazu kommen eine Übersicht zum Deckbauen (Kategorien mit Ampel, Typen, Manakurve),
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
  (ausgeblendete Treatments); dazu die dauerhaften Ordner `edhrec/` und `precons/` (siehe unten). Dadurch sind die Daten
  in jedem Browser und auf jedem Gerät gleich, das auf den Server zugreift.
- **Kein Konto, kein Mehrbenutzerbetrieb.** Wer den Server erreicht, sieht und ändert alles.
  Für den öffentlichen Betrieb wäre getrennter Speicher je Nutzer nötig; das ist bewusst nicht
  gebaut. Bis dahin läuft die App nur lokal oder im Homelab (nicht ins offene Netz stellen).
- **Gespeichert werden nur Eingaben** (Decktext, Name, Blacklists, Kategorien), keine Auswertung. Die Auswertung wird bei jedem Öffnen neu berechnet
  (Tag-Daten sind dann aktuell). Abgefragte Karten stehen im Speicher **und** in
  `.cache/web_cards.json` (je Karte 24 Stunden gültig, wie die Tag-Daten); nach einem Neustart
  werden sie von dort gelesen. Eine beschädigte oder veraltete Datei wird still ignoriert und neu
  aufgebaut; gespeichert wird nach jeder Abfrage, auch bei einem Fehler mittendrin. Ein fehlerhaftes Deck wird nicht gespeichert;
  schlägt nur die Auswertung eines gespeicherten Decks fehl (Scryfall nicht erreichbar), bleibt
  der Text les- und bearbeitbar.
- **EDHREC-Daten bleiben erhalten.** EDHREC hat keine dokumentierte Schnittstelle (die Seiten
  `json.edhrec.com/pages/commanders/<slug>.json` können sich ändern oder wegfallen). Darum liegen die
  Rohdaten je Commander dauerhaft in `data/web/edhrec/<slug>.json` (nicht im löschbaren `.cache/`)
  und werden **nie automatisch gelöscht**. Nach 7 Tagen wird neu geladen; schlägt das fehl (EDHREC
  nicht erreichbar, Commander unbekannt oder verändertes Datenformat), gelten die gespeicherten
  Daten unbegrenzt weiter und die Antwort meldet `stale` mit dem Grund. Nur gültig geparste Daten
  werden gespeichert. Eine Anfrage je Commander, mit eigenem User-Agent.
- **Keine Pfade vom Client.** IDs sind 12 Hex-Zeichen und werden geprüft; der Server liest
  und schreibt nur im Datenordner.
- **Grenzen:** maximal 1 MB Anfrage, 500 Karten je Deck, Namen bis 100 Zeichen, bis 500
  Blacklist-Einträge, bis 30 Kategorien je Deck. Werte in `web/config.py`.
- **Scryfall-Rücksicht.** Nur Kartennamen und der Suchtext der Kartensuche gehen raus, mit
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
| `POST /api/decks` | `{name?, text}` → speichert und wertet aus; Antwort `{id, name, updated, blacklist, text, data}` |
| `GET /api/decks/<id>` | wie oben, `data` frisch berechnet; bei Auswertungsfehler `data: null` und `error` |
| `PUT /api/decks/<id>` | beliebig `{name, text, commander, blacklist, categories}` (`categories: null` = Standard, `commander: null` löscht); mit `text` wird neu ausgewertet (`data` in der Antwort) |
| `DELETE /api/decks/<id>` | löscht |
| `GET /api/decks/<id>/collection[?all=1]` | Karten der Sammlung, die nicht im Deck stehen, im Format von `data` plus `source` (Dateiname) und `restricted` |
| `GET /api/decks/<id>/edhrec[?refresh=1]` | EDHREC-Karten des Commanders des Decks im Format von `data` (je Karte zusätzlich `group`, `lift`, `synergy`, `inclusion`, `num_decks`, `in_deck`, `owned`, `price` = kleinster Cardmarket-Trend aller Drucke, `null` ohne Preis), plus `commander`, `slug`, `fetched`, `stale`, `error`, `decks`, `owned_known`; ohne Commander `400` |
| `GET /api/collection` | `{source, cards}`: aktuelle Sammlung (Dateiname, Anzahl Karten); ohne Sammlung `400` |
| `PUT /api/collection` | `{text}`: Moxfield-CSV (bis 20 MB) prüfen und als `data/moxfield-<Zeitstempel>.csv` ablegen; sie ist ab dann die aktuelle Sammlung (auch bei `--collection`). Antwort wie `GET`; ungültige CSV: `400` |
| `GET /api/collection/cards` | Alle Drucke der Sammlung mit Preis und Tags („Meine Sammlung“, siehe unten); ohne Sammlung `400` |
| `GET /api/tags/<slug>/cards` | Alle Karten eines Tags samt Kind-Tags (siehe „Alle Karten eines Tags“); unbekannter Tag `400` |
| `GET /api/sets[?refresh=1]` | `{sets: [{code, name, released, type, count}]}`: alle Papier-Sets (ohne digitale, Token, Memorabilia), neueste zuerst; Zwischenspeicher 24 h |
| `GET /api/sets/<code>/progress[?q=<filter>]` | `{progress, now}`: Fortschritt eines laufenden Ladens der Drucke (für die Ladeanzeige) |
| `GET /api/franchises` | `{set, franchises: [{key, name, count, query, note}]}`: SLD-Franchises mit fertigem Scryfall-Filter |
| `GET /api/sets/<code>/treatments[?owned=1][&refresh=1][&q=<filter>]` | Alle Drucke des Sets (jede Variante einzeln) im Format von `data` (`cards`, je Karte `copies` = 1) mit `number`, `rarity`, `treatments` (Schlüssel), `finishes`, `price`, `price_foil`, `cardmarket_uri`; dazu `set {code, name, released}`, `treatments [{key, label, count}]`, `price_date`, `fetched`, `owned_known`, `query` (der verwendete Zusatzfilter). Mit `owned=1` hat jede Karte `owned {print, any}`: Anzahl genau dieses Drucks (Edition + Collector Number) und der Karte in irgendeinem Druck. Ungültiger Code `400`, Set ohne Karten `404` |
| `GET /api/treatments/blacklist`, `PUT` | `{keys: [...]}`: in der Treatments-Tabelle ausgeblendete Treatments (Schlüssel, für alle Sets); `PUT` mit `{keys}` ersetzt die Liste; gespeichert in `treatment_blacklist.json` |
| `GET /api/lands[?deck=<id>]` | Reiter „Land-Base“ (Details in [lands.md](lands.md)): `cards` (Katalog aller Landfamilien, je Karte einmal, mit `family`, `colors`, `legal` (Formate oder `null`), `price`, `cardmarket_uri`), `families`, `formats`, `legality_known`, `prices_known`; mit `deck` zusätzlich `deck {colors, colors_source, lands, sources, cards, lands_all}` (Farben des Commanders, sonst der Deck-Karten; Landanzahl, Manaquellen je Farbe, Länder des Decks mit Kategorie; `lands_all` je Land zusätzlich `fixing`, `utility`, `fetch` (Scryfall-Tags, siehe lands.md), `price` (Cardmarket-Trend, bei genanntem Druck dessen Preis) und `foil`). Unbekanntes Deck `404`, Index noch nicht gebaut `400` |
| `GET /api/decks/{id}/sideboard` | Sideboard des Decks: `{count, data}` (`data` im Format von `data` des Decks, mit Tags und Preisen; `null` ohne Sideboard). Gespeichert ist die Liste als Feld `sideboard` (Text) im Deck; `PUT /api/decks/{id}` mit `sideboard` ersetzt sie (`null` oder leer löscht), ungültig `400` (keine Karten, mehr als 500, quoted CSV ohne Spalten Count/Name). Deck-Antworten nennen `sideboard` als Kartenanzahl |
| `GET /api/chat` | KI-Chat-Status: `installed` (Codex-CLI gefunden), `logged_in`, `login {state: idle/pending/done/error, url, code, error}` |
| `POST /api/chat` | `{deck, messages: [{role: user/assistant, text}], view?, collection?}` (zuletzt der Nutzer, höchstens 40 Nachrichten à 8000 Zeichen) → `{answer}`. Der Server baut den Deck-Kontext selbst; `collection: true` hängt die Sammlungskarten in der Farbidentität an (höchstens 300). Antwort kommt erst am Ende (Codex streamt nicht), Zeitlimit 300 s. Fehler `400` (auch nicht angemeldet/Codex fehlt), Deck unbekannt `404` |
| `POST /api/chat/login` / `DELETE /api/chat/login` | Anmeldung starten (`codex login --device-auth`; Antwort mit `url` und `code`, sobald Codex sie nennt) / abbrechen. Der Browser fragt `GET /api/chat` alle 2,5 s ab, bis `logged_in` |
| `POST /api/chat/logout` | `codex logout`, Antwort wie `GET /api/chat` |
| `GET /api/card?name=<text>` | Eine beliebige Karte nach (unscharfem) Namen bei Scryfall (`cards/named?fuzzy=`), im Kartenformat von `data` ohne `id`/`copies`, plus `direct` und `inherited` (Tags `{slug, label}`); Treffer werden zwischengespeichert; unbekannt oder mehrdeutig: `400` |
| `GET /api/blacklist` | `{patterns, default, customized}` |
| `PUT /api/blacklist` | `{patterns: [...]}` setzt die Liste, `null` stellt den Standard wieder her |

- Antworten für Decks enthalten `categories` (die wirksame Liste) und `customized` (`true`, wenn
  das Deck eigene Kategorien hat). Kategorie: `{name, tags: [Slug], type, min, max}` mit
  `min`/`max` ganzzahlig 0–200 oder `null`; Pflicht sind ein Name und mindestens ein Tag oder
  ein Typ, `min` ≤ `max`, höchstens 30 Kategorien. Ungültiges: `400`, nichts wird gespeichert.
- **Precon:** Nennt die EDHREC-Seite des Commanders einen Precon (`card.precon`), lädt
  `precons.py` dessen Karten von MTGJSON (`DeckList.json`, Typ „Commander Deck“, Name ohne
  führendes „The“ verglichen; dann `decks/<Datei>.json`, Commander und Mainboard) und speichert die
  Namen dauerhaft in `data/web/precons/`. Die Antwort enthält `precon` (Name oder `null`),
  `precon_error` und je Karte `in_precon`. Der Haken „Precon-Karten ausblenden“ erscheint nur mit
  `precon`; der Browser merkt ihn sich. Ist MTGJSON nicht erreichbar, bleiben die Empfehlungen nutzbar.
- **EDHREC:** Neben dem Stand verlinkt „Bei EDHREC ansehen“ die Commander-Seite
  (`https://edhrec.com/commanders/<slug>`, neuer Tab). Der Commander wird je Deck immer vom Nutzer gewählt (`commander`, Freitext bis 100
  Zeichen, wird nicht automatisch erkannt). Slug: Vorderseitenname, ohne Akzente und Apostroph,
  Kleinbuchstaben, Bindestriche (`Saruman, the White Hand` → `saruman-the-white-hand`). Die
  Typlisten von EDHREC (Kreaturen, Instants, Sorceries, Artefakte, Verzauberungen, Planeswalker,
  Schlachten, Länder) werden zusammengeführt (Nutz- und Mana-Artefakte, Nutz- und normale Länder).
  Je Typliste liefert EDHREC nur etwa die 50 beliebtesten Karten (nach Verbreitung). Karten mit
  hohem Lift stehen oft **nur** in den Sammellisten (neue, Top-, High-Lift-Karten); diese werden
  ebenfalls übernommen, ihre Gruppe wird aus der Scryfall-Typzeile abgeleitet (Land, Kreatur,
  Planeswalker, Schlacht, Instant, Sorcery, Artefakt, Verzauberung). Bei Dubletten gewinnt die
  Typliste. Karten ohne Scryfall-Treffer entfallen.
  `inclusion` = `num_decks` / `potential_decks`; `owned` ist die Anzahl in der Sammlung (`null`,
  wenn keine Sammlung gefunden wurde).
- Eingabe `text`: Moxfield-CSV (Kopfzeile `Count,Name`, Proxys zählen mit) oder Textliste
  (`1 Sol Ring`, `2x Wrath (C21) 263`, `Plains`; `//` und `#` sind Kommentare).
- **Druck im Deck:** Nennt das Deck einen Druck (Textzeile `(SET) Nummer`, CSV-Spalten `Edition` und
  `Collector Number`), zeigen `images` und `images_back` dieser Karte den Druck, nicht den Standarddruck
  (`api.deck_printings`, `api.printing_cards`). Die Drucke kommen über `browse.PrintLookup` (Set + Sammlernummer,
  Kartenindex, sonst Scryfall, mit Zwischenspeicher). Steht dieselbe Karte in mehreren Drucken im Deck, gilt der
  erste. Karten ohne Druckangabe, unbekannte Drucke und ein Fehler beim Abruf lassen den Standarddruck stehen.
  Der Preis (`price`) ist dann der Cardmarket-Trend **genau dieses Drucks** (über seine `cardmarket_id`), bei Foil
  (CSV-Spalte `Foil` = `foil`/`etched`, Textliste `*F*`/`*E*`) der Foil-Trend; die Karte trägt dann `foil: true`. Foil-Karten tragen im Browser einen dezenten, stehenden Glanz (CSS-Regenbogenstreifen über Bild, Hover-Vorschau und Detailansicht).
  Hat der Druck dort keinen Preis, ist `price` `null`; ohne Druckangabe oder ohne `cardmarket_id` bleibt es der
  kleinste Trend aller Drucke. Tags und Zählung hängen weiter an Name und `oracle_id`. Das gilt für `data` (Tags, Übersicht, Deck-Ansicht)
  und für `lands_all` der Land-Base (`api.lands_of_deck`); Rückgabe sonst unverändert.
- Blacklist-Einträge sind Tag-Slugs oder Muster mit `*` und `?`; gespeichert wird getrimmt,
  ohne Leerzeilen und Dubletten.
- `data`, so gebaut, dass der Browser **ohne weitere Anfragen** filtern kann:

      {
        "total": 94, "tagged": 88, "colors": "RG",
        "cards": [ { "id": 0, "name": "...", "copies": 1, "scryfall_uri": "...",
                     "type_line": "...", "mana_cost": "...", "cmc": 3.0, "edhrec_rank": 1234 | null,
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
  Die Auswertung ist die gleiche wie beim Deck (`assemble`). Alle Namen gehen dafür an
  Scryfall; die erste Abfrage ohne Zwischenspeicher dauert bei großen Sammlungen (ca. 1400 Karten:
  rund 50 s, wegen Scryfalls Abständen), danach, auch nach einem Neustart, unter 1 s.
  Ohne Sammlung: Fehler 400 mit Hinweis.
- **Sammlung aktualisieren:** In der Kopfzeile öffnet „Collection bei Moxfield“ die Moxfield-Collection
  (`https://moxfield.com/collection`, neuer Tab); dort per Export die CSV laden. „Sammlung hochladen“
  (oder die Datei auf „Als Sammlung“ ziehen) schickt sie an `PUT /api/collection`; Sammlung und EDHREC-Besitzstatus werden danach neu geladen.
  Gespeichert wird als neue Datei mit Zeitstempel im Ordner `data/` (in `.gitignore`); ältere Exporte
  bleiben unverändert liegen und werden nie gelöscht. Da immer die neueste CSV zählt, gilt die
  hochgeladene danach; eine mit `--collection` gesetzte Datei wird für die laufende Sitzung ersetzt.
  Geprüft wird wie beim Lesen (Spalten `Count`, `Name`, mindestens eine Karte), sonst wird nichts gespeichert.
- **Kartenmarke (EDHREC):** Unten links steht die Kennzahl der Sortierung (Lift oder Synergie),
  dahinter die Verbreitung und der Cardmarket-Preis (Trend, falls bekannt); bei Sortierung nach
  Verbreitung nur diese und der Preis, bei Sortierung nach Preis Preis und Verbreitung. Karten ohne Preis stehen
  bei der Preis-Sortierung am Ende.
- **Sortierrichtung:** Neben jeder Sortierung (Tag-Ansicht, EDHREC, Treatments) kehrt ein
  Pfeilknopf die Richtung um; eine andere Sortierung setzt auf deren Standard zurück. Karten ohne
  Preis bzw. EDHREC-Rang stehen immer am Ende.
- **Meine Sammlung:** `GET /api/collection/cards` liefert je Druck und Ausführung der neuesten CSV
  (ohne Proxys) eine Karte mit `set`, `set_name`, `number`, `released`, `rarity`, `colors`,
  `color_identity`, `oracle_text`, `finish`, `languages`, `copies`, `modified`, `paid` (mittlerer
  Kaufpreis) und `price` (Cardmarket-Trend der Ausführung), dazu `tags`, `unknown`, `price_date`,
  `source`. Die Druckdaten kommen von Scryfall `cards/collection` (Set und Nummer), 7 Tage in
  `.cache/web_prints.json`; unbekannte Drucke werden über den Namen gefunden. Filtern und Sortieren
  passiert im Browser; je 200 Karten, „Mehr anzeigen“ lädt weitere. Karten ohne Wert für die
  Sortierung stehen am Ende. „Exportieren“ fasst Drucke einer Karte zusammen.
- **Alle Karten eines Tags:** `GET /api/tags/<slug>/cards` liefert alle Karten mit dem Tag oder
  einem seiner Nachfahren (laut Tag-Datei) mit den Feldern von „Meine Sammlung“ (Druck: den von
  Scryfall gewählten), dazu `direct` (direkt getaggt), `owned` (Anzahl in der Sammlung, `null` ohne
  Sammlung) und `price` (kleinster Cardmarket-Trend aller Produkte des Namens laut Katalog), sowie
  `tag` `{slug, label, search_uri}`, `tags`, `missing` (von Scryfall nicht gelieferte Karten),
  `owned_known`, `price_date`. Unbekannter Tag: `400`. Die Karten kommen von Scryfall
  `cards/collection` nach `oracle_id`, 7 Tage in `.cache/web_oracles.json`. In der Oberfläche
  (`source=tag&tag=<slug>`) teilen sich die Ansicht und „Meine Sammlung“ Filter und Sortierungen;
  jede Ansicht hat aber ihren eigenen Zustand. Einstiege: „Alle Karten“ im Kopf eines Tags, „↗ alle“
  in der Tag-Liste, Tag-Chips im Kartendialog (außer in Deck- und Sammlungsansicht, dort öffnen sie
  den Tag links). Die Farben sind mit der Farbidentität des Decks vorbelegt, Standardsortierung ist
  der EDHREC-Rang. Die Auswertung (Typen, Manakurve ohne Länder) bezieht sich auf die gefilterten
  Karten; ein Klick filtert darauf.
- **Dateien hineinziehen:** Zieht man eine Datei auf die Seite, erscheinen zwei Ablageflächen:
  „Als Deck“ füllt das Deck-Formular (Name aus dem Dateinamen), „Als Sammlung“ lädt die CSV wie
  „Sammlung hochladen“ hoch. Ist ein Dialog offen, wird die Datei ignoriert.
- `GET /` und `GET /static/...` liefern die Oberfläche aus `mtg_utils/web/static/`.

## 5. Oberfläche
Eine Seite, Vanilla-JS, ohne Framework und ohne Node. Zwei Spalten.

- **Decks:** Auswahlliste im Kopf, „Neues Deck“, „Bearbeiten“ (Name und Text), „Löschen“.
  Ohne Angabe in der URL öffnet sich das zuletzt geänderte Deck. Neues Deck: Name, Textfeld,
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
- **Kartenansicht:** Sortierung nach Name, Manawert oder EDHREC-Rang (Karten ohne Rang am Ende). Umschalter „Bilder / Namen“. Bilder als Raster mit `loading="lazy"`,
  Anzahl der Kopien als Marke, Hover oder Klick zeigt die große Karte. Ein Klick auf den
  Namen führt zu Scryfall. Bei Tags: Markierung „direkt“ vs. „über Kind-Tag“.
- **Filter über Tags hinweg:** Mehrere geöffnete Tags können als Schnitt (UND) oder
  Vereinigung (ODER) angezeigt werden. Das ist die Antwort auf Fragen wie „Karten, die
  Removal **und** Ramp sind“.
- **Übersicht (Deckaufbau):** Reiter rechts neben „Deck“ und „Sammlung ohne Deck“, rein im Browser aus
  den Daten des Decks berechnet. (1) **Suche im Deck:** Eingabe in der Scryfall-Syntax (Enter oder „Suchen“, Link zur Syntax-Hilfe).
  `GET /api/decks/{id}/search?q=` fragt `cards/search` bei Scryfall mit `(!"Name" or …) (Ausdruck)` ab,
  in Teilen unter 1000 Zeichen (`mtg_utils/deck_search.py`), und liefert die Namen der passenden Karten.
  Gesendet werden nur die Kartennamen des Decks und der Ausdruck (höchstens 300 Zeichen); Scryfall-Fehler
  (z. B. unbekanntes Stichwort) erscheinen im Wortlaut. Dazu Kartentyp-Knöpfe (Artefakt, Kreatur, Verzauberung,
  Instant, Sorcery, Planeswalker, Land, je mit Anzahl im Deck), die ohne Anfrage
  sofort filtern. Alle Filter gelten zugleich; ohne Filter erscheint nur ein Hinweis, mit Filter die Treffer
  als Kartenliste (Bilder oder Namen, Exportieren).
  (2) **Kategorien** nur mit Anzahl (Kopien), ohne Balken, Zielbereich und Ampel; ein Klick klappt die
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
- **EDHREC-Reiter (ganz rechts):** Oben Commander-Feld (Namen aus dem Deck als Vorschlag,
  Legendäre zuerst) mit „Laden“ (speichert die Wahl im Deck) und „Neu von EDHREC laden“. Darunter
  die Karten je Typ (Kreaturen bis Länder), **absteigend nach Lift** (alternativ Synergie oder
  Verbreitung), mit Lift und Verbreitung als Marke und dem Status „Im Deck“ / „Besitz ×n“. Filter:
  alle, nicht im Deck, in Sammlung aber nicht im Deck, weder im Deck noch in der Sammlung, im Deck.
  Der Haken „nach Typ gruppieren“ (Standard an, im Browser gemerkt) schaltet auf eine einzige Liste
  „Alle Karten“ um, ebenfalls nach der gewählten Sortierung. Bilder oder Namen, Exportieren je Gruppe, Kartendialog (Tags verlinken dort zu Scryfall). Hinweis
  mit Datum, wenn EDHREC nicht antwortet und gespeicherte Daten gelten. Nur dieser Reiter, der
  Lift ist (noch) nicht in den anderen Ansichten verfügbar.
- **Treatments-Reiter:** Set wählen (Code oder Name, Vorschlagsliste aus `/api/sets`, die letzte Wahl
  merkt sich der Browser) und „Laden“. Optional steht daneben ein Scryfall-Filter (z. B. `cn>=2291 cn<=2301` für einen Secret-Lair-Drop in `sld`, `flavor:avatar`); er geht als `?q=` an `/api/sets/{code}/treatments`, wird mit `e:{code} game:paper` verknüpft und getrennt zwischengespeichert. Für `sld` gibt es eine Franchise-Auswahl (`GET /api/franchises`, Daten in `mtg_utils/franchises.py`: je Franchise Nummernbereiche des Drops plus Bonus-Karten, von Hand gepflegt; Anfang: Avatar, Garfield, Dune); sie setzt Set `sld` und den daraus erzeugten Filter. Eine Tabelle zeigt je Treatment (Showcase, Extended Art,
  Borderless, Full Art, Inverted, Etched, Surge Foil, Serialized …) Anzahl, günstigste und teuerste
  Karte und die Summe der Trendpreise; ein Klick klappt die Karten des Treatments mit Bildern auf
  (mehrere gleichzeitig, „Alle Drucke“ zeigt das ganze Set). Ein Druck kann mehrere Treatments haben und steht dann in
  jedem. Treatments entstehen aus `frame_effects`, `border_color`, `full_art`, `textless`, `finishes` und
  `promo_types` (Zuordnung und Namen in `treatments.py`; unbekannte `promo_types` erscheinen mit ihrem
  Namen, `boosterfun` zählt nicht). Preise sind Cardmarket-Preise (Price Guide, Verknüpfung über die
  `cardmarket_id` des Drucks bei Scryfall, nicht über den Namen, damit jede Variante ihren eigenen Preis
  hat): Trend und niedrigster Preis; bei Drucken, die es nur als Foil gibt, der Foil-Preis (Markierung „F“),
  sonst zusätzlich der Foil-Preis im Detail. Preise <= 0 gelten als fehlend. Der Umschalter „Preis“ (Standard / nur Non-Foil / nur Foil / beide) bestimmt, welche Ausführung Karte, Sortierung und Summen zeigen; Karten ohne diese Ausführung zeigen „kein Foil“ bzw. „kein Non-Foil“ und zählen nicht in die Summe. Bei „beide“ steht an der Karte „Non-Foil · F Foil“, die Tabelle hat die Spalten Günstigste/Teuerste/Summe je Ausführung, sortiert wird nach dem Standardpreis. Filter: Seltenheit, Sortierung
  (Preis, Nummer, Name). **Besitz abgleichen** (Haken, standardmäßig aus) lädt die Sammlung dazu: jede Karte
  zeigt „Besitz ×n“ (genau dieser Druck) oder „Andere Version ×n“; Filter „fehlt (dieser Druck)“,
  „fehlt (in jedem Druck)“, „vorhanden“. Der Abgleich nutzt Edition und Collector Number der Moxfield-CSV
  (führende Nullen egal) und braucht keine Scryfall-Abfragen. „Exportieren“ nennt jede Karte einmal (`1 Name`),
  z. B. für Cardmarket-Wants. Die Drucke eines Sets liegen 24 Stunden in `.cache/sets/`. Beim Laden zeigt ein Balken den Fortschritt (geladene von erwarteten Drucken, vergangene und geschätzte Restzeit); der Browser fragt dazu alle 0,5 s `GET /api/sets/{code}/progress[?q=…]` ab. Jedes geöffnete Treatment hat ein „×“ zum Schließen. Je Zeile blendet „⊘“ (beim Überfahren) das Treatment in der Tabelle aus (Anzeige-Blacklist für alle Sets, auf dem Server gespeichert); unter der Tabelle stellt „Ausgeblendet (n)“ es wieder her. Die Karten bleiben in „Alle Drucke“. Der Reiter braucht
  wie alle ein geladenes Deck. An Scryfall geht nur der Set-Code.
- **Land-Base-Reiter (ganz rechts):** Ganz oben Landanzahl und Manaquellen je Farbe, aufgeschlüsselt nach Art (Basics, Mehrfarbig, Utility; aus den Scryfall-Tags, siehe lands.md); eine Kategorie anklicken zeigt ihre Länder darunter (immer nur eine). Darunter die Dual-Land-Tabelle des Decks (Lücken je Familie und Farbpaar) und der Katalog nach Landfamilien mit Filtern (Farben, Familie, Format, Budget). Der Katalog geht auch ohne Deck (`#source=lands`). Siehe [lands.md](lands.md).
- **Sammlung ohne Deck:** Umschalter „Deck / Meine Sammlung / Sammlung ohne Deck / Übersicht / EDHREC / Treatments / Land-Base“ (dazu der Reiter „Tag“, sobald ein Tag mit „Alle Karten“ geöffnet wurde) über der Ansicht. Dieselbe
  Tag-Ansicht (Akkordeon, Bilder, Blacklist, UND/ODER) für die Karten, die du besitzt, aber
  nicht im Deck hast. Ein Haken „nur Farbidentität des Decks“ (Standard an) begrenzt auf spielbare
  Karten. Die Tag-Überschrift zeigt zusätzlich, wie viele Karten dieses Tags schon im Deck sind.
- **Export als Textliste:** Jedes Tag-Feld hat „Exportieren“, die Leiste „Alle exportieren“ (alle
  Karten der Ansicht). Ein Dialog zeigt `<Anzahl> <Name>` je Zeile, sortiert nach Name, zum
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
- Zustand steht in der URL (`#deck=<id>&open=direct:removal,inherited:ramp&view=names&mode=and&source=overview`):
  Deck, geöffnete Tags, Ansicht, Kombination und Reiter. So lässt sich ein Stand weitergeben.
- Tastaturbedienbar, Texte deutsch (wie die übrige App), Layout nutzbar auf dem Handy.

### Sideboard
- **Reiter „Sideboard“** (neben „Land-Base“): je Deck eine eigene Kartenliste für Karten, die mal im Deck waren oder noch hinein
  sollen. Quelle ist ein **Binder-Export als Moxfield-CSV** (dieselben Spalten wie die Collection; Edition und Nummer bestimmen
  das Bild und den Preis des Drucks). Import per „CSV wählen/ersetzen“ oder per **Drag-and-drop** auf die Ablagefläche
  „Als Sideboard“ (erscheint neben „Als Deck“ und „Als Sammlung“, nur mit gewähltem Deck). Ein neuer Import **ersetzt** die Liste
  des gewählten Decks; „Leeren“ löscht sie.
- Die Ansicht ist die Tag-Ansicht des Decks (Tags, Akkordeon, Bilder, Export, Preise). Das Sideboard zählt **nicht** in die
  Statistiken des Decks (Kurve, Kategorien, Mana, Land-Base). Die Kopfzeile nennt, wie viele Karten auch im Deck stehen.
- Im KI-Chat gibt es die Checkbox „Sideboard“ (nur wenn das Deck eins hat, Standard an): die Liste geht mit demselben Format
  wie das Deck in den Kontext, Karten, die auch im Deck stehen, sind mit „[auch im Deck]“ markiert.

### KI-Chat (Codex)
- **Panel rechts**, in jedem Reiter, per „KI-Chat“ im Kopf ein-/ausgeblendet (Zustand im Browser). Verlauf je Deck im
  `localStorage` (letzte 40 Nachrichten), „Neu“ löscht ihn. Auf dem Handy füllt das Panel die Breite.
- **Kartennamen anklickbar:** Die KI schreibt Karten als `[[Name]]` (Anweisung im Systemprompt). Die Oberfläche macht daraus einen
  Knopf mit Hover-Vorschau: blau = Karte im Deck, gelb = im Sideboard, grün = in der geladenen Sammlung, grau gestrichelt = sonst.
  Ein Klick öffnet den Kartendialog dort, wo die Karte liegt (Deck, Sideboard, Sammlung; die Tags im Dialog öffnen dann diese
  Ansicht), sonst per Scryfall-Suche nach dem Namen. Erkannt wird auch die Vorderseite doppelseitiger Karten; Akzente und
  Groß-/Kleinschreibung zählen nicht. Das Sideboard wird dafür still nachgeladen.
- **Kontext** (`web/chat_context.py`, bei jeder Frage neu): Deckname, Commander (Regeltext), Farben, Wert, Manakurve,
  Kategorien mit Anzahl, jede Karte mit Anzahl, Manakosten, Typ, Preis, Scryfall-Tags (ohne Blacklist) und Regeltext, dazu der
  aktuelle Reiter (geöffnete Tags, Tag-Ansicht, Suche der Deck-Analyse). Optional „Sammlung“: Karten der Sammlung in der
  Farbidentität außerhalb des Decks (Namen und Typ, nach EDHREC-Rang). Nicht enthalten: EDHREC-Tipps, Land-Base-Auswertung.
- **Anbindung** (`chat.py`): Codex-CLI mit ChatGPT-Abo, kein API-Schlüssel. Aufruf `codex exec` mit `--disable shell_tool`,
  `--sandbox read-only`, `--ephemeral`, leerem Arbeitsordner, Prompt über stdin. Anmeldung per `codex login --device-auth`
  über die Oberfläche (Link + Code, kein Rückruf an den Server nötig, daher auch im Container). Die Zugangsdaten liegen in
  `CODEX_HOME` (Container: `/data/codex`, bleibt über Neustarts; lokal: `~/.codex`). Sie sind **geheim** und stehen so in
  jedem Backup von `/data`.
- **Grenzen:** Kein Mehrbenutzerbetrieb: wer den Server erreicht, nutzt das Abo (siehe Abschnitt 3). Regeltexte kommen aus dem
  Kartenindex bzw. Scryfall; ältere Einträge im Kartencache ohne Regeltext werden neu geholt. Claude Code als weiterer Anbieter
  ist nicht gebaut.

## 6. Module
    mtg_utils/web/
      config.py   Grenzen, Standard-Host und -Port, Datenordner
      api.py      Deck-Auswertung zu JSON (ohne HTTP, ohne Netzwerk)
      store.py    Speicher: Decks und Blacklist als JSON-Dateien
      app.py      Routen: (Methode, Pfad, Inhalt) -> (Status, JSON), ohne HTTP
      browse.py   „Meine Sammlung“ und „Alle Karten eines Tags“: Drucke und Karten von Scryfall (Zwischenspeicher
                  `web_prints.json`, `web_oracles.json`, 7 Tage), Preise, Tags
      (im Paketstamm: edhrec.py: EDHREC-Seiten, Parser, dauerhafter Speicher; precons.py: Precon-Listen von MTGJSON;
       sets.py: Sets und Drucke bei Scryfall mit Zwischenspeicher; treatments.py: Treatments eines Drucks;
       franchises.py: SLD-Franchises von Hand; lands.py: Landfamilien und Katalog aus dem Kartenindex)
      lookup.py   Kartenabfrage bei Scryfall mit Zwischenspeicher (Speicher und `.cache/`)
      source.py   Sammlung: neuester Moxfield-Export, mit Zwischenspeicher je Dateiänderung; Cardmarket-Preisliste
      server.py   HTTP-Schicht (`http.server`), Größenlimit, statische Dateien
      static/     index.html, app.js, browse.js (Meine Sammlung, Tag-Ansicht), lands.js (Land-Base), style.css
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
- `tests/test_lands.py`: Klassifikation der Landfamilien, Katalog, Manaquellen (Fetchlands und Farbidentität), Route `/api/lands`.
- `tests/test_edhrec.py`: Slug, Parser (Gruppen, Dubletten, unerwartetes Format), Speicher (frisch,
  abgelaufen, Neustart, gespeicherte Daten bei Fehler oder neuem Format, beschädigte Datei);
  `test_web.py`: Commander wählen, Route, Fehler.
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
Automatische Commander-Erkennung, Partner-Commander, Lift in den anderen Ansichten,
Konten und Mehrbenutzerbetrieb, Teilen per Kurzlink, Bild-Proxy oder -Cache,
Deck-Bearbeitung (Karten hinzufügen/entfernen), Rollen/Whitelist,
Filter nach Moxfield-Bindern (der CSV-Export enthält sie nicht), Richtwerte für andere Formate als
Commander, Rate-Limit und HTTPS im Programm selbst.

## 9. Offene Punkte
- Transportschicht: `http.server` genügt lokal. Fürs Homelab prüfen, ob es reicht; sonst
  FastAPI + Uvicorn als Extra `web`.
- Richtwerte der Übersicht für weitere Formate (Brawl, 60 Karten) und Kartenabfragen
  (Vorwärmen der Sammlung beim Start), falls die erste Abfrage nach Ablauf des Zwischenspeichers stört.
- Bilder der Drucke im Deck: Für Karten mit Druckangabe bleibt der Standarddruck nicht stehen (siehe „Druck im
  Deck“ oben). Offen ist nur: Dieselbe Karte in mehreren Drucken im Deck zeigt heute eine Kachel mit dem ersten
  Druck (eine Kachel mit Zähler oder je Druck eine Kachel?; `Collection` zählt pro Name). Kandidaten aus der
  Sammlung, EDHREC-Karten, Deck-Analyse und der Land-Katalog zeigen weiter den Standarddruck; bei der Sammlung
  stünde der Druck in der CSV.
