import pytest

from mtg_utils import edhrec
from mtg_utils.errors import MtgUtilsError
from mtg_utils.precons import PreconStore

LIST = {"data": [
    {"name": "Mordor 1", "type": "Jumpstart", "fileName": "Mordor1_LTR"},
    {"name": "The Hosts of Mordor", "type": "Commander Deck", "fileName": "Mordor_LTC"},
]}
DECK = {"data": {"commander": [{"name": "Sauron"}], "mainBoard": [{"name": "Sol Ring"}, {"name": "Sol Ring"}]}}


def test_precon_name():
    assert edhrec.precon_name({"container": {"json_dict": {"card": {"precon": "X"}}}}) == "X"
    assert edhrec.precon_name({"container": {"json_dict": {}}}) == ""


def test_cards_are_fetched_once(tmp_path):
    urls = []

    def fetch(url):
        urls.append(url)
        return LIST if url.endswith("DeckList.json") else DECK

    store = PreconStore(tmp_path, fetch)
    assert store.cards("Hosts of Mordor") == ["Sauron", "Sol Ring"]
    assert store.cards("Hosts of Mordor") == ["Sauron", "Sol Ring"]
    assert len(urls) == 2 and urls[1].endswith("/decks/Mordor_LTC.json")


def test_unknown_precon(tmp_path):
    with pytest.raises(MtgUtilsError):
        PreconStore(tmp_path, lambda url: LIST).cards("Mordor 1")
    assert not list(tmp_path.iterdir())
