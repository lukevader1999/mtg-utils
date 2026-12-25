# KI-Chat

Stand: teilweise umgesetzt (Abgleich mit dem Code am 25.12.2026). Codex geht, Claude fehlt.
Gemeinsame Regeln stehen in [AGENTS.md](../AGENTS.md), die übrige Web-Oberfläche in [web.md](web.md).

## 1. Ziel
In jedem Tab soll rechts ein AI-Chatfenster aufklappbar sein. Dort soll sich über den Browser mit den typischen AI-Subscriptions angemeldet werden können. Die Chat-KI soll in der Anwendungen verfügbaren Informationen, insb. die Liste der Deck-Karten und bei Bedarf die Karten in der Collection, automatisch als Kontext übergeben bekommen.

Umgesetzte Subscription-Anmeldungen
- Codex

Noch umzusetzende Subscription-Anmeldungen
- Claude

## 2. Oberfläche
- **Panel rechts**, in jedem Reiter, per „KI-Chat“ im Kopf ein-/ausgeblendet (Zustand im Browser). Verlauf je Deck im
  `localStorage` (letzte 40 Nachrichten), „Neu“ löscht ihn. Auf dem Handy füllt das Panel die Breite.
- **Kartennamen anklickbar:** Die KI schreibt Karten als `[[Name]]` (Anweisung im Systemprompt). Die Oberfläche macht daraus einen
  Knopf mit Hover-Vorschau: blau = Karte im Deck, gelb = im Sideboard, grün = in der geladenen Sammlung, grau gestrichelt = sonst.
  Ein Klick öffnet den Kartendialog dort, wo die Karte liegt (Deck, Sideboard, Sammlung; die Tags im Dialog öffnen dann diese
  Ansicht), sonst per Scryfall-Suche nach dem Namen. Erkannt wird auch die Vorderseite doppelseitiger Karten; Akzente und
  Groß-/Kleinschreibung zählen nicht. Das Sideboard wird dafür still nachgeladen.

## 3. Kontext
- Aufbau in `web/chat_context.py`, bei jeder Frage neu. Inhalt: Deckname, Commander (Regeltext), Farben, Wert, Manakurve,
  Kategorien mit Anzahl, jede Karte mit Anzahl, Manakosten, Typ, Preis, Scryfall-Tags (ohne Blacklist) und Regeltext, dazu der
  aktuelle Reiter (geöffnete Tags, Tag-Ansicht, Suche der Deck-Analyse). Optional „Sammlung“: Karten der Sammlung in der
  Farbidentität außerhalb des Decks (Namen und Typ, nach EDHREC-Rang). Nicht enthalten: EDHREC-Tipps, Land-Base-Auswertung.
- Es gibt die Checkbox „Sideboard“ (nur wenn das Deck eins hat, Standard an): die Liste geht mit demselben Format
  wie das Deck in den Kontext, Karten, die auch im Deck stehen, sind mit „[auch im Deck]“ markiert.

## 4. Anbindung (Codex)
- `chat.py`: Codex-CLI mit ChatGPT-Abo, kein API-Schlüssel. Aufruf `codex exec` mit `--disable shell_tool`,
  `--sandbox read-only`, `--ephemeral`, leerem Arbeitsordner, Prompt über stdin. Anmeldung per `codex login --device-auth`
  über die Oberfläche (Link + Code, kein Rückruf an den Server nötig, daher auch im Container). Die Zugangsdaten liegen in
  `CODEX_HOME` (Container: `/data/codex`, bleibt über Neustarts; lokal: `~/.codex`). Sie sind **geheim** und stehen so in
  jedem Backup von `/data`.

## 5. Schnittstelle
Antworten und Fehlerformat wie in [web.md](web.md), Abschnitt 4.

| Route | Zweck |
| --- | --- |
| `GET /api/chat` | KI-Chat-Status: `installed` (Codex-CLI gefunden), `logged_in`, `login {state: idle/pending/done/error, url, code, error}`, `models` (aus dem Katalog der CLI, nur angemeldet) |
| `POST /api/chat` | `{deck, messages: [{role: user/assistant, text}], view?, collection?, sideboard?, model?, effort?}` (zuletzt der Nutzer, höchstens 40 Nachrichten à 8000 Zeichen) → `{answer}`. Der Server baut den Deck-Kontext selbst; `collection: true` hängt die Sammlungskarten in der Farbidentität an (höchstens 300). Antwort kommt erst am Ende (Codex streamt nicht), Zeitlimit 300 s. Fehler `400` (auch nicht angemeldet/Codex fehlt), Deck unbekannt `404` |
| `POST /api/chat/context` | Wie `POST /api/chat`, fragt aber Codex nicht: `{tokens, window, model, effort}` (geschätzte Größe für die Füllstandsanzeige) |
| `POST /api/chat/login` / `DELETE /api/chat/login` | Anmeldung starten (`codex login --device-auth`; Antwort mit `url` und `code`, sobald Codex sie nennt) / abbrechen. Der Browser fragt `GET /api/chat` alle 2,5 s ab, bis `logged_in` |
| `POST /api/chat/logout` | `codex logout`, Antwort wie `GET /api/chat` |

## 6. Module
    mtg_utils/chat.py              Codex-CLI: Anmeldung, Modellkatalog, Prompt, Antwort
    mtg_utils/web/chat_context.py  Deck-Kontext als Text
    mtg_utils/web/static/chat.js   Panel, Verlauf, Kartennamen, Anmeldung

## 7. Tests
In `tests/test_web.py`, ohne Netz und ohne Codex: Antwort mit Deck-Kontext, Verlauf und Prüfung der
Eingaben, Status bei fehlender CLI, Device-Code der Anmeldung, Modellwahl und Kontextgröße,
unbekannte Auswahl, Sideboard im Kontext. Das Panel wird manuell abgenommen.

## 8. Grenzen
- Kein Mehrbenutzerbetrieb: wer den Server erreicht, nutzt das Abo (siehe [web.md](web.md), Abschnitt 3). Regeltexte kommen aus dem
  Kartenindex bzw. Scryfall; ältere Einträge im Kartencache ohne Regeltext werden neu geholt. Claude Code als weiterer Anbieter
  ist nicht gebaut.
