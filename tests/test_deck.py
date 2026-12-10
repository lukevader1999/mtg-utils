import json
from pathlib import Path

import pytest

from mtg_utils import cards as card_search, cli
from mtg_utils.cards import Card, _card
from mtg_utils.collection import moxfield
from mtg_utils.deck import count, note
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


def _stats(index, fetched):
    return count.count_tags(moxfield.parse(CSV, include_proxies=True), fetched, index)


def test_note_is_created_and_second_run_changes_nothing(index, fetched):
    stats = _stats(index, fetched)
    first = note.update("", stats, 25)
    assert first.startswith("*Deck: 4 Karten, 3 mit Tags*\n\n## Tags (direkt)\n")
    assert "## Oberkategorien" in first and "otag%3Asweeper" in first
    assert "75 %" in first
    assert note.update(first, stats, 25) == first


def test_note_replaces_sections_and_keeps_other_text(index, fetched):
    stats = _stats(index, fetched)
    old = "---\nx: 1\n---\n\nMein Text\n\n## Tags (direkt)\n| Tag | Karten | Anteil |\n|---|---|---|\n| a | 1 | 1 % |\n\nNachher\n"
    new = note.update(old, stats, 1).replace("\r\n", "\n")
    assert new.startswith("---\nx: 1\n---\n\n*Deck: 4 Karten, 3 mit Tags*\n\nMein Text")
    assert "Nachher" in new and "| a " not in new
    assert new.count("sweeper") >= 1 and new.count("ritual") == 0  # --top 1
    assert note.update(new, stats, 1) == new


def test_note_keeps_crlf(index, fetched):
    stats = _stats(index, fetched)
    out = note.update("Text\r\n", stats, 25)
    assert "\r\n" in out and "\n" not in out.replace("\r\n", "")


@pytest.fixture
def deck_files(tmp_path, monkeypatch, index, fetched):
    monkeypatch.setattr(card_search, "fetch", lambda names: fetched)
    monkeypatch.setattr(cli.tags_bulk, "load_index", lambda refresh=False: index)
    csv = tmp_path / "deck.csv"
    csv.write_text(CSV, encoding="utf-8")
    return tmp_path / "Notiz.md", csv


def test_cli_writes_note(deck_files, capsys):
    path, csv = deck_files
    assert cli.main(["deck", str(path), "--deck", str(csv)]) == 0
    assert "sweeper" in path.read_text(encoding="utf-8")
    out = capsys.readouterr().out
    assert "Deck: 4 Karten, 3 mit Tags" in out and "Nicht gefunden: Nonexistent" in out


def test_cli_dry_run_writes_nothing(deck_files):
    path, csv = deck_files
    assert cli.main(["deck", str(path), "--deck", str(csv), "--dry-run"]) == 0
    assert not path.exists()


def test_cli_deck_from_frontmatter(deck_files):
    path, _ = deck_files
    path.write_text("---\ndeck-file: deck.csv\n---\n", encoding="utf-8")
    assert cli.main(["deck", str(path)]) == 0
    assert "## Tags (direkt)" in path.read_text(encoding="utf-8")


def test_cli_without_deck_is_an_error(deck_files, capsys):
    path, _ = deck_files
    assert cli.main(["deck", str(path)]) == 1
    assert "deck-file" in capsys.readouterr().err


def test_exclude_patterns_hide_tags_but_not_tagged_count(index, fetched):
    deck = moxfield.parse(CSV, include_proxies=True)
    stats = count.count_tags(deck, fetched, index, ["rit*", "removal"])
    assert slugs(stats.direct) == {"sweeper": 3}
    assert slugs(stats.inherited) == {"ramp": 2}
    assert stats.tagged == 3


def test_cli_default_blacklist_and_overrides(deck_files, monkeypatch):
    path, csv = deck_files
    monkeypatch.setattr(cli.deck_config, "DEFAULT_BLACKLIST", ("sweeper",))
    assert cli.main(["deck", str(path), "--deck", str(csv)]) == 0
    assert "otag%3Asweeper" not in path.read_text(encoding="utf-8")
    assert cli.main(["deck", str(path), "--deck", str(csv), "--no-blacklist"]) == 0
    assert "otag%3Asweeper" in path.read_text(encoding="utf-8")
    assert cli.main(["deck", str(path), "--deck", str(csv), "--no-blacklist", "--exclude", "swe*"]) == 0
    assert "otag%3Asweeper" not in path.read_text(encoding="utf-8")


def test_links_filter_on_deck_color_identity(index):
    data = {"name": "X", "scryfall_uri": "https://s.test/x", "type_line": "Sorcery",
            "oracle_id": A, "color_identity": ["R", "U"]}
    cards = {match_key("Wrath"): _card(data)}
    stats = count.count_tags(moxfield.parse(CSV), cards, index)
    assert stats.colors == "UR"
    assert "otag%3Asweeper+id%3C%3Dur)" in note.update("", stats, 5)
    stats.colors = ""
    assert "id%3C%3Dc)" in note.update("", stats, 5)


def test_wanted_tag_lists_cards_including_children(index, fetched):
    deck = moxfield.parse(CSV, include_proxies=True)
    removal, ritual = index.tag_by_slug("removal"), index.tag_by_slug("ritual")
    stats = count.count_tags(deck, fetched, index, wanted=[removal, ritual])
    (_, via_child), (_, direct) = stats.matches
    assert [(m.name, m.copies, m.direct) for m in via_child] == [
        ("Pyroclasm", 1, False), ("Wrath", 2, False)]
    assert [(m.name, m.direct) for m in direct] == [("Wrath", True)]
    out = note.update("", stats, 5)
    assert "## Karten: Removal" in out and "## Karten: Ritual" in out
    assert note.update(out, stats, 5) == out
    assert sorted(note.marked_slugs(out)) == ["removal", "ritual"]
    stats.matches = []
    assert "## Karten:" not in note.update(out, stats, 5)


def test_cli_tag_option(deck_files):
    path, csv = deck_files
    assert cli.main(["deck", str(path), "--deck", str(csv), "--tag", "wipe"]) == 0
    assert "## Karten: Sweeper" in path.read_text(encoding="utf-8")
    assert cli.main(["deck", str(path), "--deck", str(csv), "--tag", "nope"]) == 1


def test_marking_in_table_adds_card_section_and_persists(deck_files):
    path, csv = deck_files
    assert cli.main(["deck", str(path), "--deck", str(csv)]) == 0
    text = path.read_text(encoding="utf-8")
    assert "## Karten:" not in text
    lines = text.splitlines()
    row = next(i for i, l in enumerate(lines) if "otag%3Asweeper+" in l)
    lines[row] = lines[row].rstrip(" |") + " | x |"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert cli.main(["deck", str(path), "--deck", str(csv), "--top", "1"]) == 0
    again = path.read_text(encoding="utf-8")
    assert "## Karten: Sweeper" in again and note.marked_slugs(again) == ["sweeper"]
    assert cli.main(["deck", str(path), "--deck", str(csv), "--top", "1"]) == 0
    assert path.read_text(encoding="utf-8") == again
