from mtg_utils.prices import pricing


def test_minimum_over_all_prints_ignores_invalid_and_foil(catalog, guide):
    row = pricing.lookup("Sol Ring", catalog, guide)
    assert (row.low, row.trend) == ("0,30 €", "0,84 €")


def test_card_without_valid_price(catalog, guide):
    row = pricing.lookup("Priceless Card", catalog, guide)
    assert row.found
    assert row.low == row.trend == "Kein Preis verfügbar"


def test_unknown_name(catalog, guide):
    row = pricing.lookup("Sodde Verdure", catalog, guide)
    assert not row.found
    assert row.low == row.trend == 'Nichts gefunden zu "Sodde Verdure"'
    assert row.link == ""


def test_front_face_finds_double_faced_card(catalog):
    match = catalog.find("Delver of Secrets")
    assert match.name == "Delver of Secrets / Insectile Aberration"


def test_slash_variants_find_same_card(catalog):
    assert catalog.find("Fire / Ice") == catalog.find("Fire // Ice")
    assert catalog.find(
        "Delver of Secrets // Insectile Aberration"
    ) == catalog.find("Delver of Secrets / Insectile Aberration")


def test_ambiguous_front_face_is_not_found(catalog):
    assert catalog.find("Goblin") is None


def test_link_contains_encoded_catalog_name(catalog, guide):
    row = pricing.lookup("Fire / Ice", catalog, guide)
    assert row.link == (
        "[Cardmarket](https://www.cardmarket.com/en/Magic/Products/Search"
        "?searchString=Fire%20%2F%2F%20Ice)"
    )


def test_sort_is_numeric():
    from mtg_utils.prices.table import _expensive_first

    prices = ["9,00 €", "Kein Preis verfügbar", "10,50 €"]
    assert sorted(prices, key=_expensive_first) == ["10,50 €", "9,00 €", prices[1]]
