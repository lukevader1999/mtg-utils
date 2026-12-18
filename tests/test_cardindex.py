import gzip
import json
from pathlib import Path

import pytest

from mtg_utils import cardindex
from mtg_utils.cardindex import CardIndex
from mtg_utils.errors import MtgUtilsError

DAY = 24 * 60 * 60


def card(name, set_code, number, lang="en", oracle="o1", **extra):
    return {
        "id": f"{set_code}-{number}-{lang}", "oracle_id": oracle, "name": name, "lang": lang, "set": set_code,
        "set_name": f"Set {set_code}", "set_type": "expansion", "released_at": "2024-01-01",
        "collector_number": number, "scryfall_uri": "https://s.test/x", "cardmarket_id": 100 + int(number),
        "unused_field": "dropped", **extra,
    }


ROWS = [
    card("Wrath of God", "dsk", "10", oracle="w"),
    card("Zorn Gottes", "dsk", "10", lang="de", oracle="w", printed_name="Zorn Gottes"),
    card("Fire // Ice", "mh2", "2", oracle="fi"),
    card("Sol Ring", "dsk", "2", oracle="sr"),
    card("Sol Ring", "dsk", "100", oracle="sr"),
    card("Sol Ring", "old", "1", oracle="sr", released_at="1999-01-01"),
    card("Arena Only", "dig", "1", oracle="ao", digital=True),
    card("Japanese", "dsk", "9", lang="ja", oracle="jp"),
]


class Source:
    def __init__(self, rows=ROWS, updated="2026-12-18T00:00:00+00:00"):
        self.rows, self.updated, self.downloads, self.fail = rows, updated, 0, False

    def resolve(self):
        if self.fail:
            raise MtgUtilsError("offline")
        return {"url": "https://bulk.test/all.jsonl.gz", "updated_at": self.updated}

    def download(self, url, target):
        self.downloads += 1
        with gzip.open(target, "wt", encoding="utf-8") as out:
            out.write("\n".join(json.dumps(r) for r in self.rows) + "\n")


class Clock:
    now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def setup(tmp_path):
    source, clock = Source(), Clock()
    index = CardIndex(tmp_path / "cards.sqlite", source.resolve, source.download, clock)
    return index, source, clock


def test_build_keeps_only_en_de_and_known_fields(setup):
    index, source, _ = setup
    assert index.ensure() is True
    assert index.status()["rows"] == 7  # ja fehlt
    assert "unused_field" not in index.by_names(["wrath of god"])["wrath of god"]
    assert not list(index.path.parent.glob("*.tmp"))


def test_queries(setup):
    index, *_ = setup
    index.ensure()
    assert index.by_names(["Sol Ring"])["sol ring"]["set"] == "dsk"  # neuester Druck
    assert index.by_names(["Fire"])["fire"]["name"] == "Fire // Ice"  # Vorderseite
    assert index.by_oracle_ids(["w"])["w"]["lang"] == "en"
    assert index.by_prints([("DSK", "10"), ("dsk", "404")]) .keys() == {("dsk", "10")}
    assert [c["collector_number"] for c in index.set_prints("dsk")] == ["2", "10", "100"]
    assert index.set_prints("dig") == []  # digital
    assert index.by_cardmarket_id(110)["name"] == "Wrath of God"
    assert [s["code"] for s in index.sets()] == ["mh2", "dsk", "old"]
    assert index.sets()[1]["count"] == 3 and index.sets()[1]["name"] == "Set dsk"
    assert [c["name"] for c in index.search_printed("zorn")] == ["Wrath of God"]
    assert index.search_printed("100%") == []


def test_fresh_index_is_not_rebuilt(setup):
    index, source, clock = setup
    index.ensure()
    clock.now += 6 * DAY
    assert index.ensure() is False and source.downloads == 1


def test_expired_but_unchanged_skips_download(setup):
    index, source, clock = setup
    index.ensure()
    clock.now += 8 * DAY
    assert index.ensure() is False and source.downloads == 1
    assert index.ensure() is False  # Datum wurde erneuert: nicht noch einmal fragen
    clock.now += 8 * DAY
    source.updated = "2026-12-30T00:00:00+00:00"
    assert index.ensure() is True and source.downloads == 2


def test_refresh_forces_download(setup):
    index, source, _ = setup
    index.ensure()
    assert index.ensure(refresh=True) is True and source.downloads == 2


def test_miss_rebuild_at_most_once_per_day(setup):
    index, source, clock = setup
    index.ensure()
    source.updated = "2026-12-20T00:00:00+00:00"
    assert index.ensure(on_miss=True) is True
    source.updated = "2026-12-21T00:00:00+00:00"
    clock.now += DAY / 2
    assert index.ensure(on_miss=True) is False
    clock.now += DAY
    assert index.ensure(on_miss=True) is True


def test_offline_keeps_old_index(setup, capsys):
    index, source, clock = setup
    index.ensure()
    clock.now += 8 * DAY
    source.fail = True
    assert index.ensure() is False
    assert index.status()["state"] == "stale" and index.by_names(["sol ring"])
    assert "alter Stand" in capsys.readouterr().err


def test_offline_without_index_raises(setup):
    index, source, _ = setup
    source.fail = True
    with pytest.raises(MtgUtilsError, match="offline"):
        index.ensure()
    assert index.status()["state"] == "error"
    with pytest.raises(MtgUtilsError):
        index.by_names(["x"])


def test_broken_download_keeps_old_index(setup):
    index, source, _ = setup
    index.ensure()
    source.rows = ["not an object"]
    assert index.ensure(refresh=True) is False
    assert index.by_names(["sol ring"])
    assert not list(index.path.parent.glob("*.tmp"))


def test_empty_file_is_rejected(tmp_path):
    with pytest.raises(MtgUtilsError):
        cardindex.build([card("A", "x", "1", lang="ja")], tmp_path / "e.sqlite")


def test_background_start(setup):
    index, *_ = setup
    index.start().join(timeout=10)
    assert index.status()["state"] == "ready"



def test_set_store_uses_index_then_api(setup):
    from mtg_utils.sets import SetStore

    index, *_ = setup
    api_calls = []

    def api_sets():
        api_calls.append("sets")
        return []

    def api_prints(code, extra=""):
        api_calls.append((code, extra))
        return []

    store = SetStore(sets=api_sets, prints=None, index=index)
    store._prints = api_prints  # API-Abruf ersetzen
    store.sets()  # Index fehlt noch -> API
    assert api_calls == ["sets"]
    index.ensure()
    store = SetStore(sets=api_sets, index=index)
    assert [s.code for s in store.sets()] == ["mh2", "dsk", "old"]
    _, prints = store.prints("dsk")
    assert [p.number for p in prints] == ["2", "10", "100"] and api_calls == ["sets"]


# --- indexed.py: Index zuerst, API für den Rest ---------------------------------------------------

from mtg_utils import franchises, indexed  # noqa: E402
from mtg_utils.cards import Card  # noqa: E402
from mtg_utils.names import match_key  # noqa: E402


def full(name, set_code, number, **extra):
    return card(name, set_code, number, type_line="Sorcery", color_identity=["W"], colors=["W"],
                oracle_text="Text", rarity="rare", **extra)


@pytest.fixture
def ready(setup):
    index, source, _ = setup
    source.rows = [
        full("Wrath of God", "old", "1", oracle="w", released_at="1999-01-01"),
        full("Wrath of God", "pro", "2", oracle="w", promo=True, released_at="2025-01-01"),
        full("Wrath of God", "dsk", "3", oracle="w", digital=True, released_at="2026-01-01"),
        full("Fire // Ice", "mh2", "4", oracle="fi"),
    ]
    index.ensure()
    return index


def test_best_print_prefers_paper_non_promo(ready):
    assert ready.by_oracle_ids(["w"])["w"]["set"] == "old"


def test_cards_from_index_and_api_for_misses(ready):
    api = []

    def fallback(names):
        api.append(list(names))
        return {match_key(n): Card(n, "Land", "u") for n in names}

    fetch = indexed.cards(ready, fallback)
    found = fetch(["Wrath of God", "Fire", "Nonexistent"])
    assert set(found) == {"wrath of god", "fire", "nonexistent"} and api == [["Nonexistent"]]


def test_cards_all_from_api_while_index_missing(tmp_path):
    api = []
    empty = CardIndex(tmp_path / "none.sqlite")

    def fallback(names):
        api.append(list(names))
        return {}

    indexed.cards(empty, fallback)(["A"])
    assert api == [["A"]]


def test_named_and_prints_and_oracles(ready):
    assert indexed.named(ready, lambda q: 1 / 0)("wrath of god").name == "Wrath of God"
    fetched = indexed.prints(ready, lambda keys: {})([("old", "1"), ("zzz", "9")])
    assert list(fetched) == [("old", "1")] and fetched[("old", "1")]["set"] == "old"
    oracle = indexed.oracles(ready, lambda keys: {})([("w",)])
    assert oracle[("w",)]["name"] == "Wrath of God"


def test_franchise_filters_run_locally(setup, monkeypatch):
    index, source, _ = setup
    source.rows = [card("A", "sld", str(n), oracle=f"o{n}") for n in (5, 6, 7, 20, 7001)]
    index.ensure()
    for f in franchises.FRANCHISES:
        assert franchises.collector_ranges(f.query.lower()) == list(f.ranges)
    assert franchises.collector_ranges("flavor:avatar") is None
    assert franchises.collector_ranges("(cn>=5 cn<=6) OR cn:20") == [(5, 6), (20, 20)]
    from mtg_utils import sets
    from mtg_utils.sets import SetStore

    monkeypatch.setattr(sets, "fetch_prints", lambda *a: 1 / 0)  # die API darf nicht gefragt werden
    store = SetStore(sets=lambda: [], index=index)
    _, prints = store.prints("sld", extra="(cn>=5 cn<=6) OR cn:20")
    assert [p.number for p in prints] == ["5", "6", "20"]


def test_best_print_prefers_standard_over_special_treatments(setup):
    index, source, _ = setup
    source.rows = [
        full("The One Ring", "ltr", "246", oracle="ring", promo_types=["universesbeyond"], released_at="2023-06-23"),
        full("The One Ring", "ltr", "697", oracle="ring", frame_effects=["showcase", "legendary"],
             promo_types=["boosterfun", "scroll"], released_at="2023-11-03"),
        full("The One Ring", "ltr", "380", oracle="ring", frame_effects=["extendedart"], released_at="2023-06-23"),
        full("The One Ring", "ltr", "748", oracle="ring", full_art=True, border_color="borderless", released_at="2023-11-03"),
    ]
    index.ensure()
    assert index.by_oracle_ids(["ring"])["ring"]["collector_number"] == "246"
    assert index.by_names(["The One Ring"])["the one ring"]["collector_number"] == "246"
