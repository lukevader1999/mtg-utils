# Deckbau um einen Commander

Stand: umgesetzt (alle drei Stufen, 25.12.2026). Im Browser bisher nur unter Windows in Chrome geprüft; Firefox und
macOS stehen aus.
Gemeinsame Regeln stehen in [AGENTS.md](../AGENTS.md), die übrige Web-Oberfläche in [web.md](web.md).

## 1. Ziel
Ausgehend von einem Commander ein Deck samt Sideboard in der Oberfläche zusammenstellen. Kandidaten
kommen aus drei Quellen: EDHREC, die eigene Sammlung, alle Karten. Karten wandern per Klick ins
Main Deck oder ins Sideboard. Jederzeit ist sichtbar, was davon im Besitz ist, was schon in einem anderen
Deck steckt und was fehlt.

## 2. Ablauf
1. **Neues Deck aus Commander:** Im Dialog „Neues Deck“ genügt der Name des Commanders. Die Karte wird
   unscharf gesucht (wie `GET /api/card`); das Deck entsteht mit `1 <Name>` als Text und gesetztem
   `commander`. Keine legendäre Kreatur (auch Vehicle/Spacecraft) bzw. kein „can be your commander“: Hinweis, kein
   Abbruch. Danach öffnet sich der Reiter „Deckbau“. Ist auch ein Decktext angegeben, gilt der Text.
2. Reiter **„Deckbau“** öffnen (nur mit gesetztem Commander, sonst Aufforderung zur Wahl).
3. Quelle wählen, filtern, sortieren, Karten ins Main Deck oder Sideboard legen.
4. Fehlende Karten als Einkaufsliste, Deck und Sideboard als Textliste exportieren.

## 3. Regeln

### 3.1 Deck bearbeiten
- Aktionen je Karte: **＋ Deck**, **＋ Side**, **−** (eine Kopie entfernen), **⇄** (zwischen Deck und
  Sideboard verschieben). Sie wirken sofort und werden gespeichert.
- Gespeichert bleibt der Text (`text` und `sideboard`), es gibt kein zweites Deckformat. Die Änderung ist
  eine reine Funktion (`deck/edit.py`, Text rein, Text raus) für Textliste und Moxfield-CSV.
- Unberührte Zeilen bleiben unverändert (Kommentare, Druckangaben, Foil, CSV-Spalten). Hinzufügen erhöht
  eine vorhandene Zeile der Karte, sonst wird eine neue
  mit dem eigenen Druck angehängt (z. B. `1 Sol Ring (C21) 263`), ohne Besitz ohne Druckangabe. Entfernen verringert
  die erste passende Zeile und löscht sie bei 0. Verschieben nimmt die Druckangabe mit;
  im Ziel wird dann nur eine Zeile desselben Drucks erhöht, sonst eine neue angehängt. Ein leeres Ziel übernimmt das
  Format der Quelle (CSV samt Kopfzeile). In einer Textliste geht die Proxy-Kennzeichnung verloren.
- Hinzufügen geht nur mit Karten, die Kartenindex oder Scryfall kennen. Gleichzeitige Änderungen laufen nacheinander.
- Der letzte Commander lässt sich im Deckbau weder entfernen noch verschieben.
- Ein neuer Sideboard-Import oder das Bearbeiten des Decktexts überschreibt Änderungen aus dem Deckbau.
  Ersetzt ein Sideboard-Import eine vorhandene Liste, fragt die Oberfläche vorher nach.

### 3.2 Commander-Regeln
Es wird nur gewarnt, nie blockiert: Main Deck ungleich 100 Karten, Karte außerhalb der Farbidentität,
mehr als eine Kopie (außer Basic Lands und Karten mit „any number of cards named“; „up to nine cards named“ erlaubt neun),
im Commander-Format nicht erlaubte Karte. Die Legalität steht im Kartenindex; enthält ein älterer Index sie noch nicht,
sagt das eine Warnung. Ohne auffindbaren Commander entfällt die Prüfung der Farbidentität. Das Sideboard zählt in keine Statistik und wird nicht auf Anzahl geprüft.

### 3.3 Besitz
Besitz ist **keine eigene Liste**, sondern wird immer aus
der Sammlung abgeleitet.

- Jede Karte trägt **Habe ich** oder **Fehlt** (mit Preis), auch in den Quellen. Verbaute Karten zeigt 3.4. Verglichen wird nach Name,
  jeder Druck; Proxys zählen nicht als Besitz, Basic Lands gelten als vorhanden.
- Die Deckansicht zeigt Main Deck und Sideboard je in zwei Blöcken, „Habe ich“ und „Fehlt“, beim zweiten mit
  Preissumme. Reicht der Besitz nur für einen Teil der Kopien, steht die Karte mit der jeweiligen Anzahl in beiden.
  Verbaute Karten stehen unter „Habe ich“, mit der Markierung aus 3.4.
- Ein Filter „Besitz: alle / habe ich / fehlt“ gilt für alle Quellen und wird gemerkt. So lässt sich erst
  nur mit dem eigenen Bestand bauen und danach gezielt nach Zukäufen suchen.
- Nach dem Hochladen einer neuen Sammlung wandern gekaufte Karten von selbst zu „Habe ich“.

Ohne Sammlung ist der Besitz unbekannt; Markierungen und Filter entfallen.

### 3.4 In anderen Decks verbaut
- Eine Karte, die vorhanden ist und in einem **anderen gespeicherten Deck** steht, ist markiert, mit dem Namen
  jedes Decks, z. B. „Verbaut in: Atraxa“, bei mehreren Exemplaren dazu „1 von 2 frei“.
- **Frei** ist der Besitz abzüglich der Kopien in den anderen Main Decks (nicht unter 0). Ohne freies Exemplar
  steht die Karte als „Verbaut“ da, weder als frei noch als fehlend.
- Sideboards anderer Decks werden genannt („Sideboard von Atraxa“), verringern aber die freien Exemplare nicht.
- Proxys in anderen Decks (CSV-Spalte `Proxy`) belegen kein Exemplar. Basic Lands werden nicht geprüft.
- Die Anzeige erscheint an den Kandidaten aller Quellen, im Kartendialog und in der Deckliste des Deckbaus.
- Es zählen nur Decks, die in der App gespeichert sind. Ein dort gespeichertes, aber nicht gebautes Deck
  belegt seine Karten ebenfalls.
- Filter: „nur freie“ sind Karten mit mindestens einem freien Exemplar, „nur verbaute“ vorhandene Karten, die in einem
  anderen Main Deck stecken. Eine Karte mit „1 von 2 frei“ erfüllt beides.

## 4. Quellen

| Quelle | Inhalt | Grundlage |
| --- | --- | --- |
| EDHREC | Empfehlungen zum Commander | vorhandene Route, siehe [edhrec.md](edhrec.md) |
| Sammlung | eigene Karten in der Farbidentität des Commanders, ohne Basic Lands | vorhandene Route `…/collection`, mit `with_deck=1` auch die Karten im Deck |
| Alle Karten | freie Suche in Scryfall-Syntax | neue Route, siehe 6 |

- **Alle Karten:** Der Ausdruck wird immer um Farbidentität des Commanders, `f:commander` und `game:paper`
  ergänzt. Reihenfolge von Scryfall nach EDHREC-Rang, seitenweise („Mehr laden“). Ohne Ausdruck keine Anfrage.
  An Scryfall gehen nur der Ausdruck und diese Einschränkungen. Farbidentität und Legalität prüft der Server an den
  Treffern noch einmal, damit Klammern im Ausdruck die Einschränkungen nicht aushebeln.
- **EDHREC-Werte überall:** Kennt die EDHREC-Seite des Commanders eine Karte, trägt sie auch in den anderen
  Quellen Lift, Synergie und Verbreitung (im Browser über den Namen verknüpft). Ist EDHREC nicht erreichbar, bleiben die
  anderen Quellen ohne diese Werte nutzbar.

## 5. Oberfläche
Neuer Reiter „Deckbau“, zwei Bereiche (auf dem Handy untereinander):

- **Links Kandidaten:** Umschalter „EDHREC / Sammlung / Alle Karten“, darunter gemeinsame Filter und
  Sortierung, die beim Umschalten erhalten bleiben. Bilder oder Namen, Kartendialog wie überall.
  Karten im Besitz zeigen den eigenen Druck samt Preis ([web.md](web.md), „Welcher Druck“).
  - Textsuche in der gewählten Quelle, z. B. der Sammlung: Name, Typ und Regeltext, mehrere Wörter gelten zugleich,
    ohne Rücksicht auf Groß-/Kleinschreibung und Akzente. Sie läuft beim Tippen im Browser, ohne Anfrage.
  - Filter: Besitz (3.3), in anderen Decks verbaut (3.4: alle / nur freie / nur verbaute), im Deck, im Sideboard (je alle / ja / nein), Kartentyp, Manawert, Preis, Tags,
    Farben (nur die des Commanders).
  - Sortierung: Name, Preis, Manawert, EDHREC-Rang, Lift, Synergie, Verbreitung; auf- und absteigend,
    Karten ohne Wert am Ende. Die sortierte Kennzahl steht an der Karte (wie
    [sorting_and_filtering_options.md](sorting_and_filtering_options.md)).
  - Eine hinzugefügte Karte bleibt an ihrer Stelle und wird markiert; nichts springt beim Klicken.
- **Rechts Deckstand** (bleibt beim Scrollen sichtbar): Commander, Zähler `x/100` und Sideboard-Anzahl,
  Warnungen (3.2), Liste von Main Deck und Sideboard mit den Aktionen aus 3.1, der Trennung aus 3.3 und
  der Markierung aus 3.4, Exportieren (Deck, Sideboard, „Fehlt“).
- Kategorien, Kartentypen und Manakurve stehen **nicht** im Deckbau, dafür gibt es den Reiter
  „Deck-Analyse“ ([web.md](web.md)); er zeigt nach jeder Änderung den neuen Stand.

## 6. Schnittstelle
Antworten und Fehlerformat wie in [web.md](web.md), Abschnitt 4. Unbekanntes Deck `404`.

| Route | Zweck |
| --- | --- |
| `POST /api/decks` mit `{commander, name?}` | Neues Deck aus einem Commander (ohne `text`); ohne `name` heißt es wie der Commander. Unbekannter Name `400` |
| `POST /api/decks/<id>/cards` | `{name, action: add\|remove\|move, list: main\|side}` (`move`: `list` ist die Quelle); Antwort: Deck wie bei `PUT` samt `data` und `sideboard_data` |
| `GET /api/decks/<id>/cardsearch?q=&page=` | Alle Karten: `{q, data, has_more}`, Karten im Format von `data` mit Preis |
met123

| `GET /api/decks/<id>/collection?with_deck=1` | wie bisher, ohne die Deck-Karten abzuziehen, in der Farbidentität des Commanders |

Antworten mit der Auswertung eines Decks (`GET`, `POST`, `PUT` mit `text`, `…/cards`) enthalten außerdem `count` (Karten im
Main Deck, auch unbekannte), `warnings` (Texte aus 3.2, leer ohne Commander) und `commander_colors` (Farbidentität, `null`
ohne auffindbaren Commander). Karten tragen `color_identity` und `oracle_text`.

Alle Kandidaten und die Karten des Decks tragen `owned` (Anzahl, `null` ohne Sammlung) und `used_in`
(`[{deck, name, list: main|side, copies}]`, ohne das gewählte Deck). „Im Deck“ und „im Sideboard“ bestimmt der
Browser selbst, damit nach einer Änderung keine Quelle neu geladen wird.

## 7. Module und Tests
    mtg_utils/deck/text.py              Decktext lesen (CSV oder Textliste)
    mtg_utils/deck/edit.py              Kopien in Textliste und CSV ändern (ohne HTTP, ohne Netz)
    mtg_utils/deck/usage.py             Belegung durch andere Decks (ohne HTTP, ohne Netz)
    mtg_utils/deck/rules.py             Commander-Regeln als Warnungen (ohne HTTP, ohne Netz)
    mtg_utils/card_search.py            Scryfall-Suche in der Farbidentität (Abruf eingespeist)
    mtg_utils/web/static/deckbuild.js   Reiter „Deckbau“

Tests ohne Netz in `tests/test_deckbau.py`: `deck/edit.py` (beide Formate, Druckangaben, Kommentare, Anzahl 0, doppelseitige Namen),
Belegung (mehrere Decks, eigenes Deck ausgenommen, Sideboard, Proxys), Warnungen,
Suche (Einschränkungen, Seiten, keine Treffer, Scryfall-Fehler), Routen. Die Oberfläche wird im Browser
abgenommen.

## 8. Nicht im Umfang
Partner-Commander, automatische Vorschläge für ein ganzes Deck, Abgleich mit dem
Moxfield-Deck (nur Export), Hinzufügen-Knöpfe in den anderen Reitern.
