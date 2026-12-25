# Spezifikationen

Die fachlichen Regeln je Thema. Was für alles gilt (Code, Datenschutz, Tests, Doku-Pflege),
steht in [AGENTS.md](../AGENTS.md).

| Thema | Spec | Stand |
| ----- | ---- | ----- |
| `serve`: Deck-Tags mit Kartenbildern, Deckaufbau-Übersicht, Sammlung ohne Deck, Sideboard, Kartensuche, Export | [web.md](web.md) | umgesetzt |
| EDHREC-Tipps je Commander, Precons | [edhrec.md](edhrec.md) | umgesetzt |
| Treatments eines Sets mit Cardmarket-Preisen | [treatments.md](treatments.md) | umgesetzt |
| Sammlung durchsuchen, alle Karten eines Tags | [browse.md](browse.md) | umgesetzt |
| Funktions-Tags (Scryfall Oracle Tags) laden und indizieren | [tags.md](tags.md) | umgesetzt |
| Datenquellen: Herkunft, Gültigkeit, Ablage, Ausfallverhalten | [data-sources.md](data-sources.md) | umgesetzt, offene Punkte in der Spec |
| Betrieb als Docker-Container (Umgebungsvariablen, `/healthz`, Image, CI) | [deploy.md](deploy.md) | umgesetzt (ohne Image-Digest) |
| Land-Base: Manaquellen, Dual-Land-Familien, Katalog | [lands.md](lands.md) | umgesetzt |
| KI-Chat in jedem Reiter | [ai_chat.md](ai_chat.md) | teilweise: nur Codex, Claude fehlt |
| Karten, Sammlung und Sideboard hinzufügen | [add_cards.md](add_cards.md) | umgesetzt |
| Sortieren und Filtern in allen Kartenansichten | [sorting_and_filtering_options.md](sorting_and_filtering_options.md) | teilweise |
| Deckbau um einen Commander (EDHREC, Sammlung, alle Karten; Main Deck und Sideboard) | [deckbau.md](deckbau.md) | umgesetzt (Firefox und macOS ungeprüft) |
