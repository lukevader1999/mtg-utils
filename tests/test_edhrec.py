import json

import pytest

from mtg_utils import edhrec
from mtg_utils.errors import MtgUtilsError


def raw(*groups):
    return {"container": {"json_dict": {"cardlists": [
        {"tag": tag, "header": tag, "cardviews": [
            {"name": n, "lift": lift, "synergy": 0.1, "num_decks": 50, "potential_decks": 200}
            for n, lift in cards] } for tag, cards in groups]}}}


SAMPLE = raw(
    ("highliftcards", [("Sol Ring", 9.0)]),
    ("creatures", [("Grave Titan", 5.5), ("Sol Ring", 1.0)]),
    ("manaartifacts", [("Sol Ring", 2.0)]),
    ("utilitylands", [("Command Tower", 1.2)]),
    ("somethingnew", [("Odd Card", 0.5)]),
)
SAMPLE["container"]["json_dict"]["cardlists"].insert(
    0, {"tag": "newcards", "header": "n", "cardviews": [
        {"name": "Volcanic Salvo", "lift": 33.8, "synergy": 0.1, "num_decks": 5, "potential_decks": 100}]})


def test_commander_slug():
    assert edhrec.commander_slug("Saruman, the White Hand") == "saruman-the-white-hand"
    assert edhrec.commander_slug("Atraxa, Praetors' Voice") == "atraxa-praetors-voice"
    assert edhrec.commander_slug("Lord of the Nazgûl") == "lord-of-the-nazgul"
    assert edhrec.commander_slug("Esika, God of the Tree // The Prismatic Bridge") == "esika-god-of-the-tree"


def test_parse_groups_and_dedupe():
    cards = {c.name: c for c in edhrec.parse(SAMPLE)}
    assert cards["Grave Titan"].group == "creature"
    # "highliftcards" ist eine Sammelliste und zählt nicht; bei Dubletten gewinnt die erste Typliste
    assert cards["Sol Ring"].group == "creature" and cards["Sol Ring"].lift == 1.0
    assert len(cards) == 5
    # nur in einer Sammelliste: bleibt erhalten (oft der höchste Lift), Gruppe unbekannt
    assert cards["Volcanic Salvo"].group == edhrec.UNGROUPED and cards["Volcanic Salvo"].lift == 33.8
    assert cards["Command Tower"].group == "land" and cards["Odd Card"].group == "other"
    assert cards["Grave Titan"].inclusion == 0.25


@pytest.mark.parametrize("bad", [{}, {"container": 1}, raw(), {"container": {"json_dict": {"cardlists": "x"}}}])
def test_parse_rejects_unexpected(bad):
    with pytest.raises(MtgUtilsError):
        edhrec.parse(bad)


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


def make(tmp_path, fetch, clock=None, max_age=100):
    return edhrec.EdhrecStore(tmp_path / "edhrec", fetch, max_age=max_age, now=clock or Clock())


def test_store_caches_and_refreshes(tmp_path):
    calls, clock = [], Clock()

    def fetch(slug):
        calls.append(slug)
        return SAMPLE

    store = make(tmp_path, fetch, clock)
    page = store.get("saruman")
    assert not page.stale and page.fetched == 1000.0 and calls == ["saruman"]
    store.get("saruman")
    assert calls == ["saruman"]  # frisch: aus der Datei
    clock.now += 101
    store.get("saruman")
    assert calls == ["saruman", "saruman"]  # abgelaufen: neu geladen
    store.get("saruman", refresh=True)
    assert len(calls) == 3


def test_store_survives_restart_and_keeps_stale_data(tmp_path):
    clock = Clock()
    make(tmp_path, lambda s: SAMPLE, clock).get("saruman")
    clock.now += 10_000_000  # viel später, EDHREC antwortet nicht mehr

    def broken(slug):
        raise MtgUtilsError("EDHREC nicht erreichbar (weg).")

    page = make(tmp_path, broken, clock).get("saruman")
    assert page.stale and "nicht erreichbar" in page.error and len(page.cards) == 5
    changed = make(tmp_path, lambda s: {"container": {}}, clock).get("saruman")
    assert changed.stale and "Datenformat" in changed.error  # neues Format: alte Daten bleiben
    assert (tmp_path / "edhrec" / "saruman.json").exists()


def test_store_errors_without_saved_data(tmp_path):
    def broken(slug):
        raise MtgUtilsError("EDHREC kennt keinen Commander.")

    with pytest.raises(MtgUtilsError, match="kennt keinen"):
        make(tmp_path, broken).get("nobody")
    assert not (tmp_path / "edhrec" / "nobody.json").exists()
    with pytest.raises(MtgUtilsError, match="Ungültig"):
        make(tmp_path, lambda s: SAMPLE).get("../x")


def test_store_ignores_damaged_file(tmp_path):
    folder = tmp_path / "edhrec"
    folder.mkdir()
    (folder / "saruman.json").write_text("kaputt", encoding="utf-8")
    page = make(tmp_path, lambda s: SAMPLE).get("saruman")
    assert not page.stale and json.loads((folder / "saruman.json").read_text(encoding="utf-8"))["raw"]
