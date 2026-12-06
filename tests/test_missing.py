from pathlib import Path

import pytest

from mtg_utils import cli, scryfall
from mtg_utils.collection import moxfield
from mtg_utils.collection.models import Collection
from mtg_utils.errors import MtgUtilsError
from mtg_utils.markdown import split_row
from mtg_utils.missing import compare, note, search
from mtg_utils.missing.models import SetCard

CSV = Path(__file__).parent / "fixtures" / "collection.csv"


def card(name, rarity="rare"):
    slug = name.lower().replace(" ", "-")
    return SetCard(name, rarity, f"https://scryfall.test/{slug}")


SMAUG = card("Smaug the Magnificent", "mythic")
STING = card("Sting, Bilbo's Sword")
RING = card("Sol Ring")
CARDS = [SMAUG, STING, RING]


def run(text, missing=(SMAUG, STING), total=3):
    return note.update(text, "HOB", total, list(missing))


def buy(text, name, value="x"):
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if f"[{name}]" in line:
            cells = split_row(line)
            cells[0] = value
            lines[i] = "| " + " | ".join(cells) + " |"
    return "\n".join(lines)


# --- Collection (Adapter) ---


def test_moxfield_sums_all_printings_and_ignores_proxies():
    collection = moxfield.parse(CSV.read_text(encoding="utf-8"))
    assert collection.amount("Sol Ring") == 3
    assert collection.owns("Delver of Secrets")
    assert not collection.owns("Smaug the Magnificent")


def test_moxfield_accepts_bom():
    assert moxfield.parse("﻿" + CSV.read_text(encoding="utf-8")).owns("Sol Ring")


@pytest.mark.parametrize(
    "text, message",
    [
        ('"Foo","Bar"\n"1","x"\n', "Spalte"),
        ('"Count","Name"\n"x","Sol Ring"\n', "Zeile 2"),
        ('"Count","Name"\n"1",""\n', "Zeile 2"),
    ],
)
def test_moxfield_errors(text, message):
    with pytest.raises(MtgUtilsError, match=message):
        moxfield.parse(text)


# --- Abgleich ---


def test_missing_cards_any_printing_counts():
    collection = Collection()
    collection.add("Sol Ring", 1)
    assert compare.missing_cards(CARDS, collection) == [SMAUG, STING]


# --- Notiz ---


def test_update_groups_sorts_and_counts():
    text, stats = run("")
    assert "## Mythic (1)" in text and "## Rare (1)" in text
    assert text.index("## Mythic") < text.index("## Rare")
    assert "*Set hob: 1 von 3 vorhanden, 2 fehlen*" in text
    assert (stats.owned, stats.missing, stats.added) == (1, 2, [SMAUG.name, STING.name])


def test_second_run_changes_nothing():
    first, _ = run("")
    second, stats = run(first)
    assert second == first
    assert stats.added == [] and stats.removed == []


def test_marks_and_own_columns_survive_and_owned_cards_vanish():
    text, _ = run("")
    text = buy(text, "Sting, Bilbo's Sword")
    text, stats = run(text, missing=[STING], total=3)
    assert "Smaug" not in text and "## Mythic" not in text
    assert stats.removed == [SMAUG.name]
    assert note.marked_names(text) == [STING.name]


def test_new_cards_are_marked_and_unmarking_sticks():
    text, _ = run("")
    assert note.marked_names(text) == [SMAUG.name, STING.name]
    text = buy(text, "Sting, Bilbo's Sword", "")
    text, stats = run(text, missing=[SMAUG, STING, RING], total=3)
    assert note.marked_names(text) == [SMAUG.name, RING.name]
    assert stats.added == [RING.name]
    assert run(run(text, missing=[SMAUG, STING, RING])[0], missing=[SMAUG, STING, RING])[0] == run(text, missing=[SMAUG, STING, RING])[0]


def test_user_text_is_kept():
    text, _ = run("# Titel\n\nText davor\n")
    assert "# Titel\n\nText davor\n\n## Mythic" in text
    again, _ = run(text.replace("## Rare (1)", "Zwischentext\n\n## Rare (1)"))
    assert "Zwischentext" in again


def test_table_without_name_column_aborts():
    with pytest.raises(MtgUtilsError, match="Spalte 'Name'"):
        run("## Rare (1)\n| A | B |\n| - | - |\n| 1 | 2 |\n")


def test_total_needs_price_column():
    text, _ = run("")
    assert note.set_total(text) == (text, None)


# --- Scryfall-Suche ---


def test_search_paginates_and_cleans_urls(monkeypatch):
    urls = []
    pages = {
        0: {
            "has_more": True,
            "next_page": "https://api.test/page2",
            "data": [
                {"name": "A", "rarity": "rare", "scryfall_uri": "https://s.test/a?utm_source=api"}
            ],
        },
        1: {"has_more": False, "data": [{"name": "B", "rarity": "mythic", "scryfall_uri": "https://s.test/b"}]},
    }

    def get(url, payload=None, not_found=""):
        urls.append(url)
        return pages[len(urls) - 1]

    monkeypatch.setattr(scryfall, "request_json", get)
    monkeypatch.setattr(search.time, "sleep", lambda s: None)
    cards = search.fetch_set("HOB", ("mythic", "rare"))
    assert [c.name for c in cards] == ["A", "B"]
    assert cards[0].url == "https://s.test/a"
    assert "e%3Ahob" in urls[0] and urls[1] == "https://api.test/page2"


def test_search_rejects_bad_set_code():
    with pytest.raises(MtgUtilsError, match="Set-Code"):
        search.fetch_set("x y", ("rare",))


# --- CLI ---


@pytest.fixture
def wired(monkeypatch, catalog, guide):
    monkeypatch.setattr(cli, "load_data", lambda refresh: (catalog, guide))
    monkeypatch.setattr(search, "fetch_set", lambda code, rarities: CARDS)


def test_cli_marks_all_by_default_and_exports(tmp_path, wired, capsys):
    path = tmp_path / "n.md"
    assert cli.main(["missing", str(path), "--set", "hob", "--collection", str(CSV)]) == 0
    text = path.read_text(encoding="utf-8")
    assert "Smaug the Magnificent" in text and "[Sol Ring]" not in text
    assert cli.main(["missing", str(path), "--export"]) == 0
    wants = (tmp_path / "n-wants.txt").read_text(encoding="utf-8")
    assert wants == "1 Smaug the Magnificent\n1 Sting, Bilbo's Sword\n"
    path.write_text(buy(text, "Smaug the Magnificent", ""), encoding="utf-8")
    assert cli.main(["missing", str(path), "--export"]) == 0
    wants = (tmp_path / "n-wants.txt").read_text(encoding="utf-8")
    assert wants == "1 Sting, Bilbo's Sword\n"


def test_cli_total_counts_marked_rows_only(tmp_path, wired, capsys):
    path = tmp_path / "n.md"
    args = ["missing", str(path), "--set", "hob", "--collection", str(CSV)]
    cli.main(args)
    # Die Fixture hat für beide Karten keinen Preis; gezählt wird, was markiert ist.
    first = path.read_text(encoding="utf-8")
    assert "markiert 0,00 € (ohne Preis: 2)" in first
    path.write_text(buy(first, "Sting, Bilbo's Sword", ""), encoding="utf-8")
    cli.main(args)
    second = path.read_text(encoding="utf-8")
    assert "markiert 0,00 € (ohne Preis: 1), alle fehlenden" in second
    assert cli.main(args) == 0
    assert path.read_text(encoding="utf-8") == second


def test_cli_sorts_by_trend_price_and_is_stable(tmp_path, wired):
    path = tmp_path / "n.md"
    args = ["missing", str(path), "--set", "hob", "--collection", str(CSV)]
    cli.main(args)
    first = path.read_text(encoding="utf-8")
    prices = [
        note._cents(split_row(line), 3)
        for line in first.splitlines()
        if line.startswith("|") and "scryfall.test" in line
    ]
    ranked = [p for p in prices if p is not None]
    assert ranked == sorted(ranked, reverse=True)
    cli.main(args)
    assert path.read_text(encoding="utf-8") == first


def test_cli_dry_run_writes_nothing(tmp_path, wired):
    path = tmp_path / "n.md"
    assert cli.main(["missing", str(path), "--set", "hob", "--collection", str(CSV), "--dry-run"]) == 0
    assert not path.exists()


def test_cli_set_and_collection_from_frontmatter(tmp_path, wired):
    (tmp_path / "c.csv").write_text(CSV.read_text(encoding="utf-8"), encoding="utf-8")
    path = tmp_path / "n.md"
    path.write_text("---\nmissing-set: hob\ncollection-file: c.csv\n---\n", encoding="utf-8")
    assert cli.main(["missing", str(path)]) == 0
    assert "Set hob" in path.read_text(encoding="utf-8")


def test_cli_errors(tmp_path, wired, capsys):
    path = tmp_path / "n.md"
    assert cli.main(["missing", str(path), "--collection", str(CSV)]) == 1
    assert "Kein Set" in capsys.readouterr().err
    assert cli.main(["missing", str(path), "--export"]) == 1
    assert "markiert" in capsys.readouterr().err
