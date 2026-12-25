# EDHREC-Tipps

Stand: umgesetzt (Abgleich mit dem Code am 25.12.2026).
Gemeinsame Regeln stehen in [AGENTS.md](../AGENTS.md), die übrige Web-Oberfläche in [web.md](web.md).

## 1. Ziel
Die beliebtesten Karten des Commanders eines Decks bei EDHREC, nach Typ sortiert, mit Lift.

## 2. Daten und Regeln
- **EDHREC-Daten bleiben erhalten.** EDHREC hat keine dokumentierte Schnittstelle (die Seiten
  `json.edhrec.com/pages/commanders/<slug>.json` können sich ändern oder wegfallen). Darum liegen die
  Rohdaten je Commander dauerhaft in `data/web/edhrec/<slug>.json` (nicht im löschbaren `.cache/`)
  und werden **nie automatisch gelöscht**. Nach 7 Tagen wird neu geladen; schlägt das fehl (EDHREC
  nicht erreichbar, Commander unbekannt oder verändertes Datenformat), gelten die gespeicherten
  Daten unbegrenzt weiter und die Antwort meldet `stale` mit dem Grund. Nur gültig geparste Daten
  werden gespeichert. Eine Anfrage je Commander, mit eigenem User-Agent.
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
- **Precon:** Nennt die EDHREC-Seite des Commanders einen Precon (`card.precon`), lädt
  `precons.py` dessen Karten von MTGJSON (`DeckList.json`, Typ „Commander Deck“, Name ohne
  führendes „The“ verglichen; dann `decks/<Datei>.json`, Commander und Mainboard) und speichert die
  Namen dauerhaft in `data/web/precons/`. Die Antwort enthält `precon` (Name oder `null`),
  `precon_error` und je Karte `in_precon`. Der Haken „Precon-Karten ausblenden“ erscheint nur mit
  `precon`; der Browser merkt ihn sich. Ist MTGJSON nicht erreichbar, bleiben die Empfehlungen nutzbar.

## 3. Schnittstelle
Antworten und Fehlerformat wie in [web.md](web.md), Abschnitt 4.

| Route | Zweck |
| --- | --- |
| `GET /api/decks/<id>/edhrec[?refresh=1]` | EDHREC-Karten des Commanders des Decks im Format von `data` (je Karte zusätzlich `group`, `lift`, `synergy`, `inclusion`, `num_decks`, `in_deck`, `owned`, `used_in` (siehe [deckbau.md](deckbau.md)), `price` = Cardmarket-Trend des eigenen Drucks, sonst der kleinste aller Drucke, `null` ohne Preis; siehe „Welcher Druck“ in [web.md](web.md)), plus `commander`, `slug`, `fetched`, `stale`, `error`, `decks`, `owned_known`; ohne Commander `400` |

## 4. Oberfläche
- **EDHREC-Reiter (ganz rechts):** Oben Commander-Feld (Namen aus dem Deck als Vorschlag,
  Legendäre zuerst) mit „Laden“ (speichert die Wahl im Deck) und „Neu von EDHREC laden“. Darunter
  die Karten je Typ (Kreaturen bis Länder), **absteigend nach Lift** (alternativ Synergie oder
  Verbreitung), mit Lift und Verbreitung als Marke und dem Status „Im Deck“ / „Besitz ×n“. Filter:
  alle, nicht im Deck, in Sammlung aber nicht im Deck, weder im Deck noch in der Sammlung, im Deck.
  Der Haken „nach Typ gruppieren“ (Standard an, im Browser gemerkt) schaltet auf eine einzige Liste
  „Alle Karten“ um, ebenfalls nach der gewählten Sortierung. Bilder oder Namen, Exportieren je Gruppe, Kartendialog (Tags verlinken dort zu Scryfall). Hinweis
  mit Datum, wenn EDHREC nicht antwortet und gespeicherte Daten gelten. Nur dieser Reiter, der
  Lift ist sonst nur im [Deckbau](deckbau.md) verfügbar.
- **Kartenmarke (EDHREC):** Unten links steht die Kennzahl der Sortierung (Lift oder Synergie),
  dahinter die Verbreitung und der Cardmarket-Preis (Trend, falls bekannt); bei Sortierung nach
  Verbreitung nur diese und der Preis, bei Sortierung nach Preis Preis und Verbreitung. Karten ohne Preis stehen
  bei der Preis-Sortierung am Ende.

## 5. Module
    mtg_utils/edhrec.py   EDHREC-Seiten, Parser, dauerhafter Speicher
    mtg_utils/precons.py  Precon-Listen von MTGJSON, dauerhafter Speicher

## 6. Tests
- `tests/test_edhrec.py`: Slug, Parser (Gruppen, Dubletten, unerwartetes Format), Speicher (frisch,
  abgelaufen, Neustart, gespeicherte Daten bei Fehler oder neuem Format, beschädigte Datei);
  `test_web.py`: Commander wählen, Route, Fehler.
- `tests/test_precons.py`: Precon-Listen.

## 7. Nicht im Umfang
Automatische Commander-Erkennung, Partner-Commander, Lift in den anderen Ansichten (außer im Deckbau).
