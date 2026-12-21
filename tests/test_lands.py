import json
from pathlib import Path

import pytest

from mtg_utils import lands
from mtg_utils.cardindex import CardIndex
from mtg_utils.cards import Card
from mtg_utils.collection.models import Collection
from mtg_utils.names import match_key
from mtg_utils.tags.index import TagIndex
from mtg_utils.web import api
from mtg_utils.web.app import App
from mtg_utils.web.store import Store

SAMPLE = Path(__file__).parent / "fixtures" / "oracle_tags_sample.jsonl"


def land(name, type_line, text, identity, **extra):
    return {
        "name": name, "oracle_id": f"o-{name}", "type_line": type_line, "oracle_text": text,
        "color_identity": list(identity), "scryfall_uri": f"https://scryfall.com/card/x/{name}",
        "released_at": "2020-01-01", "cardmarket_id": 7, **extra,
    }


SHOCK = "({T}: Add {W} or {U}.)\nAs Hallowed Fountain enters, you may pay 2 life. If you don't, it enters tapped."
FETCH = "{T}, Pay 1 life, Sacrifice this land: Search your library for an Island or Swamp card, put it onto the battlefield, then shuffle."
CASES = [
    (land("Hallowed Fountain", "Land — Plains Island", SHOCK, "WU"), ("shock", "WU")),
    (land("Polluted Delta", "Land", FETCH, ""), ("fetch", "UB")),
    (land("Underground Sea", "Land — Island Swamp", "({T}: Add {U} or {B}.)", "UB"), ("original", "UB")),
    (land("Ketria Triome", "Land — Mountain Forest Island",
          "({T}: Add {G}, {U}, or {R}.)\nKetria Triome enters tapped.\nCycling {3}", "GUR"), ("triome", "URG")),
    (land("Glacial Fortress", "Land", "Glacial Fortress enters tapped unless you control a Plains or an Island.\n{T}: Add {W} or {U}.", "WU"),
     ("check", "WU")),
    (land("Seachrome Coast", "Land", "Seachrome Coast enters tapped unless you control two or fewer other lands.\n{T}: Add {W} or {U}.", "WU"),
     ("fast", "WU")),
    (land("Deserted Beach", "Land", "Deserted Beach enters tapped unless you control two or more other lands.\n{T}: Add {W} or {U}.", "WU"),
     ("slow", "WU")),
    (land("Adarkar Wastes", "Land", "{T}: Add {C}.\n{T}: Add {W} or {U}. Adarkar Wastes deals 1 damage to you.", "WU"), ("pain", "WU")),
    (land("Temple of Deceit", "Land", "Temple of Deceit enters tapped.\nWhen Temple of Deceit enters, scry 1.\n{T}: Add {U} or {B}.", "UB"),
     ("scry", "UB")),
    (land("Tranquil Cove", "Land", "Tranquil Cove enters tapped.\nWhen Tranquil Cove enters, you gain 1 life.\n{T}: Add {W} or {U}.", "WU"),
     ("gain", "WU")),
    (land("Turbulent Shore", "Land", "Turbulent Shore enters tapped.\n{T}: Add {W} or {U}.", "WU"), ("tapland", "WU")),
    (land("Glacial Floodplain", "Snow Land — Plains Island", "Glacial Floodplain enters tapped.\n({T}: Add {W} or {U}.)", "WU"),
     ("snowdual", "WU")),
    (land("Thriving Isle", "Land", "Thriving Isle enters tapped.\nAs Thriving Isle enters, choose a color other than blue.\n{T}: Add {U} or one mana of the chosen color.", "U"), ("thriving", "U")),
    (land("Plains", "Basic Land — Plains", "({T}: Add {W}.)", "W"), None),
    (land("Command Tower", "Land", "{T}: Add one mana of any color in your commander's color identity.", ""), None),
    (land("Evolving Wilds", "Land", "{T}, Sacrifice this land: Search your library for a basic land card, put it onto the battlefield tapped, then shuffle.", ""),
     None),
    (land("Dryad Arbor", "Land Creature — Forest Dryad", "", "G"), None),
    ({"name": "Wrath", "type_line": "Sorcery", "oracle_text": "Destroy all creatures.", "color_identity": ["W"]}, None),
]


@pytest.mark.parametrize("data, expected", CASES, ids=[c[0]["name"] for c in CASES])
def test_classify(data, expected):
    assert lands.classify(data) == expected


def test_classify_pathway():
    data = {"name": "Blightstep Pathway // Searstep Pathway", "layout": "modal_dfc", "type_line": "Land // Land",
            "color_identity": ["B", "R"],
            "card_faces": [{"name": "Blightstep Pathway", "type_line": "Land", "oracle_text": "{T}: Add {B}."},
                           {"name": "Searstep Pathway", "type_line": "Land", "oracle_text": "{T}: Add {R}."}]}
    assert lands.classify(data) == ("pathway", "BR")


def test_build_counts_each_card_once_and_reads_legality():
    old = land("Hallowed Fountain", "Land — Plains Island", SHOCK, "WU", released_at="1999-01-01",
               legalities={"commander": "legal", "standard": "not_legal", "vintage": "restricted"}, set_type="expansion")
    new = {**old, "released_at": "2024-01-01", "cardmarket_id": 99}
    unknown = land("Underground Sea", "Land — Island Swamp", "({T}: Add {U} or {B}.)", "UB")
    built = lands.build([old, new, unknown, land("Plains", "Basic Land — Plains", "", "W")])
    assert sorted(c.card.name for c in built) == ["Hallowed Fountain", "Underground Sea"]
    fountain = next(c for c in built if c.card.name == "Hallowed Fountain")
    assert fountain.legal == ("commander", "vintage")
    assert next(c for c in built if c.card.name == "Underground Sea").legal is None
    assert fountain.produced == "WU"


def test_fetch_produces_nothing():
    built = lands.build([land("Polluted Delta", "Land", FETCH, "")])
    assert built[0].produced == "" and built[0].colors == "UB"


def test_land_source_reads_index(tmp_path):
    index = CardIndex(tmp_path / "cards.sqlite", lambda: {"url": "u", "updated_at": "1"}, lambda url, target: None)
    from mtg_utils import cardindex
    rows = [
        {**land("Hallowed Fountain", "Land — Plains Island", SHOCK, "WU"), "lang": "en", "set": "grn",
         "collector_number": "1", "id": "i1"},
        {**land("Plains", "Basic Land — Plains", "", "W"), "lang": "en", "set": "grn", "collector_number": "2", "id": "i2"},
        {**land("Sol Ring", "Artifact", "", ""), "lang": "en", "set": "grn", "collector_number": "3", "id": "i3"},
        {**land("Arena Fountain", "Land — Plains Island", SHOCK, "WU"), "lang": "en", "set": "grn", "collector_number": "4",
         "id": "i4", "digital": True},
    ]
    cardindex.build(rows, index.path)
    source = lands.LandSource(index)
    assert [c.card.name for c in source.cards()] == ["Hallowed Fountain"]
    assert source.cards() is source.cards()  # zwischengespeichert


def test_lands_of_deck_counts_sources():
    catalog = lands.build([
        land("Hallowed Fountain", "Land — Plains Island", SHOCK, "WU"),
        land("Polluted Delta", "Land", FETCH, ""),
    ])
    deck = Collection()
    for name, amount in (("Hallowed Fountain", 1), ("Polluted Delta", 1), ("Island", 5), ("Sol Ring", 1)):
        deck.add(name, amount)
    found = {
        match_key("Island"): Card("Island", "Basic Land — Island", "u", color_identity="U"),
        match_key("Sol Ring"): Card("Sol Ring", "Artifact", "u"),
    }
    result = api.lands_of_deck(deck, found, catalog, "WU", "commander")
    assert result["lands"] == 7
    assert result["sources"] == {"W": 1, "U": 6, "B": 0, "R": 0, "G": 0}  # Fetchland zählt nicht
    assert result["cards"] == [
        {"name": "Polluted Delta", "copies": 1, "family": "fetch", "colors": "UB"},
        {"name": "Hallowed Fountain", "copies": 1, "family": "shock", "colors": "WU"},
    ]


def test_build_lands_shape():
    catalog = lands.build([land("Hallowed Fountain", "Land — Plains Island", SHOCK, "WU", cardmarket_id=0,
                                legalities={"commander": "legal"})])
    data = api.build_lands(catalog)
    card = data["cards"][0]
    assert card["family"] == "shock" and card["colors"] == "WU" and card["legal"] == ["commander"]
    assert card["price"] is None and "searchString=Hallowed%20Fountain" in card["cardmarket_uri"]
    assert data["legality_known"] and not data["prices_known"] and data["deck"] is None
    assert {f["key"] for f in data["families"]} >= {"shock", "fetch", "triome"}


@pytest.fixture
def index():
    rows = [json.loads(line) for line in SAMPLE.read_text(encoding="utf-8").splitlines() if line.strip()]
    return TagIndex.build(rows)


class FakeLands:
    def cards(self):
        return lands.build([land("Hallowed Fountain", "Land — Plains Island", SHOCK, "WU"),
                            land("Watery Grave", "Land — Island Swamp", SHOCK.replace("Hallowed Fountain", "Watery Grave").replace("{W}", "{B}"), "UB")])


def test_app_lands_route(index, tmp_path):
    def lookup(names):
        return {match_key(n): Card(n, "Land" if n != "Wrath" else "Sorcery", "u", f"id-{n}", color_identity="WU" if n != "Wrath" else "W")
                for n in names}

    def named(text):
        return Card("Jace", "Legendary Creature", "u", "j", color_identity="WUB")

    store = Store(tmp_path / "web")
    app = App(index, lookup, store, named=named, lands=FakeLands())
    status, body = app.handle("GET", "/api/lands")
    assert status == 200 and body["deck"] is None and len(body["cards"]) == 2
    deck = store.create_deck("Test", "1 Hallowed Fountain\n1 Wrath")
    store.update_deck(deck["id"], commander="Jace")
    status, body = app.handle("GET", f"/api/lands?deck={deck['id']}")
    assert status == 200
    assert body["deck"]["colors"] == "WUB" and body["deck"]["colors_source"] == "commander"
    assert [c["name"] for c in body["deck"]["cards"]] == ["Hallowed Fountain"]
    assert app.handle("GET", "/api/lands?deck=nope")[0] == 404
    assert App(index, lookup, store).handle("GET", "/api/lands")[0] == 400


def test_produced_ignores_color_identity_of_activated_abilities():
    lighthouse = land("Desolate Lighthouse", "Land", "{T}: Add {C}.\n{1}{U}{R}, {T}: Draw a card, then discard a card.", "UR")
    tower = land("Command Tower", "Land", "{T}: Add one mana of any color in your commander's color identity.", "")
    built = {c.card.name: c for c in lands.build([lighthouse, tower])}
    assert built["Desolate Lighthouse"].produced == "" and built["Desolate Lighthouse"].family == lands.OTHER
    assert built["Command Tower"].produced == "WUBRG"
    deck = Collection()
    deck.add("Desolate Lighthouse", 1)
    deck.add("Command Tower", 1)
    result = api.lands_of_deck(deck, {}, list(built.values()), "UR", "commander")
    assert result["lands"] == 2 and result["sources"] == {"W": 0, "U": 1, "B": 0, "R": 1, "G": 0}  # Command Tower nur in Deckfarben
    assert result["cards"] == []  # „Sonstige“ stehen nicht in der Dual-Land-Tabelle


def test_lands_of_deck_uses_deck_printing():
    catalog = lands.build([land("Hallowed Fountain", "Land — Plains Island", SHOCK, "WU")])
    deck = Collection()
    deck.add("Hallowed Fountain", 1)
    deck.add("Island", 2)
    found = {match_key("Island"): Card("Island", "Basic Land — Island", "u", color_identity="U",
                                       image_normal="default.png")}
    printed = {"images": {"small": "ps.png", "normal": "pn.png"}, "images_back": None}
    result = api.lands_of_deck(deck, found, catalog, "WU", "deck",
                               {match_key("Hallowed Fountain"): printed, match_key("Island"): printed})
    assert [c["images"] for c in result["lands_all"]] == [printed["images"]] * 2
    plain = api.lands_of_deck(deck, found, catalog, "WU", "deck")
    assert plain["lands_all"][1]["images"] == {"small": "", "normal": "default.png"}


def _tag_index(**tagged):
    """TagIndex, in dem `tagged` {Slug: [oracle_id, ...]} die Karten je Tag listet."""
    rows = [{"object": "tag", "id": f"t-{slug}", "slug": slug, "label": slug, "type": "oracle", "parent_ids": None,
             "child_ids": None, "aliases": None, "taggings": [{"oracle_id": o, "weight": "median", "annotation": None} for o in ids]}
            for slug, ids in tagged.items()]
    return TagIndex.build(rows)


def test_land_categories_from_tags():
    catalog = lands.build([
        land("Mount Doom", "Legendary Land", "{T}, Pay 1 life: Add {B} or {R}.", "BR"),
        land("Rogue's Passage", "Land", "{T}: Add {C}.\n{4}, {T}: Target creature can't be blocked this turn.", ""),
        land("Command Tower", "Land", "{T}: Add one mana of any color in your commander's color identity.", ""),
        land("Tranquil Cove", "Land", "Tranquil Cove enters tapped.\nWhen Tranquil Cove enters, you gain 1 life.\n{T}: Add {W} or {U}.", "WU"),
        land("Evolving Wilds", "Land", "{T}, Sacrifice this land: Search your library for a basic land card.", ""),
        land("Mystery Land", "Land", "{T}: Add {U}.", "U"),
    ])
    index = _tag_index(**{
        "utility-land": ["o-Mount Doom", "o-Rogue's Passage", "o-Tranquil Cove"],  # Gainlands tragen den Tag mit
        "dual-land": ["o-Mount Doom", "o-Tranquil Cove"], "rainbow-land": ["o-Command Tower"],
        "fetchland": ["o-Evolving Wilds"], "unrelated": ["o-Mystery Land"]})
    deck = Collection()
    for n in ("Mount Doom", "Rogue's Passage", "Command Tower", "Tranquil Cove", "Evolving Wilds", "Mystery Land", "Island"):
        deck.add(n, 1)
    found = {match_key("Island"): Card("Island", "Basic Land — Island", "u", color_identity="U")}
    rows = {c["name"]: c for c in api.lands_of_deck(deck, found, catalog, "WUBR", "deck", None, index)["lands_all"]}

    def flags(name):
        return tuple(k for k in ("fixing", "utility", "fetch") if rows[name][k])

    assert flags("Mount Doom") == ("fixing", "utility")  # beides, Überschneidung ist gewollt
    assert flags("Rogue's Passage") == ("utility",)
    assert flags("Command Tower") == ("fixing",)
    assert flags("Tranquil Cove") == ("fixing", "utility")  # Familie Gainland: der Tag gilt trotzdem
    assert flags("Evolving Wilds") == ("fetch",)
    assert flags("Island") == () and flags("Mystery Land") == ()
    # ohne Tag-Index entscheiden Familie und Manafarben
    plain = {c["name"]: c for c in api.lands_of_deck(deck, found, catalog, "WUBR", "deck")["lands_all"]}
    assert plain["Mount Doom"]["fixing"] and not plain["Mount Doom"]["utility"]
    assert plain["Mystery Land"]["utility"] and plain["Rogue's Passage"]["utility"]


def test_lands_of_deck_prices_every_land(monkeypatch):
    """Auch Basics und Länder ohne Familie bekommen einen Preis (der Katalog enthält sie nicht)."""
    monkeypatch.setattr(api, "_cheapest", lambda name, catalog, guide: {"Island": 0.05, "Mount Doom": 1.5}.get(name))
    catalog = lands.build([land("Mount Doom", "Legendary Land", "{T}, Pay 1 life: Add {B} or {R}.", "BR")])
    deck = Collection()
    deck.add("Mount Doom", 1)
    deck.add("Island", 1)
    found = {match_key("Island"): Card("Island", "Basic Land — Island", "u", color_identity="U")}
    rows = {c["name"]: c for c in api.lands_of_deck(deck, found, catalog, "UBR", "deck", prices=(None, None))["lands_all"]}
    assert rows["Mount Doom"]["price"] == 1.5 and rows["Island"]["price"] == 0.05
    from datetime import date
    from mtg_utils.prices.models import PriceGuide, ProductPrice
    guide = PriceGuide(date(2026, 1, 1), {7: ProductPrice(1.0, 4.0, 5.0, 12.0)})
    printed = {"images": {"small": "s", "normal": "n"}, "images_back": None, "cardmarket_id": 7}
    own = {match_key("Mount Doom"): {**printed, "foil": True}, match_key("Island"): {**printed, "foil": False}}
    rows = {c["name"]: c for c in api.lands_of_deck(deck, found, catalog, "UBR", "deck", own, prices=(None, guide))["lands_all"]}
    assert rows["Mount Doom"]["price"] == 12.0 and rows["Mount Doom"]["foil"] is True  # genau dieser Druck, Foil
    assert rows["Island"]["price"] == 4.0 and "foil" not in rows["Island"]
    assert api.lands_of_deck(deck, found, catalog, "UBR", "deck")["lands_all"][0]["price"] is None
