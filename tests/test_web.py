from dataclasses import replace
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from mtg_utils.cards import Card, _card
from mtg_utils.errors import MtgUtilsError
from mtg_utils.names import match_key
from mtg_utils.tags.index import TagIndex
from mtg_utils.web import api, config
from mtg_utils.web.app import App
from mtg_utils.web.lookup import CardLookup
from mtg_utils.web.server import WebServer
from mtg_utils.web.source import CollectionSource
from mtg_utils.web.store import Store

SAMPLE = Path(__file__).parent / "fixtures" / "oracle_tags_sample.jsonl"
A = "aaaaaaaa-0000-0000-0000-000000000001"
B = "bbbbbbbb-0000-0000-0000-000000000002"
CSV = (
    '"Count","Name","Proxy"\n"2","Wrath","False"\n"1","Pyroclasm","True"\n'
    '"1","Plains","False"\n"1","Nonexistent","False"\n'
)
OIDS = {"Wrath": A, "Pyroclasm": B, "Plains": "ffffffff-0000-0000-0000-00000000000f"}


@pytest.fixture
def index():
    rows = [json.loads(l) for l in SAMPLE.read_text(encoding="utf-8").splitlines() if l.strip()]
    return TagIndex.build(rows)


def fake_fetch(names):
    out = {}
    for n in names:
        if n in OIDS:
            out[match_key(n)] = Card(
                n, "Sorcery", f"https://s.test/{n}", OIDS[n],
                image_small="s.png", image_normal="n.png",
            )
    return out


def test_parse_text_list():
    deck = api.parse_deck("// Kommentar\n2 Sol Ring\n3x Wrath (C21) 263\nPlains\n\n")
    assert deck.amount("Sol Ring") == 2
    assert deck.amount("Wrath") == 3
    assert deck.amount("Plains") == 1


def test_parse_csv():
    assert api.parse_deck(CSV).amount("Pyroclasm") == 1  # Proxys zählen mit


def test_build_shape(index):
    data = api.build(CSV, index, fake_fetch)
    assert data["total"] == 4 and data["unknown"] == ["Nonexistent"]
    names = [c["name"] for c in data["cards"]]
    assert names == ["Wrath", "Pyroclasm", "Plains"]
    assert data["cards"][0]["images"] == {"small": "s.png", "normal": "n.png"}
    assert data["cards"][0]["images_back"] is None
    assert data["untagged"] == [2]
    sweeper = next(t for t in data["tags"] if t["slug"] == "sweeper" and t["kind"] == "direct")
    assert sweeper["count"] == 3
    assert {c["id"] for c in sweeper["cards"]} == {0, 1}
    assert all(c["direct"] for c in sweeper["cards"])
    assert "id%3C%3D" in sweeper["search_uri"] and "order=edhrec" in sweeper["search_uri"]


def test_deck_printings():
    text = "2 Sol Ring (C21) 263\n3x Wrath (2ED) 054 *F*\nPlains\nWrath (C21) 1\nNo Number (C21)\n"
    assert api.deck_printings(text) == {"sol ring": ("c21", "263", False), "wrath": ("2ed", "054", True)}
    csv = ('"Count","Name","Edition","Collector Number","Foil"\n"1","Wrath","M11","12","foil"\n'
           '"1","Plains","","",""\n"1","Sol Ring","C21","263",""\n')
    assert api.deck_printings(csv) == {match_key("Wrath"): ("m11", "12", True), "sol ring": ("c21", "263", False)}
    assert api.deck_printings("2 Sol Ring") == {}


def test_build_uses_deck_printing(index):
    printed = {"images": {"small": "ps.png", "normal": "pn.png"}, "images_back": None}
    seen = []

    def prints(keys):
        seen.append(keys)
        return {("m11", "12"): printed}

    csv = ('"Count","Name","Edition","Collector Number"\n"2","Wrath","M11","12"\n'
           '"1","Pyroclasm","",""\n')
    data = api.build(csv, index, fake_fetch, print_lookup=prints)
    wrath, other = data["cards"]
    assert seen == [[("m11", "12")]]
    assert wrath["images"] == printed["images"] and wrath["copies"] == 2
    assert other["images"] == {"small": "s.png", "normal": "n.png"}  # ohne Druck: Standarddruck


def test_build_price_of_the_deck_printing(index, monkeypatch):
    """Der Preis ist der des genannten Drucks und seiner Ausführung; ohne Druck der günstigste."""
    from datetime import date
    from mtg_utils.prices.models import PriceGuide, ProductPrice

    monkeypatch.setattr(api, "_cheapest", lambda name, catalog, guide: 0.5)
    guide = PriceGuide(date(2026, 1, 1), {7: ProductPrice(1.0, 2.0, 3.0, 9.0), 8: ProductPrice(None, None)})
    prints = {("m11", "12"): {"images": {"small": "s", "normal": "n"}, "images_back": None, "cardmarket_id": 7},
              ("m11", "13"): {"images": {"small": "s", "normal": "n"}, "images_back": None, "cardmarket_id": 8},
              ("m11", "14"): {"images": {"small": "s", "normal": "n"}, "images_back": None, "cardmarket_id": 0}}
    head = '"Count","Name","Edition","Collector Number","Foil"\n'

    def price(row, name="Wrath"):
        data = api.build(head + row, index, fake_fetch, prices=(None, guide), print_lookup=lambda keys: prints)
        return next(c for c in data["cards"] if c["name"] == name)

    plain = price('"1","Wrath","M11","12",""\n')
    assert plain["price"] == 2.0 and "foil" not in plain
    foil = price('"1","Wrath","M11","12","foil"\n')
    assert foil["price"] == 9.0 and foil["foil"] is True
    assert price('"1","Wrath","M11","13",""\n')["price"] is None  # Druck bekannt, aber ohne Preis: kein fremder Preis
    assert price('"1","Wrath","M11","14",""\n')["price"] == 0.5  # ohne cardmarket_id: günstigster Preis
    assert price('"1","Wrath","",""\n')["price"] == 0.5  # ohne Druck


def test_build_printing_fallbacks(index):
    csv = '"Count","Name","Edition","Collector Number"\n"1","Wrath","M11","12"\n'
    default = {"small": "s.png", "normal": "n.png"}
    assert api.build(csv, index, fake_fetch, print_lookup=lambda keys: {})["cards"][0]["images"] == default

    def broken(keys):
        raise MtgUtilsError("Scryfall nicht erreichbar")

    assert api.build(csv, index, fake_fetch, print_lookup=broken)["cards"][0]["images"] == default
    assert api.build(csv, index, fake_fetch)["cards"][0]["images"] == default


def test_build_colors_override(index):
    data = api.build(CSV, index, fake_fetch, colors="rg")
    assert data["colors"] == "RG"


def test_build_errors(index):
    with pytest.raises(MtgUtilsError):
        api.build("", index, fake_fetch)
    big = "\n".join(f"Card {i}" for i in range(config.MAX_CARDS + 1))
    with pytest.raises(MtgUtilsError, match="Zu viele"):
        api.build(big, index, fake_fetch)
    with pytest.raises(MtgUtilsError):
        api.build("Nothing", index, fake_fetch)


def test_card_lookup_caches():
    calls = []

    def fetch(names):
        calls.append(list(names))
        return fake_fetch(names)

    lookup = CardLookup(fetch)
    assert set(lookup(["Wrath", "Plains"])) == {"wrath", "plains"}
    lookup(["Wrath", "Pyroclasm"])
    assert calls == [["Wrath", "Plains"], ["Pyroclasm"]]


def test_card_images():
    single = _card({"name": "A", "type_line": "T", "scryfall_uri": "https://x/y", "oracle_id": "o",
                    "image_uris": {"small": "s", "normal": "n"}, "mana_cost": "{1}", "cmc": 1,
                    "edhrec_rank": 42})
    assert (single.image_normal, single.image_back_normal, single.cmc) == ("n", "", 1.0)
    assert single.edhrec_rank == 42
    double = _card({"name": "A // B", "scryfall_uri": "https://x/y", "card_faces": [
        {"type_line": "T", "oracle_id": "o", "mana_cost": "{2}", "image_uris": {"small": "s1", "normal": "n1"}},
        {"type_line": "U", "image_uris": {"small": "s2", "normal": "n2"}}]})
    assert (double.image_normal, double.image_back_normal, double.mana_cost) == ("n1", "n2", "{2}")
    assert _card({"name": "A", "type_line": "T", "scryfall_uri": "https://x/y"}).image_normal == ""


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "web")


def test_store_decks(store):
    assert store.list_decks() == []
    deck = store.create_deck("Mein Deck", "1 Sol Ring")
    assert store.get_deck(deck["id"])["text"] == "1 Sol Ring"
    updated = store.update_deck(deck["id"], blacklist=["x"])
    assert updated["blacklist"] == ["x"] and store.get_deck(deck["id"])["blacklist"] == ["x"]
    assert [d["name"] for d in store.list_decks()] == ["Mein Deck"]
    assert store.delete_deck(deck["id"]) and not store.delete_deck(deck["id"])
    assert store.get_deck(deck["id"]) is None


def test_store_rejects_bad_ids(store, tmp_path):
    (tmp_path / "secret.json").write_text("{}", encoding="utf-8")
    assert store.get_deck("../secret") is None
    assert store.update_deck("../secret", name="x") is None
    assert not store.delete_deck("../secret")
    assert (tmp_path / "secret.json").exists()


def test_store_blacklist(store):
    assert store.blacklist() is None
    store.set_blacklist(["a", "b-*"])
    assert store.blacklist() == ["a", "b-*"]
    store.set_blacklist(None)
    assert store.blacklist() is None


def test_store_survives_restart(tmp_path):
    first = Store(tmp_path)
    deck = first.create_deck("D", "1 Sol Ring")
    first.set_blacklist(["x"])
    again = Store(tmp_path)
    assert again.get_deck(deck["id"])["name"] == "D" and again.blacklist() == ["x"]


@pytest.fixture
def app(index, store):
    return App(index, fake_fetch, store)


def test_app_deck_lifecycle(app):
    status, created = app.handle("POST", "/api/decks", {"name": " Test ", "text": CSV})
    assert status == 200 and created["name"] == "Test" and created["data"]["total"] == 4
    deck_id = created["id"]
    assert app.handle("GET", "/api/decks")[1]["decks"][0]["id"] == deck_id
    status, loaded = app.handle("GET", f"/api/decks/{deck_id}")
    assert loaded["text"] == CSV and loaded["data"]["total"] == 4 and loaded["blacklist"] == []

    status, changed = app.handle("PUT", f"/api/decks/{deck_id}", {"blacklist": [" sweeper ", "", "sweeper", "a-*"]})
    assert changed["blacklist"] == ["sweeper", "a-*"] and "data" not in changed
    status, renamed = app.handle("PUT", f"/api/decks/{deck_id}", {"name": "Neu", "text": "1 Plains"})
    assert renamed["name"] == "Neu" and renamed["data"]["total"] == 1
    assert app.handle("GET", f"/api/decks/{deck_id}")[1]["text"] == "1 Plains"

    assert app.handle("DELETE", f"/api/decks/{deck_id}")[0] == 200
    assert app.handle("GET", f"/api/decks/{deck_id}")[0] == 404


def test_app_invalid_deck_is_not_saved(app):
    status, body = app.handle("POST", "/api/decks", {"text": "Nothing"})
    assert status == 400 and "error" in body
    assert app.handle("GET", "/api/decks")[1]["decks"] == []
    assert app.handle("POST", "/api/decks", {"nope": 1})[0] == 400
    assert app.handle("POST", "/api/decks", {"text": 5})[0] == 400


def test_app_unavailable_scryfall_keeps_text(index, store):
    broken = {"fail": False}

    def fetch(names):
        if broken["fail"]:
            raise MtgUtilsError("Scryfall nicht erreichbar.")
        return fake_fetch(names)

    app = App(index, fetch, store)
    deck_id = app.handle("POST", "/api/decks", {"text": CSV})[1]["id"]
    broken["fail"] = True
    status, body = app.handle("GET", f"/api/decks/{deck_id}")
    assert status == 200 and body["data"] is None and "Scryfall" in body["error"] and body["text"] == CSV


def test_app_blacklist(app):
    _, body = app.handle("GET", "/api/blacklist")
    assert not body["customized"] and body["patterns"] == body["default"] and "cycle-*" in body["patterns"]
    _, body = app.handle("PUT", "/api/blacklist", {"patterns": ["foo", "bar-*"]})
    assert body["patterns"] == ["foo", "bar-*"] and body["customized"]
    _, body = app.handle("PUT", "/api/blacklist", {"patterns": None})
    assert not body["customized"] and body["patterns"] == body["default"]
    assert app.handle("PUT", "/api/blacklist", {"patterns": "x"})[0] == 400
    assert app.handle("PUT", "/api/blacklist", {"patterns": ["x" * 500]})[0] == 400


def test_app_routes(app):
    assert app.handle("GET", "/api/nope")[0] == 404
    assert app.handle("DELETE", "/api/blacklist")[0] == 405
    assert app.handle("PATCH", "/api/decks")[0] == 405


COLLECTION_CSV = (
    '"Count","Name","Proxy"\n"1","Wrath","False"\n"2","Pyroclasm","False"\n'
    '"4","Plains","False"\n"1","Sol Ring","False"\n'
)


def fetch_with_extras(names):
    out = fake_fetch(names)
    out[match_key("Plains")] = Card("Plains", "Basic Land — Plains", "u", OIDS["Plains"])
    if "Sol Ring" in names:
        out[match_key("Sol Ring")] = Card("Sol Ring", "Artifact", "u", A)
    return out


def collection_source(tmp_path):
    folder = tmp_path / "csv"
    folder.mkdir()
    (folder / "old.csv").write_text('"Count","Name"\n"1","X"\n', encoding="utf-8")
    (folder / "new.csv").write_text(COLLECTION_CSV, encoding="utf-8")
    import os
    os.utime(folder / "old.csv", (1, 1))
    return CollectionSource(folder=folder)


def test_collection_source_newest_and_missing(tmp_path):
    source = collection_source(tmp_path)
    name, collection = source()
    assert name == "new.csv" and collection.amount("Sol Ring") == 1
    with pytest.raises(MtgUtilsError, match="Keine Sammlung"):
        CollectionSource(folder=tmp_path / "leer")()


def test_build_candidates(index, tmp_path):
    _, owned = collection_source(tmp_path)()
    data = api.build_candidates(owned, "1 Wrath", index, fetch_with_extras)
    names = sorted(c["name"] for c in data["cards"])
    assert names == ["Pyroclasm", "Sol Ring"]  # Wrath im Deck, Basic Land ausgeschlossen
    assert {c["name"]: c["copies"] for c in data["cards"]}["Pyroclasm"] == 2


def test_build_candidates_color_restriction(index, tmp_path):
    _, owned = collection_source(tmp_path)()

    def fetch(names):
        out = fetch_with_extras(names)
        out[match_key("Wrath")] = Card("Wrath", "Sorcery", "u", A, "W")
        out[match_key("Pyroclasm")] = Card("Pyroclasm", "Sorcery", "u", B, "R")
        out[match_key("Sol Ring")] = Card("Sol Ring", "Artifact", "u", A, "")
        return out

    only = api.build_candidates(owned, "1 Wrath", index, fetch)
    assert [c["name"] for c in only["cards"]] == ["Sol Ring"] and only["colors"] == "W"
    every = api.build_candidates(owned, "1 Wrath", index, fetch, restrict=False)
    assert sorted(c["name"] for c in every["cards"]) == ["Pyroclasm", "Sol Ring"]


def test_build_candidates_empty(index, tmp_path):
    _, owned = collection_source(tmp_path)()
    data = api.build_candidates(owned, "1 Wrath\n1 Pyroclasm\n1 Sol Ring", index, fetch_with_extras)
    assert data["total"] == 0 and data["cards"] == [] and data["tags"] == []


def test_app_collection_route(index, store, tmp_path):
    app = App(index, fetch_with_extras, store, collection_source(tmp_path))
    deck_id = app.handle("POST", "/api/decks", {"text": "1 Wrath"})[1]["id"]
    status, body = app.handle("GET", f"/api/decks/{deck_id}/collection")
    assert status == 200 and body["source"] == "new.csv" and body["restricted"]
    assert {c["name"] for c in body["cards"]} == {"Pyroclasm", "Sol Ring"}
    status, body = app.handle("GET", f"/api/decks/{deck_id}/collection?all=1")
    assert status == 200 and not body["restricted"]
    assert app.handle("GET", "/api/decks/000000000000/collection")[0] == 404


def test_app_collection_missing(index, store, tmp_path):
    app = App(index, fetch_with_extras, store)
    deck_id = app.handle("POST", "/api/decks", {"text": "1 Wrath"})[1]["id"]
    assert app.handle("GET", f"/api/decks/{deck_id}/collection")[0] == 400
    app = App(index, fetch_with_extras, store, CollectionSource(folder=tmp_path / "leer"))
    status, body = app.handle("GET", f"/api/decks/{deck_id}/collection")
    assert status == 400 and "Keine Sammlung" in body["error"]


def test_app_collection_upload(index, store, tmp_path):
    source = CollectionSource(folder=tmp_path / "neu")
    app = App(index, fetch_with_extras, store, source)
    status, body = app.handle("PUT", "/api/collection", {"text": COLLECTION_CSV})
    assert status == 200 and body["source"].startswith("moxfield-") and body["cards"] > 0
    assert app.handle("GET", "/api/collection")[1] == body
    assert (tmp_path / "neu" / body["source"]).read_text(encoding="utf-8") == COLLECTION_CSV
    assert app.handle("PUT", "/api/collection", {"text": "keine,csv\n1,2"})[0] == 400
    assert app.handle("PUT", "/api/collection", {})[0] == 400
    assert App(index, fetch_with_extras, store).handle("PUT", "/api/collection", {"text": "x"})[0] == 400


@pytest.fixture
def server(app):
    srv = WebServer(("127.0.0.1", 0), app)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()
    srv.server_close()


def call(url, method="GET", body=None, headers=None):
    data = body if isinstance(body, bytes) else (json.dumps(body).encode() if body is not None else None)
    request = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def test_server_deck_roundtrip(server):
    status, body = call(server + "/api/decks", "POST", {"name": "A", "text": CSV})
    assert status == 200
    deck_id = json.loads(body)["id"]
    status, body = call(f"{server}/api/decks/{deck_id}")
    assert status == 200 and json.loads(body)["data"]["total"] == 4
    assert call(f"{server}/api/decks/{deck_id}", "DELETE")[0] == 200


def test_server_errors(server):
    assert call(server + "/api/decks", "POST", b"kaputt")[0] == 400
    big = json.dumps({"text": "x" * (config.MAX_BODY_BYTES + 1)}).encode()
    assert call(server + "/api/decks", "POST", big)[0] == 413
    assert call(server + "/nope")[0] == 404
    assert call(server + "/api/nope")[0] == 404
    assert call(server + "/", "POST", {})[0] == 405
    assert call(server + "/static/app.js", "DELETE")[0] == 405


def test_server_static(server):
    status, body = call(server + "/")
    assert status == 200 and b"Deck-Tags" in body
    assert call(server + "/static/app.js")[0] == 200
    assert call(server + "/static/nope.js")[0] == 404
    assert call(server + "/static/%2e%2e/server.py")[0] == 404
    assert call(server + "/static/..%5Cserver.py")[0] == 404


def test_app_categories(app):
    deck_id = app.handle("POST", "/api/decks", {"text": CSV})[1]["id"]
    _, deck = app.handle("GET", f"/api/decks/{deck_id}")
    assert not deck["customized"] and deck["categories"][0]["name"] == "Länder"
    mine = [{"name": " Ramp ", "tags": ["ramp", " ramp "], "type": ""},
            {"name": "Länder", "type": "Land"}]
    _, changed = app.handle("PUT", f"/api/decks/{deck_id}", {"categories": mine})
    assert changed["customized"]
    assert changed["categories"] == [
        {"name": "Ramp", "tags": ["ramp"], "type": ""},
        {"name": "Länder", "tags": [], "type": "Land"},
    ]
    assert app.handle("GET", f"/api/decks/{deck_id}")[1]["categories"] == changed["categories"]
    _, reset = app.handle("PUT", f"/api/decks/{deck_id}", {"categories": None})
    assert not reset["customized"] and reset["categories"][0]["name"] == "Länder"


@pytest.mark.parametrize("bad", [
    "x", [5], [{"name": "", "tags": ["a"]}], [{"name": "A"}],
    [{"name": "A", "tags": "a"}],
])
def test_app_categories_invalid(app, bad):
    deck_id = app.handle("POST", "/api/decks", {"text": CSV})[1]["id"]
    assert app.handle("PUT", f"/api/decks/{deck_id}", {"categories": bad})[0] == 400
    assert not app.handle("GET", f"/api/decks/{deck_id}")[1]["customized"]


def test_card_info(index):
    card = Card("Wrath", "Sorcery", "https://s.test/w", A, image_normal="n.png")
    info = api.card_info(card, index)
    assert info["name"] == "Wrath" and info["images"]["normal"] == "n.png"
    assert {t["slug"] for t in info["direct"]} >= {"sweeper"}
    assert api.card_info(Card("Unbekannt", "Land", "u"), index)["direct"] == []


def test_app_card_route(index, store):
    seen = []

    def named(text):
        seen.append(text)
        if text == "nix":
            raise MtgUtilsError("Keine eindeutige Karte zu „nix“ gefunden.")
        return Card("Wrath", "Sorcery", "u", A)

    app = App(index, fake_fetch, store, named=named)
    status, body = app.handle("GET", "/api/card?name=Wrath")
    assert status == 200 and body["name"] == "Wrath" and body["direct"]
    app.handle("GET", "/api/card?name=wrath")
    assert seen == ["wrath"]  # Groß-/Kleinschreibung egal, Zwischenspeicher
    assert app.handle("GET", "/api/card?name=nix")[0] == 400
    assert app.handle("GET", "/api/card")[0] == 400
    assert app.handle("GET", "/api/card?name=" + "x" * 300)[0] == 400
    assert app.handle("POST", "/api/card")[0] == 405


def test_fetch_named(monkeypatch):
    from mtg_utils import cards as card_search

    urls = []

    def fake(url, payload=None, not_found=""):
        urls.append((url, not_found))
        return {"name": "Sol Ring", "type_line": "Artifact", "scryfall_uri": "https://x/y", "oracle_id": "o"}

    monkeypatch.setattr(card_search.scryfall, "request_json", fake)
    assert card_search.fetch_named(" sol rng ").name == "Sol Ring"
    assert urls[0][0].endswith("fuzzy=sol%20rng") and "sol rng" in urls[0][1]


def test_card_lookup_disk_cache(tmp_path):
    path = tmp_path / "cards.json"
    calls = []

    def fetch(names):
        calls.append(list(names))
        return fake_fetch(names)

    CardLookup(fetch, cache_path=path)(["Wrath", "Plains"])
    assert path.exists() and calls == [["Wrath", "Plains"]]
    again = CardLookup(fetch, cache_path=path)  # wie nach einem Neustart
    found = again(["Wrath", "Pyroclasm"])
    assert calls[1] == ["Pyroclasm"] and found[match_key("Wrath")].oracle_id == A
    assert found[match_key("Wrath")].image_normal == "n.png"


def test_card_lookup_disk_cache_expiry_refresh_and_damage(tmp_path):
    path = tmp_path / "cards.json"
    CardLookup(fake_fetch, cache_path=path)(["Wrath"])
    calls = []

    def fetch(names):
        calls.append(list(names))
        return fake_fetch(names)

    CardLookup(fetch, cache_path=path, max_age=0)(["Wrath"])  # abgelaufen
    CardLookup(fetch, cache_path=path, refresh=True)(["Wrath"])  # ignoriert
    assert calls == [["Wrath"], ["Wrath"]]
    path.write_text("kaputt", encoding="utf-8")
    CardLookup(fetch, cache_path=path)(["Wrath"])  # beschädigt: neu laden, kein Absturz
    assert len(calls) == 3
    assert json.loads(path.read_text(encoding="utf-8"))  # wieder gültig


def test_card_lookup_keeps_progress_on_error(tmp_path, monkeypatch):
    from mtg_utils import scryfall

    monkeypatch.setattr(scryfall, "BATCH_SIZE", 1)
    monkeypatch.setattr(scryfall, "DELAY_SECONDS", 0)
    path = tmp_path / "cards.json"

    def fetch(names):
        if names == ["Plains"]:
            raise MtgUtilsError("Scryfall nicht erreichbar.")
        return fake_fetch(names)

    with pytest.raises(MtgUtilsError):
        CardLookup(fetch, cache_path=path)(["Wrath", "Plains"])
    calls = []
    CardLookup(lambda n: calls.append(list(n)) or fake_fetch(n), cache_path=path)(["Wrath"])
    assert calls == []  # Wrath stand schon im Zwischenspeicher


def edhrec_app(index, store, tmp_path, fetch=None):
    from mtg_utils import edhrec
    names = {"Wrath": A, "Pyroclasm": B, "Volcanic Salvo": B}

    def lookup(wanted):
        return {
            match_key(n): Card(n, "Instant" if n == "Volcanic Salvo" else "Sorcery", "u", names[n], image_normal="n.png")
            for n in wanted if n in names
        }

    raw = {"container": {"json_dict": {"cardlists": [
        {"tag": "sorceries", "header": "x", "cardviews": [
            {"name": "Wrath", "lift": 4.2, "synergy": 0.3, "num_decks": 40, "potential_decks": 100},
            {"name": "Pyroclasm", "lift": 1.1, "synergy": 0.0, "num_decks": 10, "potential_decks": 100},
            {"name": "Unbekannt", "lift": 9.0, "synergy": 0.0, "num_decks": 1, "potential_decks": 100}]},
        {"tag": "highliftcards", "header": "x", "cardviews": [
            {"name": "Volcanic Salvo", "lift": 33.8, "synergy": 0.1, "num_decks": 12, "potential_decks": 100},
            {"name": "Wrath", "lift": 4.2, "synergy": 0.3, "num_decks": 40, "potential_decks": 100}]}]}}}
    store_e = edhrec.EdhrecStore(tmp_path / "e", fetch or (lambda slug: raw))
    return App(index, lookup, store, collection_source(tmp_path), edhrec=store_e)


def test_app_edhrec(index, store, tmp_path):
    app = edhrec_app(index, store, tmp_path)
    deck_id = app.handle("POST", "/api/decks", {"text": "1 Wrath"})[1]["id"]
    assert app.handle("GET", f"/api/decks/{deck_id}/edhrec")[0] == 400  # kein Commander
    status, meta = app.handle("PUT", f"/api/decks/{deck_id}", {"commander": " Saruman, the White Hand "})
    assert meta["commander"] == "Saruman, the White Hand"
    status, body = app.handle("GET", f"/api/decks/{deck_id}/edhrec")
    assert status == 200 and body["slug"] == "saruman-the-white-hand" and not body["stale"]
    assert body["decks"] == 100 and body["owned_known"]
    cards = {c["name"]: c for c in body["data"]["cards"]}
    assert set(cards) == {"Wrath", "Pyroclasm", "Volcanic Salvo"}  # Unbekannt: nicht bei Scryfall
    assert cards["Volcanic Salvo"]["group"] == "instant" and cards["Volcanic Salvo"]["lift"] == 33.8
    assert cards["Wrath"]["lift"] == 4.2 and cards["Wrath"]["in_deck"] and cards["Wrath"]["group"] == "sorcery"
    assert cards["Pyroclasm"]["owned"] == 2 and not cards["Pyroclasm"]["in_deck"]
    assert cards["Pyroclasm"]["inclusion"] == 0.1
    assert app.handle("PUT", f"/api/decks/{deck_id}", {"commander": 5})[0] == 400
    assert app.handle("PUT", f"/api/decks/{deck_id}", {"commander": None})[1]["commander"] is None
    assert app.handle("GET", f"/api/decks/{deck_id}/edhrec")[0] == 400


def test_app_edhrec_precon(index, store, tmp_path):
    from mtg_utils.precons import PreconStore

    app = edhrec_app(index, store, tmp_path)
    deck_id = app.handle("POST", "/api/decks", {"text": "1 Wrath"})[1]["id"]
    app.handle("PUT", f"/api/decks/{deck_id}", {"commander": "Saruman, the White Hand"})
    body = app.handle("GET", f"/api/decks/{deck_id}/edhrec")[1]
    assert body["precon"] is None and not any(c["in_precon"] for c in body["data"]["cards"])

    name = body["data"]["cards"][0]["name"]
    page = app.edhrec.get("saruman-the-white-hand")
    app.edhrec.get = lambda slug, refresh=False: replace(page, precon="Hosts of Mordor")
    app.precons = PreconStore(tmp_path / "p", lambda url: precon_json(url, name))
    body = app.handle("GET", f"/api/decks/{deck_id}/edhrec")[1]
    assert body["precon"] == "Hosts of Mordor" and body["precon_error"] == ""
    assert [c["name"] for c in body["data"]["cards"] if c["in_precon"]] == [name]


def precon_json(url, name):
    if url.endswith("DeckList.json"):
        return {"data": [{"name": "The Hosts of Mordor", "type": "Commander Deck", "fileName": "Mordor_LTC"}]}
    return {"data": {"commander": [], "mainBoard": [{"name": name}]}}


def test_app_edhrec_errors(index, store, tmp_path):
    def broken(slug):
        raise MtgUtilsError("EDHREC kennt keinen Commander.")

    app = edhrec_app(index, store, tmp_path, broken)
    deck_id = app.handle("POST", "/api/decks", {"text": "1 Wrath"})[1]["id"]
    app.handle("PUT", f"/api/decks/{deck_id}", {"commander": "Niemand"})
    status, body = app.handle("GET", f"/api/decks/{deck_id}/edhrec")
    assert status == 400 and "kennt keinen" in body["error"]


@pytest.mark.parametrize("line,group", [
    ("Legendary Creature — Human Wizard", "creature"), ("Artifact Creature — Golem", "creature"),
    ("Basic Land — Island", "land"), ("Sorcery // Land", "sorcery"), ("Artifact — Equipment", "artifact"),
    ("Legendary Enchantment — Saga", "enchantment"), ("Tribal Kindred", "other"),
])
def test_type_group(line, group):
    assert api.type_group(line) == group


def test_app_edhrec_prices(index, store, tmp_path):
    from mtg_utils.prices.catalog import parse_catalog, parse_price_guide

    app = edhrec_app(index, store, tmp_path)
    catalog = parse_catalog({"createdAt": "2026-12-05T00:53:03+0100", "products": [
        {"idProduct": 1, "name": "Wrath"}, {"idProduct": 2, "name": "Wrath"}]})
    guide = parse_price_guide({"createdAt": "2026-12-05T00:53:03+0100", "priceGuides": [
        {"idProduct": 1, "low": 1.0, "trend": 2.5}, {"idProduct": 2, "low": 1.0, "trend": 1.5}]})
    app.catalog, app.prices = lambda refresh: catalog, lambda refresh: guide
    deck_id = app.handle("POST", "/api/decks", {"text": "1 Wrath"})[1]["id"]
    app.handle("PUT", f"/api/decks/{deck_id}", {"commander": "Saruman, the White Hand"})
    cards = {c["name"]: c for c in app.handle("GET", f"/api/decks/{deck_id}/edhrec")[1]["data"]["cards"]}
    assert cards["Wrath"]["price"] == 1.5  # günstigster Trend aller Drucke
    assert cards["Pyroclasm"]["price"] is None

def test_build_adds_price_only_with_price_lists(index, catalog, guide):
    def fetch(names):
        return {match_key(n): Card(n, "Artifact", "u", f"oid-{n}") for n in names}

    plain = api.build("1 Sol Ring\n1 Unknown Card", index, fetch)
    assert all(c["price"] is None for c in plain["cards"])
    priced = api.build("1 Sol Ring\n1 Unknown Card", index, fetch, prices=(catalog, guide))
    by_name = {c["name"]: c["price"] for c in priced["cards"]}
    assert by_name["Sol Ring"] is not None and by_name["Sol Ring"] > 0
    assert by_name["Unknown Card"] is None


def test_app_deck_search(index, store):
    seen = []

    def fake_search(names, q):
        seen.append((sorted(names), q))
        return ["Wrath"]

    app = App(index, fake_fetch, store, search=fake_search)
    deck_id = app.handle("POST", "/api/decks", {"text": CSV})[1]["id"]
    status, found = app.handle("GET", f"/api/decks/{deck_id}/search?q=t%3Alegendary++t%3Aartifact")
    assert status == 200 and found == {"q": "t:legendary t:artifact", "names": ["Wrath"]}
    assert seen[0][1] == "t:legendary t:artifact" and seen[0][0]
    assert app.handle("GET", f"/api/decks/{deck_id}/search?q=")[1]["names"] == [] and len(seen) == 1
    assert app.handle("GET", "/api/decks/nope/search?q=a")[0] == 404


def test_deck_search_chunks_and_not_found():
    from mtg_utils import deck_search
    from mtg_utils.errors import MtgUtilsError

    names = [f"Karte Nummer {i:03d} mit langem Namen" for i in range(60)]
    queries = []

    def request(url, not_found=""):
        queries.append(url)
        if len(queries) == 1:
            return {"data": [{"name": "A"}], "has_more": True, "next_page": "page2"}
        if url == "page2":
            return {"data": [{"name": "B"}]}
        raise MtgUtilsError(not_found)

    found = deck_search.matching_names(names, "o:draw", delay=0, request=request)
    assert found == ["A", "B"] and len(queries) > 2  # mehrere Teile, die leeren (404) zählen nicht
    assert all(len(q) < 1400 for q in queries if q != "page2")
    assert deck_search.matching_names(names, "  ", delay=0, request=request) == []
    with pytest.raises(MtgUtilsError):
        deck_search.check_query("x" * 400)


# ---------- KI-Chat ----------
from mtg_utils import chat as chat_cli  # noqa: E402


def _chat_app(index, store, answers):
    prompts = []

    def ask(prompt, model="", effort=""):
        prompts.append(prompt)
        return answers.pop(0)

    fake = chat_cli.Chat(ask_fn=ask, installed=lambda: True, logged_in_fn=lambda: True, logout_fn=lambda: None)

    def fetch(names):
        found = fake_fetch(names)
        return {k: replace(c, oracle_text="Destroy all creatures.") for k, c in found.items()}

    return App(index, fetch, store, chat=fake), prompts


def test_chat_answer_gets_deck_context(index, store):
    app, prompts = _chat_app(index, store, ["Ja, Wrath passt."])
    deck = app.handle("POST", "/api/decks", {"name": "Test", "text": CSV})[1]
    body = {"deck": deck["id"], "messages": [{"role": "user", "text": "Passt Wrath?"}],
            "view": {"tab": "overview", "open": ["direct:removal"]}}
    assert app.handle("POST", "/api/chat", body) == (200, {"answer": "Ja, Wrath passt."})
    prompt = prompts[0]
    assert "[[Sol Ring]]" in prompt and "Deck „Test“" in prompt and "2 Wrath" in prompt and "Destroy all creatures." in prompt
    assert "Deck-Analyse" in prompt and "direct:removal" in prompt and prompt.rstrip().endswith("Passt Wrath?")


def test_chat_history_and_validation(index, store):
    app, prompts = _chat_app(index, store, ["B"])
    deck = app.handle("POST", "/api/decks", {"name": "T", "text": CSV})[1]
    history = [{"role": "user", "text": "A?"}, {"role": "assistant", "text": "Erste Antwort"},
               {"role": "user", "text": "Und weiter?"}]
    assert app.handle("POST", "/api/chat", {"deck": deck["id"], "messages": history})[0] == 200
    assert "Du: Erste Antwort" in prompts[0]
    for bad in ([], [{"role": "assistant", "text": "x"}], [{"role": "user", "text": " "}], "x"):
        assert app.handle("POST", "/api/chat", {"deck": deck["id"], "messages": bad})[0] == 400
    assert app.handle("POST", "/api/chat", {"deck": "0" * 12, "messages": history})[0] == 404


def test_chat_status_and_missing_cli(index, store):
    app, _ = _chat_app(index, store, [])
    assert app.handle("GET", "/api/chat")[1]["logged_in"] is True
    app.chat._installed = lambda: False
    status = app.handle("GET", "/api/chat")[1]
    assert status["installed"] is False and status["logged_in"] is False


def test_login_parses_device_code(monkeypatch):
    class FakeProcess:
        returncode = 0
        stdout = iter(["\x1b[94mWelcome\x1b[0m\n", "1. Open https://auth.openai.com/codex/device\n",
                       "2. Enter this one-time code (expires in 15 minutes)\n", "   \x1b[94mEXL8-JOLW1\x1b[0m\n"])
        def wait(self): return 0
        def poll(self): return 0
        def kill(self): pass

    monkeypatch.setattr(chat_cli, "executable", lambda: "codex")
    monkeypatch.setattr(chat_cli.subprocess, "Popen", lambda *a, **k: FakeProcess())
    info = chat_cli.Login().start()
    assert info["url"] == "https://auth.openai.com/codex/device" and info["code"] == "EXL8-JOLW1"


MODELS = [{"slug": "m-big", "label": "Big", "context_window": 500000, "efforts": ["low", "high"], "default_effort": "low"},
          {"slug": "m-small", "label": "Small", "context_window": 1000, "efforts": ["low"], "default_effort": "low"}]


def _model_app(index, store):
    calls = []
    fake = chat_cli.Chat(ask_fn=lambda prompt, model="", effort="": calls.append((model, effort)) or "ok",
                         installed=lambda: True, logged_in_fn=lambda: True, logout_fn=lambda: None,
                         models_fn=lambda: MODELS)
    return App(index, fake_fetch, store, chat=fake), calls


def test_chat_models_and_context_size(index, store):
    app, calls = _model_app(index, store)
    assert [m["slug"] for m in app.handle("GET", "/api/chat")[1]["models"]] == ["m-big", "m-small"]
    deck = app.handle("POST", "/api/decks", {"name": "T", "text": CSV})[1]
    body = {"deck": deck["id"], "messages": [{"role": "user", "text": "Hi"}], "model": "m-small", "effort": "low"}
    size = app.handle("POST", "/api/chat/context", body)[1]
    assert size["window"] == 1000 and size["tokens"] > 50 and size["model"] == "m-small"
    assert app.handle("POST", "/api/chat/context", {**body, "model": "", "effort": ""})[1]["window"] == 500000
    assert app.handle("POST", "/api/chat", body) == (200, {"answer": "ok"}) and calls == [("m-small", "low")]


def test_chat_rejects_unknown_choice(index, store):
    app, calls = _model_app(index, store)
    deck = app.handle("POST", "/api/decks", {"name": "T", "text": CSV})[1]
    body = {"deck": deck["id"], "messages": [{"role": "user", "text": "Hi"}]}
    assert app.handle("POST", "/api/chat", {**body, "model": "--evil"})[0] == 400
    assert app.handle("POST", "/api/chat", {**body, "model": "m-small", "effort": "high"})[0] == 400
    assert app.handle("POST", "/api/chat", {**body, "effort": "low"})[0] == 400  # Aufwand ohne Modell
    assert calls == []


SIDE_CSV = '"Count","Name","Edition","Collector Number"\n"1","Pyroclasm","a25","1"\n"2","Wrath","a25","2"\n'


def test_sideboard_import_and_view(app):
    deck = app.handle("POST", "/api/decks", {"name": "T", "text": CSV})[1]
    assert deck["sideboard"] == 0
    assert app.handle("GET", f"/api/decks/{deck['id']}/sideboard")[1] == {"count": 0, "data": None}
    status, saved = app.handle("PUT", f"/api/decks/{deck['id']}", {"sideboard": SIDE_CSV})
    assert status == 200 and saved["sideboard"] == 3
    side = app.handle("GET", f"/api/decks/{deck['id']}/sideboard")[1]
    assert side["count"] == 3 and side["data"]["total"] == 3 and {c["name"] for c in side["data"]["cards"]} == {"Pyroclasm", "Wrath"}
    assert app.handle("GET", f"/api/decks/{deck['id']}")[1]["sideboard"] == 3  # bleibt am Deck, Hauptdeck unverändert
    assert app.handle("GET", f"/api/decks/{deck['id']}")[1]["data"]["total"] == 4
    assert app.handle("PUT", f"/api/decks/{deck['id']}", {"sideboard": None})[1]["sideboard"] == 0
    assert app.handle("GET", f"/api/decks/{deck['id']}/sideboard")[1]["data"] is None


def test_sideboard_validation(app):
    deck = app.handle("POST", "/api/decks", {"name": "T", "text": CSV})[1]
    url = f"/api/decks/{deck['id']}"
    assert app.handle("PUT", url, {"sideboard": 5})[0] == 400
    assert app.handle("PUT", url, {"sideboard": '"Foo","Bar"\n"1","x"\n'})[0] == 400  # keine Moxfield-Spalten
    assert app.handle("PUT", url, {"sideboard": "// nur Kommentar"})[0] == 400
    assert app.handle("GET", url)[1]["sideboard"] == 0
    assert app.handle("GET", "/api/decks/000000000000/sideboard")[0] == 404


def test_chat_context_with_sideboard(index, store):
    app, prompts = _chat_app(index, store, ["a", "b"])
    deck = app.handle("POST", "/api/decks", {"name": "T", "text": CSV})[1]
    app.handle("PUT", f"/api/decks/{deck['id']}", {"sideboard": "1 Pyroclasm\n1 Plains"})
    body = {"deck": deck["id"], "messages": [{"role": "user", "text": "Hi"}]}
    app.handle("POST", "/api/chat", {**body, "sideboard": True})
    assert "Sideboard (2 Karten" in prompts[0] and "1 Pyroclasm [auch im Deck]" in prompts[0]
    app.handle("POST", "/api/chat", body)
    assert "Sideboard" not in prompts[1]
