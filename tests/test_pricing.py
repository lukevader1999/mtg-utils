from mtg_utils.prices import pricing


def _minima(name, catalog, guide):
    ids = catalog.find(name).product_ids
    prices = [guide.prices[i] for i in ids if i in guide.prices]
    return (pricing.minimum(p.low for p in prices), pricing.minimum(p.trend for p in prices))


def test_minimum_over_all_prints_ignores_invalid_and_foil(catalog, guide):
    assert _minima("Sol Ring", catalog, guide) == (0.30, 0.84)


def test_card_without_valid_price(catalog, guide):
    assert _minima("Priceless Card", catalog, guide) == (None, None)


def test_unknown_name(catalog):
    assert catalog.find("Sodde Verdure") is None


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
