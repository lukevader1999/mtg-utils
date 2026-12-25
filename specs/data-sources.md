# Spezifikation: Datenquellen

Stand: umgesetzt (Abgleich mit dem Code am 25.12.2026), offene Punkte in Abschnitt 7.
Gemeinsame Regeln stehen in [AGENTS.md](../AGENTS.md).
Einen eigenen Unterbefehl gibt es nicht; die Quellen werden von allen Utilities genutzt.

## 1. Ziel
Ein Ort, der festhält, woher welche Daten kommen, wie lange sie gelten, wo sie liegen und was bei
einem Ausfall passiert. Die fachlichen Regeln je Utility stehen in deren Specs.

## 2. Übersicht

| Quelle | Daten | Zugriff | Gültigkeit | Ablage | Genutzt von |
| ------ | ----- | ------- | ---------- | ------ | ----------- |
| Cardmarket (S3) | Produktkatalog, Preisliste | Download `productCatalog/…` | 24 h | `.cache/` | `serve` |
| Scryfall Bulk `all_cards` | alle Drucke (Index nur `en`, `de`), Preise, Set-Daten | Verzeichnis `bulk-data`, dann JSONL.gz (ca. 217 MB) | 7 Tage | `.cache/` (Download), SQLite-Index | `serve` (siehe 3.3b) |
| Scryfall Bulk `oracle_tags` | Oracle-Tags | Verzeichnis `bulk-data`, dann JSONL.gz (ca. 6 MB) | 24 h | `.cache/` | `serve` |
| Scryfall Bildserver | Kartenbilder (`small`, `normal`) | URLs aus `image_uris`, Abruf durch den Browser | Browser-Cache | keine lokale Kopie | `serve` (siehe 3.3c) |
| Scryfall API | Suche und Rückfall (siehe 3.2) | REST, JSON | bis zum Neustart (Sets: 24 h) | nur im Speicher | `serve` |
| EDHREC | Empfehlungen je Commander | inoffizielle JSON-Seiten | 7 Tage, dann Neuladen mit Rückfall | `data/…/edhrec/` | `serve` |
| MTGJSON | Precon-Listen | `DeckList.json`, `decks/<datei>.json` | unbegrenzt | `data/…/precons/` | `serve` |
| Moxfield-CSV | eigene Sammlung, Decks | Datei im Datenordner (Export von Hand) | bis zum nächsten Export | `data/` | `serve` |
| Eigene Pflege | SLD-Franchises, Blacklists | Code bzw. JSON im Datenordner | — | `franchises.py`, `data/web/` | `serve` |

## 3. Externe Quellen

### 3.1 Cardmarket
- Katalog: `https://downloads.s3.cardmarket.com/productCatalog/productList/products_singles_1.json`
- Preisliste: `https://downloads.s3.cardmarket.com/productCatalog/priceGuide/price_guide_1.json`
- Das sind die öffentlichen Dateien von Cardmarket, keine API und kein Konto nötig.
  Der Katalog ordnet Namen Produkt-IDs zu, die Preisliste ordnet IDs Preisen zu (low, Trend, …).
- Produktseiten werden nur verlinkt, nicht abgerufen:
  `https://www.cardmarket.com/en/Magic/Products/Search?searchString={name}`.

### 3.2 Scryfall API
Karten-, Druck- und Set-Daten kommen aus dem Kartenindex (3.3b). Die API wird nur noch genutzt für
freie Suchausdrücke, für das Verzeichnis `/bulk-data` und als Rückfall, solange der Index fehlt oder
wenn eine Karte bzw. ein Set nicht darin steht (`indexed.py`, `sets.py`).
- Basis `https://api.scryfall.com`. Genutzt werden:

| Endpunkt | Zweck | Stapel / Pause |
| -------- | ----- | -------------- |
| `POST /cards/collection` | Rückfall: Karten nach Name, Set und Nummer oder `oracle_id` | 75 je Anfrage, 0,5 s Pause (`scryfall.py`) |
| `GET /cards/named?fuzzy=` | Rückfall: eine Karte per unscharfem Namen | — |
| `GET /cards/search` | Suche im Deck, freie Kartensuche im Deckbau (Ausdruck und Farbidentität), freie Treatments-Filter, Rückfall für Set-Drucke | 0,1 s Pause zwischen Seiten |
| `GET /sets` | Rückfall: Setliste | — |
| `GET /bulk-data` | Verzeichnis der Bulk-Dateien (siehe 3.3) | — |

- Jede Anfrage trägt `User-Agent: mtg-utils/0.2` und `Accept: application/json`,
  Zeitüberschreitung 30 s. Die Pausen halten das Limit von Scryfall ein; sie dürfen nicht entfallen.
- Zwischenspeicher: Karten und Drucke nur im Speicher bis zum Neustart, Sets und Set-Drucke 24 h im
  Speicher. Dateien unter `.cache/` schreibt `serve` dafür nicht.
- Fehler (HTTP, Netz, ungültiges JSON) werden zu `MtgUtilsError`; 404 bekommt, wo sinnvoll, eine
  eigene Meldung („Karte nicht gefunden“).
- Die URL-Bereinigung für Scryfall-Links steht in `scryfall.py` (nur gemeinsam nutzen).

### 3.3 Scryfall Bulk (Oracle-Tags)
Aufbau, Auflösung der Download-URL und Index stehen in [tags.md](tags.md). Hier gilt nur:
24 h Gültigkeit, Ablage `.cache/oracle_tags.jsonl.gz`, die Download-URL wird nie hartkodiert.

### 3.3b Scryfall Bulk `all_cards` (Kartenindex, `cardindex.py`)
- Quelle: Eintrag `type == "all_cards"` im Verzeichnis `GET /bulk-data`, Feld `jsonl_download_uri`.
  Die URL enthält einen Zeitstempel und wird nie hartkodiert (wie bei den Oracle-Tags).
- Umfang: jeder Druck in jeder Sprache, gezippt ca. 217 MB (gemessen am 18.12.2026), entpackt
  ein Vielfaches davon. Scryfall aktualisiert die Datei täglich.
- **Gültigkeit 7 Tage** (nicht 24 h): Der Download ist groß, die Kartendaten ändern sich außer bei
  Veröffentlichungen kaum, und die Preise kommen ohnehin aus der Cardmarket-Datei (3.1, 24 h).
  Neu geladen wird zusätzlich
  - mit `--refresh`,
  - bei einem Fehlgriff (Karte oder Set fehlt im Index, z. B. nach einem neuen Set), höchstens
    einmal je 24 h, damit ein Tippfehler nicht jedes Mal 217 MB lädt.
  Ob ein Neuladen nötig ist, zeigt `updated_at` im kleinen Verzeichnis `/bulk-data`; ist es nicht
  neuer als der Index, wird nichts geladen und nur das Datum des Index erneuert.
- **Index statt Parsen bei jedem Start:** Beim Laden wird die Datei einmal in eine lokale
  SQLite-Datei (`.cache/cards.sqlite`) überführt; Abfragen laufen nur noch dort. Der Index wird
  neu gebaut, wenn der Download neuer ist. Das Streamen beim Bau hält den Speicherbedarf klein
  (Zeile für Zeile lesen, nicht die ganze Datei laden).
- Nur die genutzten Felder werden übernommen (u. a. `id`, `oracle_id`, `name`, `printed_name`,
  `lang`, `set`, `collector_number`, `rarity`, `finishes`, `frame_effects`, `promo_types`,
  `released_at`, `image_uris`, `card_faces`, `prices`, `cardmarket_id`, `legalities`, `produced_mana`).
  Unbekannte Felder werden ignoriert. Ein Index, der vor `legalities` und `produced_mana` gebaut wurde, hat diese
  Felder nicht; die Land-Base kommt ohne zurecht (kein Formatfilter, Farben aus dem Regeltext), bis er neu gebaut ist (`--refresh`).
- Indizes: `oracle_id`, `(set, collector_number, lang)`, `name`, `printed_name`, `cardmarket_id`.
- **Sprachen:** Beim Bau des Index werden nur Zeilen mit `lang` `en` oder `de` übernommen, alle
  anderen verworfen (spart Platz und Bauzeit). Jeder Druck kann also als englische und als deutsche
  Zeile vorliegen. Alle bisherigen Abfragen filtern auf `lang = 'en'` (Verhalten wie vorher, weil
  die API ohne Sprachangabe englisch liefert). Die deutschen Zeilen sind für die Namenssuche
  vorgesehen (`CardIndex.search_printed`, noch nicht an die Oberfläche angebunden) und führen über `oracle_id` oder `id` zum englischen Druck.
  Karten, die es nur in einer anderen Sprache gibt (z. B. japanische Promos), fehlen im Index;
  das ist bewusst hingenommen (siehe Offene Punkte). Weitere Sprachen: `LANGUAGES` in `cardindex.py`.
- **Ersetzt:** `/cards/collection`, `/cards/named`, `/sets` (Setdaten stehen in den Karten: `set`,
  `set_name`, `released_at`), die Set-Drucke, die Drucke der Sammlung und die Karten der Tag-Ansicht.
  Die API bleibt dafür der Rückfall (3.2).
- **Bleibt bei der API:** freie Scryfall-Filter (Treatments-Tab), die Suche im Deck und „Alle Karten“ im Deckbau. Die Franchise-Filter
  (`cn>=… cn<=…`) werden lokal ausgewertet, weil sie nur Set und Collector-Number-Bereiche nutzen.
- **Preise:** `prices.eur` und `eur_foil` stehen in den Karten, die Cardmarket-Preisliste (3.1)
  bleibt aber die maßgebliche Quelle für Preise.
- Der Index wird im Hintergrund gebaut. Fehlt er und ist die Quelle nicht erreichbar: Meldung auf
  stderr und in `GET /api/index`, Abfragen gehen an die API. Ist er nur abgelaufen: mit Hinweis
  weiterverwenden.

### 3.3c Kartenbilder
- Quelle: Scryfall. Die Karten enthalten in `image_uris` URLs auf den Bildserver (`cards.scryfall.io`);
  bei zweiseitigen Karten stehen sie je Seite in `card_faces`. Übernommen werden die Größen
  `small` und `normal` (`cards.py`, `sets.py`). Fehlt das Bild, ist `images` leer (`None`).
- Das Programm lädt keine Bilder. Es gibt nur die URLs an die Oberfläche weiter, der Browser holt
  die Bilder direkt von Scryfall und speichert sie in seinem eigenen Cache. Gecacht werden im
  Programm nur die URLs, als Teil der Kartendaten (nach der Umstellung aus dem Index, 3.3b).
- Cardmarket, EDHREC und MTGJSON liefern keine Bilder.
- **Entscheidung (18.12.2026): keine lokale Kopie.** Die Oberfläche wird nur lokal genutzt, der
  Browser-Cache genügt. Eine Kopie von 1956 Sammlungsdrucken wäre etwa 20 MB (`small`) bis
  200 MB (`normal`), geschätzt. Neu bewerten, wenn die Oberfläche offline oder für andere Geräte
  laufen soll ([deploy.md](deploy.md)): dann zuerst ein Bild-Cache beim ersten Aufruf
  (`/img/<id>/<größe>` holt von Scryfall und legt in `.cache/images/` ab), erst danach Vorladen.

### 3.4 EDHREC
- `https://json.edhrec.com/pages/commanders/{slug}.json`; der Slug entsteht aus dem Kartennamen
  (`names.py`).
- **Inoffiziell:** keine dokumentierte Schnittstelle, Format und Erreichbarkeit können sich
  ändern. Darum wird alles Weitere defensiv behandelt:
  - Rohdaten je Commander werden dauerhaft gespeichert und nie automatisch gelöscht.
  - Nach 7 Tagen wird neu geladen. Schlägt das fehl, gelten die gespeicherten Daten weiter.
  - Fehlt eine Seite und gibt es keine gespeicherten Daten, meldet die Oberfläche das,
    ohne den Rest zu blockieren.
- Genutzt wird nur, was für die Empfehlung nach Lift nötig ist; unbekannte Felder werden ignoriert.

### 3.5 MTGJSON (Precons)
- Liste: `https://mtgjson.com/api/v5/DeckList.json`, gefiltert auf Typ `Commander Deck`.
- Deck: `https://mtgjson.com/api/v5/decks/{datei}.json`.
- EDHREC nennt nur den Namen des Precons; die Karten kommen von MTGJSON. Der Abgleich läuft über
  einen normalisierten Schlüssel (`precon_key`).
- Eine Precon-Liste ändert sich nicht und wird darum nur einmal geladen und ohne Ablauf gespeichert.

## 4. Lokale Quellen

### 4.1 Moxfield-CSV
- Export aus Moxfield, abgelegt in `data/` (Dateiname z. B. `moxfield-<Datum>.csv`).
  Es gilt die jeweils neueste passende Datei; Einlesen und Spalten stehen in `collection/moxfield.py`.
- Zeilenfehler werden mit Zeilennummer gemeldet (Kopfzeile = Zeile 1).
- Die Sammlung wird nie zurückgeschrieben.

### 4.2 Eigene Pflege
- **SLD-Franchises** (`franchises.py`): Scryfall hat kein Franchise-Feld. Ein Franchise ist eine
  Liste von Collector-Number-Bereichen, aus der ein Scryfall-Filter entsteht. Neue Drops werden von
  Hand ergänzt.
- **Blacklists** (`data/web/blacklist.json`, `treatment_blacklist.json`) und gespeicherte Decks
  (`data/web/decks/`): vom Nutzer über die Oberfläche gepflegt.

## 5. Gemeinsame Regeln

### 5.1 Ablage
- `.cache/` im Projekt: wiederherstellbare Downloads, in `.gitignore`, darf jederzeit gelöscht werden.
- `data/`: Daten, die nicht oder nur schwer neu zu beschaffen sind (Sammlung, EDHREC-Rohdaten,
  Precons, Blacklists). Nie automatisch löschen.
- Schreiben geschieht atomar (temporäre Datei, dann ersetzen); nur gültige Daten werden gespeichert.

### 5.2 Netz und Fehler
- Jeder Download hat eine Zeitüberschreitung (30–60 s) und einen festen `User-Agent`.
- Netz-, HTTP- und Formatfehler werden zu `MtgUtilsError` mit lesbarer Meldung (stderr,
  Exit-Code != 0), nie zu einem Traceback.
- Ist ein abgelaufener Zwischenspeicher da und die Quelle nicht erreichbar: für Quellen mit
  Rückfall (EDHREC) weiterverwenden, sonst abbrechen. Der Kartenindex hat ebenfalls einen Rückfall (3.3b).
  **Offen:** einheitliche Regel für Cardmarket und die Oracle-Tags.
- Persönliche Daten (Name, E-Mail, Sammlungsinhalt) gehen nie in Anfragen, URLs oder Header.
  Der `User-Agent` bleibt generisch.

### 5.3 Neue Quelle hinzufügen
1. Abschnitt in Kapitel 3 oder 4 und Zeile in der Übersicht ergänzen.
2. Download und Cache über `cache.load` bzw. die vorhandenen Stores, nicht neu bauen.
3. URLs und Dateinamen nur in der `config.py` des Utilitys.
4. Test mit eingespeister Abruffunktion, ohne Netz (wie `tests/test_precons.py`).

## 6. Tests
- Kein Test greift auf das Netz zu; Abrufe werden als Funktion eingespeist.
- Zu prüfen sind je Quelle: Cache-Treffer, abgelaufener Cache, Ausfall mit und ohne
  gespeicherte Daten, ungültiges Format.

## 7. Offene Punkte
- Lokaler Bild-Cache nur bei Offline- oder Mehrgeräte-Betrieb (3.3c).
- Einheitliche Rückfallregel bei Ausfall (5.2) für Cardmarket und die Oracle-Tags.
- `all_cards` (3.3b): Dauer von Download und Indexbau sowie Größe der SQLite-Datei messen.
- Karten ohne englische und deutsche Zeile (z. B. nur japanisch gedruckt) fehlen im Index: prüfen,
  ob eine Sammlungskarte betroffen ist, sonst Rückfall auf die API oder weitere Sprache aufnehmen.
- Sollen deutsche Kartennamen aus `printed_name` in der Kartensuche gelten?
  Heute gilt nur der englische Name.
- Setdaten (`/sets`) aus den Karten ableiten reicht nicht für Sets ohne Karten in der Datei;
  prüfen, ob das vorkommt.
- Moxfield-Import: Dateiauswahl bei mehreren CSVs eindeutig festlegen (heute: neueste).
- Prüfen, ob EDHREC- und MTGJSON-Daten eine Versionskennung brauchen, um Formatänderungen zu erkennen.
