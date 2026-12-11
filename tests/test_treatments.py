import json
from datetime import date
from pathlib import Path

import pytest

from mtg_utils import sets, treatments
from mtg_utils.collection import moxfield
from mtg_utils.collection.models import Collection
from mtg_utils.errors import MtgUtilsError
from mtg_utils.prices.catalog import parse_price_guide
from mtg_utils.prices.models import PriceGuide, ProductPrice
from mtg_utils.sets import Print, SetInfo, SetStore
from mtg_utils.tags.index import TagIndex
from mtg_utils.web import api
from mtg_utils.web.app import App
from mtg_utils.web.source import CollectionSource, PriceSource
from mtg_utils.web.store import Store


@pytest.fixture
def index():
    sample = Path(__file__).parent / "fixtures" / "oracle_tags_sample.jsonl"
    return TagIndex.build([json.loads(l) for l in sample.read_text(encoding="utf-8").splitlines() if l.strip()])


def card(name="Sol Ring", number="1", **kwargs):
    return Print(name, "tst", number, "rare", cardmarket_id=kwargs.pop("cardmarket_id", 0),
                 finishes=kwargs.pop("finishes", ("nonfoil", "foil")), **kwargs)


def test_keys_plain_and_treatments():
    assert treatments.keys_of(card()) == ("normal",)
    assert treatments.keys_of(card(promo_types=("boosterfun",))) == ("normal",)
    assert treatments.keys_of(card(frame_effects=("legendary", "showcase"))) == ("showcase",)
    assert treatments.keys_of(card(border="borderless", full_art=True)) == ("borderless",)
    assert treatments.keys_of(card(full_art=True, border="black")) == ("fullart",)
    many = card(border="borderless", frame_effects=("showcase", "inverted"), promo_types=("boosterfun", "surgefoil"),
                finishes=("etched",))
    assert treatments.keys_of(many) == ("showcase", "inverted", "borderless", "etched", "surgefoil")


def test_overview_order_and_labels():
    prints = [card(promo_types=("galaxyfoil",)), card(), card(frame_effects=("showcase",)),
              card(frame_effects=("showcase",)), card(promo_types=("zzz_new_thing",))]
    result = treatments.overview(prints)
    assert [(t["key"], t["count"]) for t in result] == [
        ("normal", 1), ("showcase", 2), ("galaxyfoil", 1), ("zzz_new_thing", 1)]
    assert result[2]["label"] == "Galaxy Foil" and result[3]["label"] == "Zzz New Thing"


def test_price_guide_reads_foil_prices():
    guide = parse_price_guide({"createdAt": "2026-12-05T00:53:03+0100", "priceGuides": [
        {"idProduct": 1, "low": 0.5, "trend": 0.84, "low-foil": 1.0, "trend-foil": 2.5}]})
    assert guide.prices[1] == ProductPrice(0.5, 0.84, 1.0, 2.5)


GUIDE = PriceGuide(date(2026, 12, 5), {
    1: ProductPrice(0.5, 0.84, 1.0, 2.5),
    2: ProductPrice(0.0, None, 3.0, 4.0),
})


def test_prices_main_finish():
    both, only_foil, only_plain, nothing = (
        card(cardmarket_id=1), card(cardmarket_id=1, finishes=("foil",)),
        card(cardmarket_id=1, finishes=("nonfoil",)), card(cardmarket_id=99))
    assert api._prices(both, GUIDE) == (
        {"low": 0.5, "trend": 0.84, "foil": False}, {"low": 1.0, "trend": 2.5, "foil": True})
    assert api._prices(only_foil, GUIDE) == ({"low": 1.0, "trend": 2.5, "foil": True}, None)
    assert api._prices(only_plain, GUIDE) == ({"low": 0.5, "trend": 0.84, "foil": False}, None)
    assert api._prices(nothing, GUIDE) == (None, None)
    # Preis 0 oder fehlend zählt nicht
    assert api._prices(card(cardmarket_id=2, finishes=("nonfoil",)), GUIDE)[0] == {
        "low": None, "trend": None, "foil": False}


CSV = ('"Count","Name","Edition","Foil","Collector Number","Proxy"\n'
       '"1","Sol Ring","tst","","0001","False"\n"2","Sol Ring","tst","foil","1","False"\n'
       '"1","Sol Ring","old","","5","False"\n"1","Fake","tst","","9","True"\n')


def test_parse_prints():
    assert moxfield.parse_prints(CSV) == {("tst", "1"): 3, ("old", "5"): 1}
    assert moxfield.parse_prints(CSV, include_proxies=True)[("tst", "9")] == 1


def test_build_treatments_with_and_without_owned():
    prints = [card(cardmarket_id=1), card(number="2", cardmarket_id=2, frame_effects=("showcase",)),
              card("Other", "3")]
    plain = api.build_treatments(SetInfo("tst", "Test", "2026-01-01"), "tst", 123.0, prints, GUIDE)
    assert plain["owned_known"] is False and "owned" not in plain["cards"][0]
    assert plain["set"]["name"] == "Test" and plain["price_date"] == "2026-12-05"
    assert [t["key"] for t in plain["treatments"]] == ["normal", "showcase"]
    assert plain["cards"][0]["cardmarket_uri"].endswith("idProduct=1")
    assert plain["cards"][2]["cardmarket_uri"] is None and plain["cards"][2]["price"] is None

    names = Collection()
    names.add("Sol Ring", 3)
    data = api.build_treatments(None, "tst", 1.0, prints, GUIDE, moxfield.parse_prints(CSV), names)
    assert data["owned_known"] and data["set"]["name"] == "TST"
    assert data["cards"][0]["owned"] == {"print": 3, "any": 3}
    assert data["cards"][1]["owned"] == {"print": 0, "any": 3}  # andere Nummer, gleiche Karte
    assert data["cards"][2]["owned"] == {"print": 0, "any": 0}


def test_set_code_is_checked():
    assert sets.check_code(" BLB ") == "blb"
    for bad in ("", "a", "toolongcode", "b/b", "../x"):
        with pytest.raises(MtgUtilsError):
            sets.check_code(bad)


def test_print_parsing():
    raw = {"name": "A // B", "set": "TST", "collector_number": "12★", "rarity": "mythic", "scryfall_uri": "https://x/y?utm_source=z",
           "cardmarket_id": 77, "border_color": "borderless", "frame_effects": ["showcase"], "finishes": ["foil"],
           "card_faces": [{"type_line": "T", "mana_cost": "{1}", "image_uris": {"small": "s1", "normal": "n1"}},
                          {"image_uris": {"small": "s2", "normal": "n2"}}]}
    p = sets._print(raw)
    assert (p.set, p.number, p.cardmarket_id, p.url) == ("tst", "12★", 77, "https://x/y")
    assert (p.image_normal, p.image_back_normal, p.mana_cost, p.type_line) == ("n1", "n2", "{1}", "T")
    assert p.frame_effects == ("showcase",) and p.promo_types == ()
    with pytest.raises(MtgUtilsError):
        sets._print({"name": "x"})


def test_set_store_caches_on_disk(tmp_path):
    calls = []

    def fetch(code):
        calls.append(code)
        return [card(frame_effects=("showcase",))]

    store = SetStore(tmp_path, sets=lambda: [SetInfo("tst", "Test")], prints=fetch)
    saved, first = store.prints("TST")
    store.prints("tst")
    assert SetStore(tmp_path, prints=fetch).prints("tst")[1] == first  # nach Neustart von der Festplatte
    assert calls == ["tst"]
    store.prints("tst", refresh=True)
    assert calls == ["tst", "tst"]
    assert json.loads((tmp_path / "set_tst.json").read_text(encoding="utf-8"))["data"][0]["name"] == "Sol Ring"
    assert store.sets()[0].code == "tst"
    expired = SetStore(tmp_path, prints=fetch, max_age=-1)
    expired.prints("tst")
    assert len(calls) == 3


def test_price_source_reloads_only_when_asked_or_old():
    loads = []

    def load(refresh):
        loads.append(refresh)
        return GUIDE

    source = PriceSource(refresh=True, load=load)
    source(); source()
    source(refresh=True)
    assert loads == [True, True]


@pytest.fixture
def app(tmp_path, index):
    csv_dir = tmp_path / "csv"
    csv_dir.mkdir()
    (csv_dir / "c.csv").write_text(CSV, encoding="utf-8")
    store = SetStore(tmp_path / "sets", sets=lambda: [SetInfo("tst", "Test", "2026-01-01")],
                     prints=lambda code: [card(cardmarket_id=1)] if code == "tst" else [])
    return App(index, lambda names: {}, Store(tmp_path / "web"), CollectionSource(folder=csv_dir),
               sets=store, prices=PriceSource(load=lambda refresh: GUIDE))


def test_routes(app):
    status, body = app.handle("GET", "/api/sets")
    assert status == 200 and body["sets"][0]["code"] == "tst"
    status, body = app.handle("GET", "/api/sets/tst/treatments")
    assert status == 200 and body["cards"][0]["price"]["trend"] == 0.84 and not body["owned_known"]
    status, body = app.handle("GET", "/api/sets/tst/treatments?owned=1")
    assert status == 200 and body["cards"][0]["owned"] == {"print": 3, "any": 4}
    assert app.handle("GET", "/api/sets/nix/treatments")[0] == 404
    assert app.handle("GET", "/api/sets/../treatments")[0] in (400, 404)
    assert app.handle("GET", "/api/sets/b!/treatments")[0] == 400


def test_routes_without_config(tmp_path, index):
    bare = App(index, lambda names: {}, Store(tmp_path))
    assert bare.handle("GET", "/api/sets")[0] == 400
    assert bare.handle("GET", "/api/sets/tst/treatments")[0] == 400


def test_treatment_blacklist(app):
    assert app.handle("GET", "/api/treatments/blacklist") == (200, {"keys": []})
    status, body = app.handle("PUT", "/api/treatments/blacklist", {"keys": ["showcase", "inverted", "showcase"]})
    assert status == 200 and body == {"keys": ["showcase", "inverted"]}
    assert app.handle("GET", "/api/treatments/blacklist")[1] == body
    assert app.handle("PUT", "/api/treatments/blacklist", {"keys": "x"})[0] == 400
    assert app.handle("PUT", "/api/treatments/blacklist", {})[0] == 400
    assert app.handle("PUT", "/api/treatments/blacklist", {"keys": []})[1] == {"keys": []}
