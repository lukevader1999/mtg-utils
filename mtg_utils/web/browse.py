"""Karten zum Durchsuchen: die eigene Sammlung (je Druck und Ausführung ein Eintrag) und alle
Karten eines Tags, jeweils mit Preis und Tags.

Die Kartendaten je Druck kommen von Scryfall (gesendet werden Set-Code und Sammlernummer),
die Preise aus dem Cardmarket Price Guide.
"""

import json
import os
import tempfile
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from .. import cards, scryfall
from ..collection.models import Collection, CollectionRow
from ..errors import MtgUtilsError
from ..names import match_key
from ..prices import pricing
from ..prices.catalog import Catalog
from ..prices.models import PriceGuide
from ..tags.index import TagIndex
from . import api
from .lookup import Fetch

MAX_AGE_SECONDS = 7 * 24 * 60 * 60  # Preise kommen getrennt, die Kartendaten ändern sich kaum

PrintKey = tuple[str, ...]  # (Set-Code, Sammlernummer) oder (oracle_id,)


def _print_data(data: Any) -> dict[str, Any]:
    """Antwort von Scryfall -> die Felder, die die Oberfläche braucht."""
    card = cards._card(data)
    try:
        faces = data.get("card_faces") or [{}]
        colors = data.get("colors")
        if colors is None:
            colors = [c for face in faces for c in face.get("colors") or ()]
        text = data.get("oracle_text")
        if text is None:
            text = "\n//\n".join(str(face.get("oracle_text") or "") for face in faces)
        return {
            **api.card_json(card),
            "oracle_id": card.oracle_id,
            "color_identity": card.color_identity,
            "colors": "".join(c for c in "WUBRG" if c in colors),
            "oracle_text": text,
            "set": str(data["set"]).lower(),
            "set_name": str(data.get("set_name") or ""),
            "number": str(data["collector_number"]),
            "released": str(data.get("released_at") or ""),
            "rarity": str(data.get("rarity") or ""),
            "cardmarket_id": int(data.get("cardmarket_id") or 0),
        }
    except (KeyError, TypeError, AttributeError, ValueError):
        raise MtgUtilsError("Scryfall: unerwartete Antwort.") from None


def fetch_prints(keys: list[PrintKey]) -> dict[PrintKey, dict[str, Any]]:
    """Höchstens `scryfall.BATCH_SIZE` Drucke; unbekannte fehlen im Ergebnis."""
    response = scryfall.request_json(
        scryfall.SCRYFALL_URL, {"identifiers": [{"set": s, "collector_number": n} for s, n in keys]}
    )
    if not isinstance(response, dict) or not isinstance(response.get("data"), list):
        raise MtgUtilsError("Scryfall: unerwartete Antwort.")
    found = [_print_data(item) for item in response["data"]]
    return {(p["set"], p["number"].lower()): p for p in found}


def fetch_oracles(keys: list[PrintKey]) -> dict[PrintKey, dict[str, Any]]:
    """Höchstens `scryfall.BATCH_SIZE` Karten nach oracle_id (Scryfall wählt den Druck)."""
    response = scryfall.request_json(scryfall.SCRYFALL_URL, {"identifiers": [{"oracle_id": k[0]} for k in keys]})
    if not isinstance(response, dict) or not isinstance(response.get("data"), list):
        raise MtgUtilsError("Scryfall: unerwartete Antwort.")
    found = [_print_data(item) for item in response["data"]]
    return {(p["oracle_id"].lower(),): p for p in found if p["oracle_id"]}


class PrintLookup:
    """Drucke (oder Karten nach oracle_id) mit Zwischenspeicher im Speicher und auf der Festplatte."""

    def __init__(
        self,
        cache_path: Path | None = None,
        fetch: Callable[[list[PrintKey]], dict[PrintKey, dict[str, Any]]] = fetch_prints,
        max_age: float = MAX_AGE_SECONDS,
        refresh: bool = False,
        delay: float = scryfall.DELAY_SECONDS,
    ) -> None:
        self._delay = delay
        self._path, self._fetch, self._max_age = cache_path, fetch, max_age
        self._known: dict[str, dict[str, Any]] = {}  # "set/nummer" -> {"saved", "print"}
        self._lock = threading.Lock()
        if cache_path and not refresh:
            try:
                entries = json.loads(cache_path.read_text(encoding="utf-8"))
                now = time.time()
                self._known = {k: e for k, e in entries.items() if now - e["saved"] < max_age}
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                pass

    def _store(self) -> None:
        if not self._path:
            return
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            handle, temp_name = tempfile.mkstemp(dir=self._path.parent, suffix=".tmp")
            temp = Path(temp_name)
            try:
                with os.fdopen(handle, "w", encoding="utf-8") as file:
                    json.dump(self._known, file, ensure_ascii=False)
                os.replace(temp, self._path)
            finally:
                temp.unlink(missing_ok=True)
        except OSError:
            pass  # der Zwischenspeicher ist nur eine Beschleunigung

    def __call__(self, keys: Iterable[PrintKey]) -> dict[PrintKey, dict[str, Any]]:
        keys = list(dict.fromkeys(keys))
        with self._lock:  # gleichzeitige Anfragen fragen Scryfall nicht doppelt
            missing = [k for k in keys if "/".join(k) not in self._known]
            try:
                for start in range(0, len(missing), scryfall.BATCH_SIZE):
                    if start and self._delay:
                        time.sleep(self._delay)
                    found = self._fetch(missing[start : start + scryfall.BATCH_SIZE])
                    now = time.time()
                    self._known.update({"/".join(k): {"saved": now, "print": p} for k, p in found.items()})
            finally:
                if missing:
                    self._store()
            return {k: self._known[n]["print"] for k in keys if (n := "/".join(k)) in self._known}


def _price(cardmarket_id: int, foil: bool, guide: PriceGuide) -> float | None:
    entry = guide.prices.get(cardmarket_id)
    if entry is None:
        return None
    value = entry.trend_foil if foil else entry.trend
    return float(value) if value and value > 0 else None


def build(
    rows: list[CollectionRow], prints: PrintLookup, lookup: Fetch, guide: PriceGuide, index: TagIndex
) -> dict[str, Any]:
    """Karten im Format von `api.assemble` (`cards`, `tags`), je Druck und Ausführung eine."""
    merged: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for row in rows:
        key = (row.set, row.number.lower(), row.finish, "" if row.set and row.number else match_key(row.name))
        entry = merged.setdefault(key, {
            "name": row.name, "count": 0, "languages": [], "modified": "", "paid": 0.0, "paid_count": 0})
        entry["count"] += row.count
        if row.language and row.language not in entry["languages"]:
            entry["languages"].append(row.language)
        entry["modified"] = max(entry["modified"], row.modified)
        if row.purchase_price is not None:
            entry["paid"] += row.purchase_price * row.count
            entry["paid_count"] += row.count

    found = prints([(s, n) for s, n, _, _ in merged if s and n])
    # Drucke, die Scryfall so nicht kennt, werden wenigstens über den Namen gefunden
    unmatched = [e["name"] for (s, n, _, _), e in merged.items() if (s, n) not in found]
    by_name = lookup(unmatched) if unmatched else {}

    result: list[dict[str, Any]] = []
    oracle_ids: list[str] = []
    unknown: list[str] = []
    for (code, number, finish, _), entry in merged.items():
        data = found.get((code, number))
        if data is None:
            card = by_name.get(match_key(entry["name"]))
            if card is None:
                unknown.append(entry["name"])
                continue
            data = {**api.card_json(card), "oracle_id": card.oracle_id, "color_identity": card.color_identity,
                    "colors": card.color_identity, "oracle_text": "", "set": code, "set_name": "",
                    "number": number, "released": "", "rarity": "", "cardmarket_id": 0}
        card_id = len(result)
        oracle_id = data["oracle_id"]
        result.append({
            **{k: v for k, v in data.items() if k not in ("oracle_id", "cardmarket_id")},
            "id": card_id,
            "copies": entry["count"],
            "finish": finish,
            "languages": entry["languages"],
            "modified": entry["modified"],
            "paid": round(entry["paid"] / entry["paid_count"], 2) if entry["paid_count"] else None,
            "price": _price(data["cardmarket_id"], finish != "", guide),
        })
        oracle_ids.append(oracle_id)

    return {"cards": result, "tags": _tag_list(oracle_ids, index), "unknown": sorted(set(unknown)),
            "price_date": guide.created.isoformat()}


def _tag_list(oracle_ids: list[str], index: TagIndex) -> list[dict[str, Any]]:
    """Tags der Karten (Position in der Liste = `id`), direkt und über Eltern-Tags."""
    members: dict[tuple[str, str], list[dict[str, Any]]] = {}
    labels: dict[tuple[str, str], str] = {}
    for card_id, oracle_id in enumerate(oracle_ids):
        if not oracle_id:
            continue
        own = index.tags_of(oracle_id)
        for tag in index.tags_of(oracle_id, include_ancestors=True):
            kind = "direct" if tag in own else "inherited"
            labels[(kind, tag.slug)] = tag.label
            members.setdefault((kind, tag.slug), []).append({"id": card_id})
    return [{"slug": slug, "label": labels[(kind, slug)], "kind": kind, "cards": members[(kind, slug)]}
            for kind, slug in sorted(members, key=lambda k: (k[0], labels[k].casefold()))]


def build_tag(
    slug: str, index: TagIndex, oracles: PrintLookup, guide: PriceGuide, catalog: Catalog,
    owned: Collection | None, own: api.OwnFetch | None = None,
) -> dict[str, Any]:
    """Alle Karten mit dem Tag (oder einem Kind-Tag), mit Besitz; Druck und Preis: der eigene (`own`), sonst der günstigste."""
    tag = index.tag_by_slug(slug)
    if tag is None:
        raise MtgUtilsError(f"Unbekannter Tag „{slug}“.")
    tagged = index.oracle_ids(tag.slug)
    found = oracles([(oracle_id,) for oracle_id in sorted(tagged)])
    prints = own(data["name"] for data in found.values()) if own else {}
    result: list[dict[str, Any]] = []
    oracle_ids: list[str] = []
    for (oracle_id,), data in sorted(found.items(), key=lambda item: item[1]["name"]):
        match = catalog.find(data["name"])
        prices = [guide.prices[i] for i in match.product_ids if i in guide.prices] if match else []
        printed = prints.get(match_key(data["name"]))
        shown = {**data, **{k: printed[k] for k in ("set", "set_name", "number", "released", "rarity") if k in printed}} \
            if printed else data
        result.append(api.printed_entry({
            **{k: v for k, v in shown.items() if k not in ("oracle_id", "cardmarket_id")},
            "id": len(result),
            "copies": 1,
            "direct": tagged[oracle_id],
            "owned": None if owned is None else owned.amount(data["name"]),
            "price": pricing.minimum(p.trend for p in prices),
        }, printed, (catalog, guide)))
        oracle_ids.append(oracle_id)
    return {
        "tag": {"slug": tag.slug, "label": tag.label,
                "search_uri": f"https://scryfall.com/search?order=edhrec&q=otag%3A{tag.slug}"},
        "cards": result,
        "tags": _tag_list(oracle_ids, index),
        "missing": len(tagged) - len(found),
        "owned_known": owned is not None,
        "price_date": guide.created.isoformat(),
    }
