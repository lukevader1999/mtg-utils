import json
from pathlib import Path

import pytest

from mtg_utils.prices import pricing, table
from mtg_utils.prices.catalog import parse_catalog, parse_price_guide

FIXTURES = Path(__file__).parent / "fixtures"


def _json(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def catalog():
    return parse_catalog(_json("catalog.json"))


@pytest.fixture
def guide():
    return parse_price_guide(_json("price_guide.json"))


@pytest.fixture
def transform(catalog, guide):
    def run(text: str):
        return table.transform(
            text, lambda name: pricing.lookup(name, catalog, guide), guide.created
        )

    return run
