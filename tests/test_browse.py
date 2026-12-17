from datetime import date

from mtg_utils.cards import Card
from mtg_utils.collection import moxfield
from mtg_utils.names import match_key
from mtg_utils.prices.models import PriceGuide, ProductPrice
from mtg_utils.tags.index import TagIndex
from mtg_utils.web import browse

CSV = """Count,Name,Edition,Language,Foil,Last Modified,Collector Number,Proxy,Purchase Price
1,Sol Ring,c21,English,,2026-01-02,263,False,1.00
2,Sol Ring,c21,German,,2026-03-04,263,False,2.50
1,Sol Ring,c21,English,foil,2026-01-02,263,False,
1,Fremd,xxx,English,,2026-01-02,1,False,
1,Proxy Card,c21,English,,2026-01-02,5,True,
"""


def scryfall_card(key):
    return {"name": "Sol Ring", "type_line": "Artifact", "scryfall_uri": "u", "oracle_id": "o", "set": key[0],
            "collector_number": key[1], "cardmarket_id": 7, "oracle_text": "Add mana.", "rarity": "uncommon"}


def test_build(tmp_path):
    calls = []

    def fetch(keys):
        calls.append(keys)
        return {k: browse._print_data(scryfall_card(k)) for k in keys if k[0] == "c21"}

    def lookup(names):
        return {match_key("Fremd"): Card("Fremd", "Sorcery", "u")}

    index = TagIndex.build([{"type": "oracle", "id": "t", "slug": "ramp", "label": "Ramp",
                             "taggings": [{"oracle_id": "o"}]}])
    guide = PriceGuide(date(2026, 1, 1), {7: ProductPrice(1, 2.0, 3, 9.0)})
    prints = browse.PrintLookup(tmp_path / "p.json", fetch)
    data = browse.build(moxfield.parse_rows(CSV), prints, lookup, guide, index)

    plain, foil, other = data["cards"]
    assert plain["copies"] == 3 and plain["languages"] == ["English", "German"]
    assert plain["paid"] == 2.0 and plain["price"] == 2.0 and plain["modified"] == "2026-03-04"
    assert foil["finish"] == "foil" and foil["price"] == 9.0 and foil["paid"] is None
    assert other["name"] == "Fremd" and other["price"] is None
    assert [(t["slug"], [c["id"] for c in t["cards"]]) for t in data["tags"]] == [("ramp", [0, 1])]
    assert browse.PrintLookup(tmp_path / "p.json", fetch)([("c21", "263")])
    assert len(calls) == 1  # der zweite Zugriff kommt aus der Datei
