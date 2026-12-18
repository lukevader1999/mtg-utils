import json
from pathlib import Path

import pytest

from mtg_utils.cards import Card, _card
from mtg_utils.collection import moxfield
from mtg_utils.deck import count
from mtg_utils.errors import MtgUtilsError
from mtg_utils.names import match_key
from mtg_utils.tags.index import TagIndex

SAMPLE = Path(__file__).parent / "fixtures" / "oracle_tags_sample.jsonl"
A = "aaaaaaaa-0000-0000-0000-000000000001"  # sweeper, ritual
B = "bbbbbbbb-0000-0000-0000-000000000002"  # sweeper
CSV = (
    '"Count","Name","Proxy"\n'
    '"2","Wrath","False"\n'
    '"1","Pyroclasm","True"\n'
    '"1","Plains","False"\n'
    '"1","Nonexistent","False"\n'
)
OIDS = {"Wrath": A, "Pyroclasm": B, "Plains": "ffffffff-0000-0000-0000-00000000000f"}


@pytest.fixture
def index():
    rows = [json.loads(l) for l in SAMPLE.read_text(encoding="utf-8").splitlines() if l.strip()]
    return TagIndex.build(rows)


@pytest.fixture
def fetched():
    return {
        match_key(n): Card(n, "Sorcery", f"https://s.test/{n}", oid) for n, oid in OIDS.items()
    }


def slugs(counts):
    return {c.tag.slug: c.cards for c in counts}


def test_counts_copies_and_splits_direct_from_inherited(index, fetched):
    stats = count.count_tags(moxfield.parse(CSV, include_proxies=True), fetched, index)
    assert (stats.total, stats.tagged) == (4, 3)
    assert slugs(stats.direct) == {"sweeper": 3, "ritual": 2}
    assert slugs(stats.inherited) == {"removal": 3, "ramp": 2}
    assert stats.unknown == ["Nonexistent"] and stats.untagged == ["Plains"]
    assert stats.direct[0].tag.slug == "sweeper"


def test_proxies_are_excluded_by_default(index, fetched):
    stats = count.count_tags(moxfield.parse(CSV), fetched, index)
    assert slugs(stats.direct) == {"sweeper": 2, "ritual": 2}


def test_no_known_card_is_an_error(index):
    with pytest.raises(MtgUtilsError):
        count.count_tags(moxfield.parse(CSV), {}, index)


def test_oracle_id_from_card_face():
    data = {"name": "A // B", "scryfall_uri": "https://s.test/x", "card_faces": [
        {"type_line": "Creature", "oracle_id": "face-id"}, {}]}
    assert _card(data).oracle_id == "face-id"
    assert _card({**data, "oracle_id": "top"}).oracle_id == "top"


def test_exclude_patterns_hide_tags_but_not_tagged_count(index, fetched):
    deck = moxfield.parse(CSV, include_proxies=True)
    stats = count.count_tags(deck, fetched, index, ["rit*", "removal"])
    assert slugs(stats.direct) == {"sweeper": 3}
    assert slugs(stats.inherited) == {"ramp": 2}
    assert stats.tagged == 3


def test_wanted_tag_lists_cards_including_children(index, fetched):
    deck = moxfield.parse(CSV, include_proxies=True)
    removal, ritual = index.tag_by_slug("removal"), index.tag_by_slug("ritual")
    stats = count.count_tags(deck, fetched, index, wanted=[removal, ritual])
    (_, via_child), (_, direct) = stats.matches
    assert [(m.name, m.copies, m.direct) for m in via_child] == [
        ("Pyroclasm", 1, False), ("Wrath", 2, False)]
    assert [(m.name, m.direct) for m in direct] == [("Wrath", True)]
