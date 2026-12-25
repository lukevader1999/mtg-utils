"""Deckbau um einen Commander: Decktext ändern, Belegung, Regeln, Suche und Routen."""

from urllib.parse import parse_qs, urlsplit

import pytest

from mtg_utils import card_search, edhrec
from mtg_utils.cards import Card, _card
from mtg_utils.deck import edit, rules
from mtg_utils.deck.text import parse_deck
from mtg_utils.deck.usage import used_in
from mtg_utils.errors import MtgUtilsError
from mtg_utils.names import match_key
from mtg_utils.tags.index import TagIndex
from mtg_utils.web.app import App
from mtg_utils.web.source import CollectionSource
from mtg_utils.web.store import Store

HEAD = '"Count","Name","Edition","Collector Number","Foil","Proxy","Tags"\n'


# ---------- deck/edit.py ----------
def test_text_add_and_remove_keep_other_lines():
    text = "// Kommentar\n\n1 Saruman\n2x Wrath (C21) 263 *F*  \nPlains\n# Ende"
    more = edit.add(text, "wrath")
    assert more == text.replace("2x Wrath", "3x Wrath")
    assert edit.remove(more, "Wrath") == text
    assert edit.add(text, "Plains") == text.replace("Plains", "2 Plains")
    assert edit.add(text, "Sol Ring") == text + "\n1 Sol Ring\n"
    assert edit.remove(text, "Plains") == text.replace("Plains\n", "")
    with pytest.raises(MtgUtilsError, match="Sol Ring"):
        edit.remove(text, "Sol Ring")


def test_text_edge_cases():
    assert edit.add("", "Sol Ring") == "1 Sol Ring\n"
    assert edit.add("1 A\r\n1 B\r\n", "C") == "1 A\r\n1 B\r\n1 C\r\n"
    assert edit.remove("0 Wrath\n1 Wrath (C21) 1\n", "Wrath") == "0 Wrath\n"  # Zeile ohne Kopien zählt nicht
    double = "1 Delver of Secrets // Insectile Aberration\n"
    assert edit.add(double, "Delver of Secrets") == double.replace("1 ", "2 ")
    assert edit.remove("1 Delver of Secrets\n", "Delver of Secrets // Insectile Aberration") == ""


def test_text_move_takes_the_printing():
    assert edit.move("2 Wrath (C21) 263 *F*\n", "", "Wrath") == ("1 Wrath (C21) 263 *F*\n", "1 Wrath (C21) 263 *F*\n")
    # gleicher Druck wird erhöht, ein anderer bleibt eine eigene Zeile
    assert edit.move("1 Wrath (C21) 263\n", "1 Wrath (c21) 263\n", "Wrath") == ("", "2 Wrath (c21) 263\n")
    assert edit.move("1 Wrath (C21) 263\n", "1 Wrath (M11) 1\n", "Wrath")[1] == "1 Wrath (M11) 1\n1 Wrath (C21) 263\n"
    assert edit.move("1 Wrath\n", "1 Wrath (M11) 1\n", "Wrath")[1] == "2 Wrath (M11) 1\n"


def test_csv_add_and_remove_keep_columns():
    wrath, ring = '"2","Wrath","c21","263","foil","False","a ""b"", c"\n', '"1","Sol Ring","ltc","1","","False",""\n'
    text = HEAD + wrath + ring
    more = edit.add(text, "Wrath")
    assert more == HEAD + wrath.replace('"2"', '"3"') + ring
    assert edit.remove(more, "Wrath") == text
    assert edit.remove(text, "Sol Ring") == HEAD + wrath
    assert edit.add(text.rstrip("\n"), "Plains, the") == text + '"1","Plains, the","","","","",""\n'
    plain = "Count,Name\r\n1,Wrath"
    assert edit.add(plain, "Sol Ring") == "Count,Name\r\n1,Wrath\r\n1,Sol Ring\r\n"
    assert edit.add("\ufeff" + plain, "Wrath") == "\ufeffCount,Name\r\n2,Wrath"


def test_csv_keeps_line_breaks_inside_fields():
    row = '"1","Wrath","","","","","zwei\nZeilen"\n'
    assert edit.add(HEAD + row, "Wrath") == HEAD + row.replace('"1"', '"2"')


def test_move_between_formats():
    text = HEAD + '"1","Wrath","c21","263","foil","True","x"\n"1","Plains","","","","False",""\n'
    rest, side = edit.move(text, "", "Wrath")  # leeres Ziel übernimmt das CSV-Format samt Proxy
    assert side == HEAD + '"1","Wrath","c21","263","foil","True","x"\n' and "Wrath" not in rest
    assert edit.move(text, "1 Sol Ring", "Wrath")[1] == "1 Sol Ring\n1 Wrath (C21) 263 *F*\n"
    back = edit.move("1 Wrath (C21) 263 *E*\n", HEAD, "Wrath")[1]
    assert back == HEAD + '"1","Wrath","c21","263","etched","",""\n'
    proxy = '"1","Wrath","c21","263","foil","False","x"\n'
    assert edit.move(text, HEAD + proxy, "Wrath")[1].startswith(HEAD + proxy)  # Proxy und Original bleiben getrennt


# ---------- deck/usage.py ----------
def test_used_in():
    csv = HEAD + '"1","Wrath","","","","False",""\n"3","Sol Ring","","","","True",""\n'
    decks = [{"id": "a", "name": "A", "text": "2 Wrath\n1 Sol Ring"}, {"id": "b", "name": "B", "text": csv, "sideboard": "1 Plow"},
             {"id": "c", "name": "C", "text": '"Count","Name"\n"x","Wrath"\n'}]
    usage = used_in(decks, exclude="a")
    assert usage == {"wrath": [{"deck": "b", "name": "B", "list": "main", "copies": 1}],
                     "plow": [{"deck": "b", "name": "B", "list": "side", "copies": 1}]}  # Proxys und kaputte Decks zählen nicht
    assert [u["copies"] for u in used_in(decks)["wrath"]] == [2, 1]


# ---------- deck/rules.py ----------
def card(name, type_line="Sorcery", colors="", text="", legal="legal"):
    return Card(name, type_line, "u", "oid-" + name, colors, oracle_text=text, commander_legality=legal)


def test_can_be_commander_and_copy_limit():
    assert rules.can_be_commander(card("A", "Legendary Creature — Elf"))
    assert rules.can_be_commander(card("A", "Legendary Planeswalker — Jace", text="A can be your commander."))
    assert not rules.can_be_commander(card("A", "Creature — Elf"))
    assert not rules.can_be_commander(card("A", "Legendary Enchantment // Legendary Creature"))
    assert rules.copy_limit(card("A")) == 1 and rules.copy_limit(card("A", "Basic Land — Island")) is None
    assert rules.copy_limit(card("A", text="A deck can have any number of cards named Rat Colony.")) is None
    assert rules.copy_limit(card("A", text="A deck can have up to nine cards named Nazgûl.")) == 9


def test_warnings():
    def check(text, *cards, commander=card("Boss", "Legendary Creature", "U")):
        return rules.warnings(parse_deck(text), {match_key(c.name): c for c in cards}, commander)

    boss, island = card("Boss", "Legendary Creature", "U"), card("Island", "Basic Land — Island", "U")
    assert check("1 Boss\n99 Island", boss, island) == []
    found = check("1 Boss\n2 Bolt\n1 Lotus", boss, card("Bolt", colors="R"), card("Lotus", legal="banned"))
    assert len(found) == 4 and "4 statt 100" in found[0]
    assert "Farbidentität (U): Bolt" in found[1] and "Bolt (2×)" in found[2] and "nicht erlaubt: Lotus" in found[3]
    assert "legendäre Kreatur" in check("1 Boss\n99 Island", boss, island, commander=card("Boss", "Creature", "U"))[0]
    assert not any("Farbidentität" in w for w in check("1 Bolt", card("Bolt", colors="R"), commander=None))
    assert "unbekannt" in check("1 Boss\n99 Island", card("Boss", legal=""), card("Island", "Basic Land", legal=""))[0]


# ---------- card_search.py ----------
def raw(name, colors=(), legal="legal"):
    return {"name": name, "type_line": "Artifact", "scryfall_uri": "https://x/y", "oracle_id": "o-" + name,
            "color_identity": list(colors), "legalities": {"commander": legal}}


def test_card_carries_legality():
    assert _card(raw("A", legal="banned")).commander_legality == "banned"
    assert _card({**raw("A"), "legalities": None}).commander_legality == ""


def test_search_restrictions_and_pages():
    urls = []

    def request(url, not_found=""):
        urls.append(parse_qs(urlsplit(url).query))
        return {"data": [raw("B", "U"), raw("A"), raw("Rot", "R"), raw("Verboten", legal="banned")], "has_more": True}

    cards, more = card_search.search("  t:artifact  or mv=1", "WU", 2, request)
    assert [c.name for c in cards] == ["B", "A"] and more  # Reihenfolge von Scryfall, Einschränkung doppelt geprüft
    assert urls[0]["q"] == ["(t:artifact or mv=1) id<=wu f:commander game:paper"]
    assert urls[0]["page"] == ["2"] and urls[0]["order"] == ["edhrec"]
    assert "id<=c " in card_search.build_query("x", "")
    assert card_search.search("  ", "WU", 1, request) == ([], False) and len(urls) == 1
    with pytest.raises(MtgUtilsError, match="Seite"):
        card_search.search("x", "WU", 0, request)


def test_search_no_hits_and_errors():
    def fail(message):
        def request(url, not_found=""):
            raise MtgUtilsError(message or not_found)
        return request

    assert card_search.search("x", "", 1, fail("")) == ([], False)
    with pytest.raises(MtgUtilsError, match="nicht erreichbar"):
        card_search.search("x", "", 1, fail("Scryfall nicht erreichbar."))
    with pytest.raises(MtgUtilsError, match="unerwartet"):
        card_search.search("x", "", 1, lambda url, not_found="": [])


# ---------- Routen ----------
CARDS = {match_key(c.name): c for c in (
    card("Boss, the Great", "Legendary Creature — Elf", "U"), card("Wrath", text="Destroy all creatures."), card("Bolt", colors="R"),
    card("Sol Ring", "Artifact"), card("Island", "Basic Land — Island", "U"), card("Bear", "Creature — Bear"))}
OWNED = '"Count","Name","Proxy"\n"2","Wrath","False"\n"1","Bolt","False"\n"1","Sol Ring","True"\n"9","Island","False"\n'


def lookup(names):
    return {match_key(n): CARDS[match_key(n)] for n in names if match_key(n) in CARDS}


def named(text):
    for key, found in CARDS.items():
        if key.startswith(text):
            return found
    raise MtgUtilsError("Keine eindeutige Karte gefunden.")


def make_app(tmp_path, collection=True, **kwargs):
    folder = tmp_path / "csv"
    folder.mkdir()
    if collection:
        (folder / "c.csv").write_text(OWNED, encoding="utf-8")
    page = {"container": {"json_dict": {"cardlists": [{"tag": "sorceries", "cardviews": [
        {"name": "Wrath", "lift": 2.0, "synergy": 0.1, "num_decks": 1, "potential_decks": 2}]}]}}}
    return App(TagIndex(), lookup, Store(tmp_path / "web"), CollectionSource(folder=folder), named=named,
               edhrec=edhrec.EdhrecStore(tmp_path / "e", lambda slug: page), **kwargs)


@pytest.fixture
def app(tmp_path):
    return make_app(tmp_path)


def new_deck(app, **body):
    status, deck = app.handle("POST", "/api/decks", {"commander": "boss", **body})
    assert status == 200, deck
    return deck


def change(app, deck, name, action="add", source="main"):
    return app.handle("POST", f"/api/decks/{deck['id']}/cards", {"name": name, "action": action, "list": source})


def test_new_deck_from_commander(app):
    deck = new_deck(app)
    assert deck["name"] == deck["commander"] == "Boss, the Great" and deck["text"] == "1 Boss, the Great"
    assert deck["commander_colors"] == "U" and deck["warnings"] == ["Das Main Deck hat 1 statt 100 Karten."]
    assert new_deck(app, name="Mein Deck")["name"] == "Mein Deck"
    assert "legendäre Kreatur" in new_deck(app, commander="Bear")["warnings"][0]  # Hinweis, kein Abbruch
    count = len(app.handle("GET", "/api/decks")[1]["decks"])
    for bad in ({"commander": "gibt es nicht"}, {"commander": " "}, {"commander": 5}, {"commander": "x" * 101}, {}):
        assert app.handle("POST", "/api/decks", bad)[0] == 400
    assert len(app.handle("GET", "/api/decks")[1]["decks"]) == count
    listed = new_deck(app, text="1 Wrath", commander="Boss, the Great")  # mit Text gilt der Text
    assert listed["text"] == "1 Wrath" and listed["commander"] == "Boss, the Great"


def test_edit_route(app):
    deck = new_deck(app)
    status, body = change(app, deck, "wrath")
    assert status == 200 and body["count"] == 2 and body["text"] == "1 Boss, the Great\n1 Wrath\n"
    assert {c["name"] for c in body["data"]["cards"]} == {"Boss, the Great", "Wrath"} and body["sideboard_data"] is None
    body = change(app, deck, "Wrath", "move")[1]
    assert body["count"] == 1 and body["sideboard"] == 1
    assert [c["name"] for c in body["sideboard_data"]["cards"]] == ["Wrath"]
    assert app.handle("GET", f"/api/decks/{deck['id']}")[1]["text"] == body["text"]  # gespeichert
    assert change(app, deck, "Wrath", "remove", "side")[1]["sideboard"] == 0
    assert app.store.get_deck(deck["id"])["sideboard"] is None
    assert "Farbidentität (U): Bolt" in " ".join(change(app, deck, "Bolt")[1]["warnings"])


def test_edit_route_errors(app):
    deck = new_deck(app)
    for action in ("remove", "move"):
        status, body = change(app, deck, "Boss, the Great", action)
        assert status == 400 and "Commander" in body["error"]
    assert change(app, deck, "Unbekannt")[0] == 400 and change(app, deck, "Wrath", "remove")[0] == 400
    assert change(app, deck, "Wrath", "drop")[0] == 400 and change(app, deck, "Wrath", "add", "x")[0] == 400
    assert change(app, deck, " ")[0] == 400 and change(app, {"id": "0" * 12}, "Wrath")[0] == 404
    assert app.store.get_deck(deck["id"])["text"] == "1 Boss, the Great"
    change(app, deck, "Boss, the Great")  # eine zweite Kopie darf wieder weg
    assert change(app, deck, "Boss, the Great", "remove")[0] == 200


def test_owned_and_used_in(app):
    other = new_deck(app, name="Atraxa", text="1 Wrath\n5 Island")
    app.handle("PUT", f"/api/decks/{other['id']}", {"sideboard": "1 Sol Ring"})
    deck = new_deck(app, text="1 Wrath\n1 Sol Ring\n1 Island")
    cards = {c["name"]: c for c in deck["data"]["cards"]}
    assert cards["Wrath"]["owned"] == 2
    assert cards["Wrath"]["used_in"] == [{"deck": other["id"], "name": "Atraxa", "list": "main", "copies": 1}]
    assert cards["Sol Ring"]["owned"] == 0 and cards["Sol Ring"]["used_in"][0]["list"] == "side"  # Proxy ist kein Besitz
    assert cards["Island"]["used_in"] == []  # Basic Lands werden nicht geprüft
    ed = app.handle("GET", f"/api/decks/{deck['id']}/edhrec")[1]["data"]["cards"][0]
    assert ed["owned"] == 2 and ed["used_in"] == cards["Wrath"]["used_in"]


def test_owned_unknown_without_collection(tmp_path):
    app = make_app(tmp_path, collection=False)
    assert all(c["owned"] is None for c in new_deck(app)["data"]["cards"])


def test_collection_with_deck(app):
    deck = new_deck(app, text="1 Boss, the Great\n1 Wrath\n1 Bolt")
    url = f"/api/decks/{deck['id']}/collection"
    assert app.handle("GET", url)[1]["cards"] == []
    cards = app.handle("GET", url + "?with_deck=1")[1]["cards"]
    assert [c["name"] for c in cards] == ["Wrath"]  # Farbidentität des Commanders, ohne Basic Lands
    assert cards[0]["owned"] == 2 and cards[0]["oracle_text"] == "Destroy all creatures."  # für die Textsuche


def test_cardsearch_route(tmp_path):
    seen = []

    def find(query, colors, page):
        seen.append((query, colors, page))
        return ([CARDS["wrath"], CARDS["sol ring"]], True) if page == 1 else ([], False)

    app = make_app(tmp_path, find_cards=find)
    deck = new_deck(app)
    url = f"/api/decks/{deck['id']}/cardsearch"
    status, body = app.handle("GET", url + "?q=t%3Aartifact&page=1")
    assert status == 200 and body["q"] == "t:artifact" and body["has_more"]
    assert [c["name"] for c in body["data"]["cards"]] == ["Wrath", "Sol Ring"] and body["data"]["cards"][0]["owned"] == 2
    assert app.handle("GET", url + "?q=x&page=2")[1] == {"q": "x", "data": body["data"] | {
        "total": 0, "tagged": 0, "cards": [], "tags": [], "untagged": []}, "has_more": False}
    assert seen == [("t:artifact", "U", 1), ("x", "U", 2)]
    assert app.handle("GET", url)[1]["data"]["cards"] == [] and len(seen) == 2  # ohne Ausdruck keine Anfrage
    assert app.handle("GET", url + "?q=x&page=a")[0] == 400
    assert app.handle("GET", "/api/decks/000000000000/cardsearch?q=x")[0] == 404
    app.handle("PUT", f"/api/decks/{deck['id']}", {"commander": None})
    assert app.handle("GET", url + "?q=x")[0] == 400


def test_parallel_edits_are_not_lost(app):
    from concurrent.futures import ThreadPoolExecutor

    deck = new_deck(app)
    with ThreadPoolExecutor(8) as pool:
        assert {r[0] for r in pool.map(lambda _: change(app, deck, "Island"), range(20))} == {200}
    assert app.handle("GET", f"/api/decks/{deck['id']}")[1]["count"] == 21
