# Dual-Lands-Tab

Stand: umgesetzt.

**Umgesetzt** (Tab „Land-Base“, `mtg_utils/lands.py`). Der Tab hilft beim Deckbau und Einkaufen: Er zeigt, welche Arten von Dual-Lands im aktuellen Deck liegen, welche Farbpaare pro Art fehlen und welche Karten diese Lücken füllen könnten. Außerdem bietet er eine Übersicht der verschiedenen Dual-Lands-Familien, ihrer Konditions und der jeweiligen Preiskategorien.

## Manabasis des aktuellen Decks

- Eine Tabelle zeigt pro Landfamilie (z. B. Shocklands oder Surveillands), welche Farbpaare abgedeckt sind. Bei Commander ergeben sich die relevanten Paare aus der Farbidentität des Commanders, nicht aus den bereits eingetragenen Ländern. Nur Familien die schon im Deck vorhanden sind befinden sich in der Übersicht.
- Jede Zelle zeigt die Karte im Deck, eine Lücke oder den Hinweis, dass es für dieses Paar im gewählten Format keine legale Karte dieser Familie gibt. Beispiel: In einem weiß-blau-schwarzen Deck mit **Hallowed Fountain** und **Watery Grave** decken die Shocklands zwei von drei Paaren ab. Weiß–Schwarz fehlt bei den Shocklands auch dann, wenn es bei einer anderen Familie abgedeckt ist.
- Ein Klick auf eine Lücke zeigt passende Karten im Katalog. Weitere Landfamilien lassen sich einblenden. Die Tabellen für Farbpaare, -tripel und Einzelfarben haben feste, gleich breite Spalten (bei gleicher Spaltenzahl). Eine Detailansicht zeigt die Landanzahl und die Manaquellen pro Farbe; Fetchlands zählen nicht als direkte Quellen.

## Katalog nach Landfamilien

- Die Übersicht zeigt eine Zeile pro Landfamilie (sortiert nach Durchschnittspreis, günstigste zuerst, Familien ohne Preis am Ende) mit ihrem Durchschnittspreis und der "Mechanik" bzw. "Spielbedingung" der Dual-Land-Familie. Der Durchschnitt basiert auf den verfügbaren Cardmarket-Trendpreisen in Euro. Jede Karte zählt einmal, unabhängig von der Anzahl ihrer Drucke. Fehlen alle Preise, steht dort „Kein Preis verfügbar“.
- Ein Klick auf eine Familie oder ihren Durchschnittspreis klappt die einzelnen Länder auf. Pro Karte sind Farbpaar, Einzelpreis und Links zu Scryfall und Cardmarket sichtbar. Zweifarbige Fetchlands stehen separat; Triomes zählen sind zwar keine Dual-Lands, zählen aber als eine eigene Familie.
- Die Karten lassen sich nach Farbpaar, Familie, Format und Budget filtern. Karten aus dem aktuellen Deck sind markiert. Der Katalog funktioniert auch ohne ausgewähltes Deck und ändert die Deckliste nicht.

## Umsetzung

- Die Familie einer Karte ergibt sich aus Typzeile und Regeltext des Kartenindex (`lands.classify`); Farbpaare aus der Farbidentität, bei Fetchlands aus den gesuchten Landtypen. Familien: Original Duals, Fetchlands, Shocklands, Triomes, Checklands, Fastlands, Slowlands, Painlands, Horizonlands, Filterlands, Battlelands, Bondlands, Bouncelands, Surveil-/Scry-/Gainlands, Taplands, Pathways, Verge-Länder, Snow-Duals, Thriving-Länder.
- `GET /api/lands[?deck=<id>]` liefert Katalog und (mit Deck) die Auswertung; Format, Budget und Farbfilter wirken im Browser.
- Das Format gilt für Katalog und Deck-Tabelle (Standard Commander). Dafür speichert der Kartenindex `legalities` und `produced_mana`; fehlen sie (älterer Index), ist der Formatfilter aus.
- Ohne gesetzten Commander gelten die Farben der Deck-Karten.
- Die Bilder der Länder im Deck (`lands_all`) zeigen den Druck, den das Deck nennt, sonst den eigenen (siehe „Welcher Druck“ in [web.md](web.md)); Katalog und Lücken-Vorschläge zeigen den eigenen Druck, sonst den Standarddruck, aber immer den günstigsten Preis.
- Die Landanzahl ist aufgeschlüsselt nach gesamt, Basics, mehrfarbig, Utility, Fetchlands und farblos.
- Ganz oben im Tab stehen Landanzahl und Manaquellen je Farbe (Anteil und Aufschlüsselung nach Art: Basic Lands, Mehrfarbig, Utility; die Dual-Land-Familien stehen nur in der Tabelle darunter). Der Erklärtext zu Quellen und Kategorien steht hinter einem Aufklapper („Wie wird gezählt?“, standardmäßig zu), damit er den Überblick nicht verstopft; eine Kategorie anklicken zeigt ihre Länder als Bilder darunter (Plakette: Cardmarket-Trend, `price` in `lands_all`, auch für Basics und Länder ohne Familie; nennt das Deck den Druck, dessen Preis, bei Foil der Foil-Preis, siehe web.md; ohne Preislisten leer), immer nur eine zugleich. Fetchlands zählen nicht als Quelle, ihre Reichweite steht extra.
- **Kategorien des Überblicks aus Scryfall-Tags** (`lands.categories`, Tag-Index des Servers; je Land `fixing`, `utility`, `fetch` in `lands_all`, sie dürfen sich überschneiden): Mehrfarbig = Tag `dual-land`, `rainbow-land`, `triland`, `tricycle-land`, `color-choose-land` oder `filterland` (oder Karte einer Dual-Land-Familie); Utility = Tag `utility-land`, auch bei Karten einer Dual-Land-Familie (Gainlands, Surveil-Länder, Triomes und Horizonlands tragen ihn mit und zählen dann als Fixing und Utility); Fetchlands = Tag `fetchland` (auch Evolving Wilds, Landscapes, Panoramas) oder Familie Fetchland. Basic Lands bleiben Basic; ein Land ohne alle drei steht unter „Sonstige Länder“. Ohne Tag-Index oder für Karten ohne Tags: Mehrfarbig = erzeugt mehrere Farben, Utility = ohne Familie und höchstens eine Farbe (Familienkarten dann nicht), Fetch = Familie Fetchland.
- Die **Familien** der Dual-Land-Tabelle kommen weiter aus `lands.classify`: Scryfall unterscheidet Check-, Fast-, Slow-, Bond-, Battlelands, Original Duals, Pathways, Verge- und Horizonlands nicht (nur `dual-land`, `conditional-tapland`), Familien-Tags gibt es nur für einige (Fetch-, Shock-, Pain-, Gain-, Bounce-, Filter-, Triomes).
- Welche Farben ein Land erzeugt, steht in `produced_mana`, sonst in den `Add …`-Klauseln des Regeltexts und den Basic-Landtypen. Die Farbidentität taugt dafür nicht (Desolate Lighthouse). Quellen zählen nur in den Farben des Decks (Command Tower).
- Thriving-Länder (getappt, „choose a color other than …“) bilden eine Familie mit nur einer Farbe (`size` 1, die eigene Farbe); die gewählte zweite Farbe zählt als Quelle in allen Deckfarben. Die Deck-Tabelle zeigt sie unter den Einzelfarben, die Karten ohne Thriving im Namen (Sea Gate, Cliffgate …) gehören wegen desselben Regeltexts dazu.
- Bekannte Lücke: Urborg, Tomb of Yawgmoth (erzeugt Schwarz über seinen Landtyp) wird nicht erkannt.
