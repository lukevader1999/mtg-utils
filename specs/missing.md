# Spezifikation: `missing` – fehlende Karten eines Sets

Stand: umgesetzt. Gemeinsame Regeln stehen in [SPEC.md](../SPEC.md).

## 1. Ziel
Für ein Set (z. B. `hob`) zeigt das Utility, welche Karten der gewählten Seltenheiten
(Standard Rare und Mythic) in der Sammlung fehlen, mit Cardmarket-Preisen. Daraus lässt
sich eine Wants-Liste für Cardmarket erzeugen.

## 2. Aufruf
    python -m mtg_utils missing <notiz.md> [--set <code>] [--collection <csv>] [--rarity mythic,rare] [--no-prices] [--refresh] [--dry-run]
    python -m mtg_utils missing <notiz.md> --export [--dry-run]

- Set: `--set`, sonst Frontmatter `missing-set`.
- Sammlung, in dieser Reihenfolge: `--collection`, Frontmatter `collection-file` (relativ zur
  Notiz, `~` erlaubt), sonst die neueste `*.csv` im Ordner `data/` des Projekts.
- Ohne Preise mit `--no-prices`. Preise stammen aus [`prices`](prices.md), verkettet in `cli.py`.

## 3. Aufbau (Ports und Adapters)
    mtg_utils/collection/   models.py (Collection), moxfield.py (Adapter), config.py
    mtg_utils/missing/      search.py (Setkarten), compare.py, note.py, models.py, config.py
    mtg_utils/scryfall.py   gemeinsam mit `wants`

`missing` kennt nur `Collection`. Weitere Quellen sind ein weiterer Adapter.

## 4. Datenquellen
- **Moxfield-CSV** (Collection exportieren): gelesen werden `Count` und `Name`; Edition,
  Sprache, Foil und Zustand zählen nicht. Zeilen mit `Proxy = True` zählen nicht als Besitz.
  Doppelseitige Karten werden über den Vorderseitennamen (`names.match_key`) verglichen.
- **Scryfall** `GET /cards/search?q=e:<set> (r:mythic or r:rare) game:paper&unique=cards`,
  mit Paginierung. Gesendet werden nur Set-Code und Seltenheit.
- Fehlt eine Karte in `Collection` (irgendein Druck), gilt sie als fehlend.

## 5. Ausgabe
    *Set hob: 43 von 68 vorhanden, 25 fehlen*

    *Trend-Summe: markiert 12,34 €, alle fehlenden 56,78 €*

    ## Mythic (9)
    | Kaufen | Name                  | Preis low | Preis Trend | Link |

- Je Seltenheit ein Abschnitt (Mythic vor Rare), alphabetisch. Name ist ein Scryfall-Link.
- `Kaufen`: neue Karten sind mit `x` vorbelegt (jeder nicht leere Inhalt markiert die Zeile).
  Wer das `x` löscht, schließt die Karte aus; das bleibt bei erneutem Lauf erhalten.
- Je Abschnitt nach `Preis Trend` absteigend sortiert (teure oben), ohne Preis zuletzt.
- Trend-Summe: einmal für die markierten, einmal für alle fehlenden Karten; Karten ohne Preis
  werden genannt (`(ohne Preis: 2)`). Ohne Preisspalte keine Zeile.
- Erneuter Lauf: Markierungen und eigene Spalten bleiben, inzwischen vorhandene Karten
  entfallen, ein zweiter Lauf ändert nichts. Übriger Text der Notiz bleibt erhalten.
- Abbruch ohne Schreiben bei Tabelle ohne Spalte `Name`, Zeile ohne Namen, zu vielen Zellen.
- `--export`: schreibt `<notiz>-wants.txt` (`1 <Name>` je markierter Zeile), Notiz unverändert.

## 6. Offen
Der Preis ist das Minimum über alle Drucke der Karte (wie bei `prices`). Bei Reprints kann er
unter dem Preis des Set-Drucks liegen. Setspezifisch ginge über `cardmarket_id` von Scryfall.
