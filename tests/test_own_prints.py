"""Karten im Besitz erscheinen in allen Ansichten im eigenen Druck."""

from datetime import date
from types import SimpleNamespace

import pytest

from mtg_utils import edhrec
from mtg_utils.cards import Card
from mtg_utils.collection import prints
from mtg_utils.collection.models import CollectionRow
from mtg_utils.deck import edit
from mtg_utils.errors import MtgUtilsError
from mtg_utils.names import match_key
from mtg_utils.prices.catalog import Catalog
from mtg_utils.prices.models import PriceGuide, ProductPrice
from mtg_utils.tags.index import TagIndex
from mtg_utils.web.app import App
from mtg_utils.web.own_prints import OwnPrints
from mtg_utils.web.source import CollectionSource
from mtg_utils.web.store import Store


def row(name, count, code, number, finish=""):
    return CollectionRow(name, count, code, number, finish)


def printed(code, number, released="2020", market=0):
    return {"images": {"small": "s", "normal": f"{code}-{number}"}, "images_back": None, "scryfall_uri": f"https://s/{code}/{number}",
            "set": code, "set_name": code, "number": number, "released": released, "rarity": "", "cardmarket_id": market}


def test_ranking():
    found = prints.by_name([row("Wrath", 1, "a", "1"), row("Wrath", 2, "b", "2", "foil"), row("wrath", 2, "b", "2"),
                            row("Wrath", 1, "a", "1"), row("Wrath", 9, "", "")])["wrath"]
    assert sum(p.count for p in found) == 6
    groups = prints.ranked(found)
    assert [[(p.set, p.finish) for p in g] for g in groups] == [[("b", "")], [("a", "")]]  # Gleichstand: Non-Foil


def own(rows, known, calls=None):
    def lookup(keys):
        if calls is not None:
            calls.append(list(keys))
        return {k: known[k] for k in keys if k in known}
    return OwnPrints(lambda: ("c.csv", rows), lookup)


def test_most_copies_then_newest():
    known = {("a", "1"): printed("a", "1", "2010"), ("b", "2"): printed("b", "2", "2022"), ("c", "3"): printed("c", "3", "2025")}
    rows = [row("Wrath", 2, "a", "1"), row("Wrath", 2, "b", "2", "foil"), row("Wrath", 1, "c", "3")]
    got = own(rows, known)(["Wrath", "Fremd"])
    assert set(got) == {"wrath"} and got["wrath"]["set"] == "b" and got["wrath"]["foil"] and got["wrath"]["own"]


def test_unknown_print_falls_back_and_is_asked_once():
    calls = []
    source = own([row("Wrath", 2, "x", "1"), row("Wrath", 1, "a", "1"), row("Bolt", 1, "x", "9")], {("a", "1"): printed("a", "1")}, calls)
    assert source(["Wrath", "Bolt"])["wrath"]["set"] == "a" and "bolt" not in source(["Bolt"])
    calls.clear()
    source(["Wrath", "Bolt"])
    assert calls == [[("a", "1")]]


def test_errors_leave_the_standard_print():
    def broken(*args):
        raise MtgUtilsError("weg")

    assert OwnPrints(broken, lambda keys: {})(["Wrath"]) == {}
    assert OwnPrints(lambda: ("c", [row("Wrath", 1, "a", "1")]), broken)(["Wrath"]) == {}
    assert OwnPrints()(["Wrath"]) == {} and OwnPrints().listed("Wrath") == []


def test_add_with_printing():
    assert edit.add("1 A\n", "Wrath", ("c21", "263", "foil")) == "1 A\n1 Wrath (C21) 263 *F*\n"
    assert edit.add("1 Wrath (M11) 1\n", "Wrath", ("c21", "263", "")) == "2 Wrath (M11) 1\n"
    head = '"Count","Name","Edition","Collector Number","Foil"\n'
    assert edit.add(head, "Wrath", ("c21", "263", "etched")) == head + '"1","Wrath","c21","263","etched"\n'


CARDS = {n: Card(n, t, "u", "oid-" + n, image_normal="standard") for n, t in (
    ("Boss", "Legendary Creature"), ("Wrath", "Sorcery"), ("Bolt", "Instant"), ("Tower", "Land"))}
CSV = '"Count","Name","Edition","Collector Number","Foil"\n"1","Wrath","c21","263","foil"\n"1","Tower","c21","5",""\n'


@pytest.fixture
def app(tmp_path):
    (tmp_path / "c.csv").write_text(CSV, encoding="utf-8")
    known = {("c21", "263"): printed("c21", "263", market=1), ("m11", "1"): printed("m11", "1", market=2),
             ("c21", "5"): printed("c21", "5", market=3)}
    guide = PriceGuide(date(2026, 1, 1), {1: ProductPrice(1, 5.0, 1, 9.0), 2: ProductPrice(1, 2.0), 3: ProductPrice(1, 4.0), 4: ProductPrice(1, 1.0)})
    page = {"container": {"json_dict": {"cardlists": [{"tag": "sorceries", "cardviews": [
        {"name": n, "lift": 1, "synergy": 0, "num_decks": 1, "potential_decks": 2} for n in ("Wrath", "Bolt")]}]}}}
    land = SimpleNamespace(card=CARDS["Tower"], family="fetch", colors="WU", legal=None, cardmarket_id=0, produced="")
    return App(
        TagIndex(), lambda names: {match_key(n): CARDS[n] for n in names if n in CARDS}, Store(tmp_path / "web"),
        CollectionSource(folder=tmp_path), named=lambda text: CARDS[text.title()],
        edhrec=edhrec.EdhrecStore(tmp_path / "e", lambda slug: page), prices=lambda refresh: guide,
        catalog=lambda refresh: Catalog([(2, "Wrath"), (4, "Wrath"), (4, "Tower")]),
        print_lookup=lambda keys: {k: known[k] for k in keys if k in known},
        lands=SimpleNamespace(cards=lambda: [land]), find_cards=lambda q, colors, page: ([CARDS["Wrath"], CARDS["Bolt"]], False))


def check_own(card):
    assert card["images"]["normal"] == "c21-263" and card["foil"] and card["price"] == 9.0
    assert card["print"] == {"set": "c21", "number": "263", "own": True} and card["scryfall_uri"] == "https://s/c21/263"
    assert card["owned_prints"] == [{"set": "c21", "number": "263", "finish": "foil", "count": 1}]


def test_every_view_shows_the_own_print(app):
    deck = app.handle("POST", "/api/decks", {"text": "1 Boss\n1 Wrath\n1 Tower", "commander": "Boss"})[1]
    url = f"/api/decks/{deck['id']}"

    def wrath(data):
        return next(c for c in data["cards"] if c["name"] == "Wrath")

    app.handle("PUT", url, {"sideboard": "1 Wrath"})
    for data in (deck["data"], app.handle("GET", url + "/sideboard")[1]["data"], app.handle("GET", url + "/edhrec")[1]["data"],
                 app.handle("GET", url + "/collection?with_deck=1")[1], app.handle("GET", url + "/cardsearch?q=x")[1]["data"]):
        check_own(wrath(data))
    check_own(app.handle("GET", "/api/card?name=Wrath")[1])
    missing = next(c for c in app.handle("GET", url + "/edhrec")[1]["data"]["cards"] if c["name"] == "Bolt")
    assert missing["images"]["normal"] == "standard" and "print" not in missing and missing["owned_prints"] == []

    lands = app.handle("GET", f"/api/lands?deck={deck['id']}")[1]
    assert lands["cards"][0]["images"]["normal"] == "c21-5" and lands["cards"][0]["price"] == 1.0  # Katalog: günstigster Preis
    assert lands["deck"]["lands_all"][0]["images"]["normal"] == "c21-5" and lands["deck"]["lands_all"][0]["price"] == 4.0


def test_deck_printing_wins(app):
    card = app.handle("POST", "/api/decks", {"text": "1 Wrath (M11) 1"})[1]["data"]["cards"][0]
    assert card["images"]["normal"] == "m11-1" and card["price"] == 2.0 and not card["print"]["own"]
    unknown = app.handle("POST", "/api/decks", {"text": "1 Wrath (ZZZ) 1"})[1]["data"]["cards"][0]
    assert unknown["images"]["normal"] == "standard"


def test_added_card_gets_the_own_print(app):
    deck = app.handle("POST", "/api/decks", {"commander": "Boss"})[1]
    for name in ("Wrath", "Bolt"):
        body = app.handle("POST", f"/api/decks/{deck['id']}/cards", {"name": name, "action": "add", "list": "main"})[1]
    assert body["text"] == "1 Boss\n1 Wrath (C21) 263 *F*\n1 Bolt\n"
