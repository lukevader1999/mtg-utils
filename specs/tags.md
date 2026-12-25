# Spezifikation: `tags` – Funktions-Tags laden und indizieren

Stand: umgesetzt (Abgleich mit dem Code am 25.12.2026), Grundlage der Tag-Auswertung in [`serve`](web.md). Einen eigenen Unterbefehl gibt es nicht.
Gemeinsame Regeln stehen in [AGENTS.md](../AGENTS.md).

## 1. Ziel
Zwei Bausteine: (1) die Scryfall-Bulk-Datei der Oracle-Tags holen und cachen,
(2) daraus einen Index `oracle_id -> {Tags}` bauen. Rollen und Whitelists gehören nicht dazu.

## 2. Datenquelle
- Verzeichnis: `GET https://api.scryfall.com/bulk-data` (JSON, `data` ist eine Liste).
  Gesucht wird der Eintrag mit `type == "oracle_tags"`.
- Download-URL: Feld `jsonl_download_uri` dieses Eintrags, z. B.
  `https://data.scryfall.io/oracle-tags/oracle-tags-20261210100031.jsonl.gz`.
  Die URL enthält einen Zeitstempel und ändert sich täglich: nie hartkodieren, immer
  über das Verzeichnis auflösen. Fehlt der Eintrag oder das Feld: verständlicher Abbruch.
- Datei: gzip-komprimiertes JSONL (ein JSON-Objekt pro Zeile), ca. 6 MB gezippt,
  19 MB entpackt, 4609 Tag-Objekte (geprüft am 10.12.2026). Scryfall aktualisiert sie
  alle 12–24 Stunden.
- Tag-Objekt: `object`, `id` (stabile UUID), `slug`, `label`, `type` (`oracle`),
  `uri`, `description`, `parent_ids`, `child_ids`, `aliases` (alle drei nullable),
  `taggings` (Liste von `{oracle_id, weight, annotation}`).
- Taggings sind direkt: Eltern-Tags wie `removal` haben oft keine eigenen Taggings.
  `weight` und `annotation` werden ignoriert. IDs in `parent_ids`, die nicht in der
  Datei stehen, werden ignoriert. Slugs sind nicht stabil, intern gilt die `id`.

## 3. Cache (`mtg_utils/cache.py`)
Gemeinsam mit den Preisdaten.
- Ordner `.cache/` im Projekt, 24 Stunden gültig (Änderungszeit der Datei).
- `refresh=True` ignoriert den Cache.
- Die URL darf eine Funktion sein, die nur bei einem echten Download aufgerufen wird.
  Bei frischem Cache wird das Verzeichnis also nicht abgefragt.
- Der Leser ist austauschbar: `read_json` oder `read_jsonl_gz`.
- Die Datei wird unter festem Namen (`oracle_tags.jsonl.gz`) gecacht, so wie geladen.
- Erst nach erfolgreichem Parsen wird die temporäre Datei per `os.replace` in den
  Cache gelegt; temporäre Datei im Cache-Ordner, im `finally` entfernt.
  Ein beschädigter Cache führt zu erneutem Download.
- `read_jsonl_gz`: zeilenweise, leere Zeilen übersprungen, jede Zeile muss ein
  JSON-Objekt sein, sonst `MtgUtilsError` mit Zeilennummer. Defektes gzip, vorzeitiges
  Ende, kein UTF-8 und Lesefehler werden zu `MtgUtilsError`.

## 4. Index
`TagIndex.build(tag_objects)` ist rein (kein Netz, keine Datei).
- Nur Objekte mit `type == "oracle"` zählen.
- Fehler (`MtgUtilsError`): Objekt ohne `id` oder `slug`; Tagging ohne `oracle_id`;
  kein einziger Oracle-Tag („unerwartete Datei“).
- Umkehrung `oracle_id -> Menge von Tag-IDs`, `oracle_id` klein geschrieben,
  doppelte Taggings zählen einmal.
- `tags_of(oracle_id, include_ancestors=False) -> frozenset[Tag]`: direkte Tags; mit
  `include_ancestors=True` zusätzlich alle Vorfahren über `parent_ids` (Zyklen
  terminieren). Unbekannte `oracle_id`: leere Menge.
- `tag_by_slug(slug) -> Tag | None`, auch über `aliases`. Exakter Treffer; der Slug
  hat bei Kollision Vorrang vor einem Alias.
- `oracle_ids(slug) -> dict[str, bool]`: alle Karten mit dem Tag oder einem Nachfahren
  (über `parent_ids` umgekehrt, Zyklen terminieren); Wert = direkt am Tag selbst getaggt.
  Unbekannter Slug: leeres Ergebnis. Genutzt von der Tag-Ansicht in `serve`.
- `Tag`: frozen dataclass mit `id`, `slug`, `label`.

## 5. Module
    mtg_utils/cache.py     Download und Cache (gemeinsam)
    mtg_utils/tags/
      config.py   Verzeichnis-URL, Typ, Cache-Dateiname
      models.py   Tag
      index.py    TagIndex (ohne Netzwerk)
      bulk.py     URL über das Verzeichnis auflösen, load_index(refresh)

## 6. Tests
Offline, mit kleiner Fixture `tests/fixtures/oracle_tags_sample.jsonl` (die gzip-Datei
entsteht im Test): Cache (frisch, veraltet, `refresh`, beschädigt, ungültiger Download,
URL-Funktion, Leser, keine Temp-Reste), Verzeichnis (Eintrag, fehlender Eintrag oder
Feld, unerwartete Antwort), Index (Umkehrung, Vorfahren, Zyklus, unbekannte ID,
Alias, Nicht-Oracle, Fehlerfälle).

## 7. Nicht im Umfang
Rollen/Whitelist, Decklist-Parser, Kartenabfrage
bei Scryfall, Stand-Datum, eigene Kategorien, Art-Tags.
