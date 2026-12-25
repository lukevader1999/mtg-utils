# Treatments eines Sets

Stand: umgesetzt (Abgleich mit dem Code am 25.12.2026).
Gemeinsame Regeln stehen in [AGENTS.md](../AGENTS.md), die übrige Web-Oberfläche in [web.md](web.md).

## 1. Ziel
Alle Varianten eines Sets (Showcase, Borderless, Surge Foil …) mit Cardmarket-Preisen und Besitzabgleich.

## 2. Oberfläche und Regeln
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
  z. B. für Cardmarket-Wants. Die Drucke eines Sets kommen aus dem Kartenindex (freie Filter und Rückfall: Scryfall) und bleiben 24 Stunden im Speicher. Beim Laden zeigt ein Balken den Fortschritt (geladene von erwarteten Drucken, vergangene und geschätzte Restzeit); der Browser fragt dazu alle 0,5 s `GET /api/sets/{code}/progress[?q=…]` ab. Jedes geöffnete Treatment hat ein „×“ zum Schließen. Je Zeile blendet „⊘“ (beim Überfahren) das Treatment in der Tabelle aus (Anzeige-Blacklist für alle Sets, auf dem Server gespeichert); unter der Tabelle stellt „Ausgeblendet (n)“ es wieder her. Die Karten bleiben in „Alle Drucke“. Der Reiter braucht
  wie alle ein geladenes Deck. An Scryfall geht nur der Set-Code.

## 3. Schnittstelle
Antworten und Fehlerformat wie in [web.md](web.md), Abschnitt 4.

| Route | Zweck |
| --- | --- |
| `GET /api/sets[?refresh=1]` | `{sets: [{code, name, released, type, count}]}`: alle Papier-Sets (ohne digitale, Token, Memorabilia), neueste zuerst; Zwischenspeicher 24 h |
| `GET /api/sets/<code>/progress[?q=<filter>]` | `{progress, now}`: Fortschritt eines laufenden Ladens der Drucke (für die Ladeanzeige) |
| `GET /api/franchises` | `{set, franchises: [{key, name, count, query, note}]}`: SLD-Franchises mit fertigem Scryfall-Filter |
| `GET /api/sets/<code>/treatments[?owned=1][&refresh=1][&q=<filter>]` | Alle Drucke des Sets (jede Variante einzeln) im Format von `data` (`cards`, je Karte `copies` = 1) mit `number`, `rarity`, `treatments` (Schlüssel), `finishes`, `price`, `price_foil`, `cardmarket_uri`; dazu `set {code, name, released}`, `treatments [{key, label, count}]`, `price_date`, `fetched`, `owned_known`, `query` (der verwendete Zusatzfilter). Mit `owned=1` hat jede Karte `owned {print, any}`: Anzahl genau dieses Drucks (Edition + Collector Number) und der Karte in irgendeinem Druck. Ungültiger Code `400`, Set ohne Karten `404` |
| `GET /api/treatments/blacklist`, `PUT` | `{keys: [...]}`: in der Treatments-Tabelle ausgeblendete Treatments (Schlüssel, für alle Sets); `PUT` mit `{keys}` ersetzt die Liste; gespeichert in `treatment_blacklist.json` |

## 4. Module
    mtg_utils/sets.py        Sets und Drucke (Kartenindex, sonst Scryfall)
    mtg_utils/treatments.py  Treatments eines Drucks
    mtg_utils/franchises.py  SLD-Franchises, von Hand gepflegt

## 5. Tests
`tests/test_treatments.py`, ohne Netz: Sets, Treatments, Franchises, Fortschritt.
