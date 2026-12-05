import pytest

from mtg_utils.errors import MtgUtilsError
from mtg_utils.markdown import card_name, split_row

STAND = "*Cardmarket-Preise, Stand: 05.12.2026*"


def rows(text: str) -> list[list[str]]:
    return [split_row(l) for l in text.splitlines() if l.startswith("|")]


def test_old_price_column_is_replaced_in_place(transform):
    new, stats = transform("| Name | Preis | Notiz |\n|---|---|---|\n| Sol Ring | 9 € | x |\n")
    header, _, row = rows(new)
    assert header == ["Name", "Preis low", "Preis Trend", "Notiz", "Link"]
    assert row[:4] == ["Sol Ring", "0,30 €", "0,84 €", "x"]
    assert (stats.tables, stats.found) == (1, 1)


def test_missing_columns_are_appended(transform):
    new, _ = transform("| Farbe | Name |\n|---|---|\n| W | Sol Ring |\n")
    assert rows(new)[0] == ["Farbe", "Name", "Preis low", "Preis Trend", "Link"]


def test_filled_target_columns_are_overwritten(transform):
    new, _ = transform(
        "| Name | Preis low | Preis Trend | Link |\n|-|-|-|-|\n| Sol Ring | 1 | 2 | 3 |\n"
    )
    assert rows(new)[2][1:3] == ["0,30 €", "0,84 €"]
    assert rows(new)[2][3].startswith("[Cardmarket](")


def test_empty_name_stays_empty(transform):
    new, stats = transform("| Name | Preis |\n|---|---|\n| | 5 € |\n")
    assert rows(new)[2] == ["", "", "", ""]
    assert stats.found == 0 and stats.not_found == []


@pytest.mark.parametrize(
    "cell",
    [
        "[Sol Ring](https://scryfall.com/card/x/1/sol-ring)",
        "[Sol Ring](https://example.org/a_(b)?x=1&y=2)",
    ],
)
def test_linked_name_is_matched_and_kept(transform, cell):
    new, _ = transform(f"| Name |\n|---|\n| {cell} |\n")
    assert rows(new)[2][:3] == [cell, "0,30 €", "0,84 €"]


def test_unknown_linked_name_reports_link_text_only(transform):
    new, stats = transform("| Name |\n|---|\n| [Sodde Verdure](https://x.test) |\n")
    assert rows(new)[2][1] == 'Nichts gefunden zu "Sodde Verdure"'
    assert stats.not_found == ["Sodde Verdure"]


def test_card_name_only_unwraps_a_single_link():
    assert card_name("[[Sol Ring]]") == "[[Sol Ring]]"
    assert card_name("[A](u) [B](v)") == "[A](u) [B](v)"


def test_pipe_in_message_is_escaped(transform):
    new, _ = transform("| Name |\n|---|\n| a\\|b |\n")
    assert 'Nichts gefunden zu "a\\|b"' in new
    assert len(rows(new)[2]) == 4


@pytest.mark.parametrize(
    "text",
    [
        "```\n| Name |\n|---|\n| Sol Ring |\n```\n",
        "~~~~md\n~~~\n| Name |\n|---|\n| Sol Ring |\n~~~~\n",
        "    | Name |\n    |---|\n    | Sol Ring |\n",
        "| Karte |\n|---|\n| Sol Ring |\n",
    ],
)
def test_code_blocks_and_other_tables_are_unchanged(transform, text):
    assert transform(text)[0] == text


def test_surrounding_text_is_unchanged_and_stand_is_on_top(transform):
    before = "# Titel\n\n- [[x|y]]  \n"
    after = "# Danach\nText ohne Ende"
    new, _ = transform(before + "| Name |\n|---|\n| Sol Ring |\n" + after)
    assert new.startswith(f"{STAND}\n\n{before}| Name")
    assert new.endswith(f"|\n{after}")


def test_single_stand_for_several_tables_below_frontmatter(transform):
    table = "| Name |\n|---|\n| Sol Ring |\n"
    new, _ = transform(f"---\na: b\n---\n\n{table}\n{table}")
    assert new.startswith(f"---\na: b\n---\n{STAND}\n\n| Name")
    assert new.count(STAND) == 1
    assert transform(new)[0] == new


def test_note_without_name_table_gets_no_stand(transform):
    assert transform("Text\n")[0] == "Text\n"


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize("trailing", [True, False])
def test_second_run_changes_nothing(transform, newline, trailing):
    text = newline.join(["﻿| Name | Preis |", "|---|---|", "| Sol Ring | |"])
    text += newline if trailing else ""
    first = transform(text)[0]
    assert transform(first)[0] == first
    assert first.count(STAND) == 1
    assert first.endswith(newline) == trailing
    assert first.startswith("﻿")
    if newline == "\r\n":
        assert "\n" not in first.replace("\r\n", "")


@pytest.mark.parametrize("trailing", ["\n", ""])
def test_old_stand_lines_below_tables_are_removed(transform, trailing):
    old = "*Cardmarket-Preise, Stand: 01.01.2020*"
    table = "| Name |\n|---|\n| Sol Ring |"
    new, _ = transform(f"{table}\n\n{old}\n\nEnde\n\n{table}\n\n{old}{trailing}")
    assert "2020" not in new and new.count(STAND) == 1
    assert new.startswith(f"{STAND}\n\n| Name")
    assert "|\n\nEnde\n\n| Name" in new
    assert new.endswith("|" + trailing)
    assert transform(new)[0] == new


def test_outdated_top_stand_is_updated(transform):
    new, _ = transform("*Cardmarket-Preise, Stand: 01.01.2020*\n\n| Name |\n|---|\n| Sol Ring |\n")
    assert new.startswith(f"{STAND}\n\n| Name")


def test_table_in_callout(transform):
    new, _ = transform("> | Name |\n> |---|\n> | Sol Ring |\n")
    assert all(line.startswith(">") for line in new.splitlines()[2:])
    assert transform(new)[0] == new


def test_extra_cells_abort(transform):
    with pytest.raises(MtgUtilsError, match="Zeile 3"):
        transform("| Name |\n|---|\n| Sol Ring | verloren |\n")
