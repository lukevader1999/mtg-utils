import os
from pathlib import Path

import pytest

from mtg_utils import cli
from mtg_utils.errors import MtgUtilsError
from mtg_utils.markdown import frontmatter_value, split_row
from mtg_utils.wants import note, parser, scryfall
from mtg_utils.wants.models import Card, Entry, Wishlist
from mtg_utils.wants.names import match_key

PAGE = Path(__file__).parent / "fixtures" / "wants.html"
DELVER = "Delver of Secrets // Insectile Aberration"
CARDS = {
    match_key(name): Card(name, type_line, url)
    for name, type_line, url in [
        ("Sol Ring", "Artifact", "https://scryfall.test/sol"),
        (DELVER, "Creature — Human // Creature — Insect", "https://scryfall.test/delver"),
        ("Soul's Fire", "Instant", "https://scryfall.test/fire"),
    ]
}


def wishlist(*entries, list_id="12345"):
    return Wishlist(list_id, tuple(Entry(*e) for e in entries))


FULL = wishlist(
    ("Sol Ring", 1), ("Delver of Secrets / Insectile Aberration", 2), ("Soul's Fire", 1)
)


def update(text, wants=FULL):
    return note.update(text, wants, CARDS)


def set_function(text, card, value):
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if f"[{card}]" in line:
            cells = split_row(line)
            cells[2] = value
            lines[i] = "| " + " | ".join(cells) + " |"
    return "\n".join(lines)


def section(text, heading):
    return text.split(f"## {heading}")[1].split("\n## ")[0]


def test_parser_reads_fixture():
    assert parser.parse(PAGE.read_text(encoding="utf-8")) == FULL


@pytest.mark.parametrize(
    "old, new, message",
    [
        ("3 Wants - 4 Cards", "4 Wants - 5 Cards", "unvollständig"),
        ("3 Wants - 4 Cards", "Wants", "Zähler"),
        ('id="WantsListTable"', 'id="Login"', "Keine Karten"),
        ("Wants/12345/ccc", "Wants/777/ccc", "Listen-ID"),
    ],
)
def test_parser_aborts(old, new, message):
    html = PAGE.read_text(encoding="utf-8").replace(old, new)
    with pytest.raises(MtgUtilsError, match=message):
        parser.parse(html)


@pytest.mark.parametrize(
    "type_line, group",
    [
        ("Artifact Creature — Golem", "Creature"),
        ("Artifact Land", "Land"),
        ("Legendary Planeswalker — Jace", "Planeswalker"),
        ("Sorcery // Land", "Sorcery"),
        ("Kindred Instant — Goblin", "Instant"),
        ("Conspiracy", "Sonstiges"),
    ],
)
def test_type_groups(type_line, group):
    assert note.group_of(type_line) == group


def test_new_block_is_appended_and_grouped():
    text, stats = update("# Titel\nText")
    assert text.startswith("# Titel\nText\n\n%% mtg-wants:start 12345 %%\n## Creature (2)\n")
    assert text.endswith("\n%% mtg-wants:end %%\n")
    assert text.index("## Creature") < text.index("## Instant") < text.index("## Artifact")
    assert "[Sol Ring](https://scryfall.test/sol)" in section(text, "Artifact")
    assert (stats.cards, len(stats.added), stats.removed) == (4, 3, [])


def test_duplicates_are_added():
    text, _ = update("", wishlist(("Soul's Fire", 1), ("Soul's Fire (V.2)", 2)))
    assert "## Instant (3)" in text
    assert text.count("[Soul's Fire]") == 1


def test_unknown_name_goes_to_other_group():
    text, stats = update("", wishlist(("Sodde Verdure", 1)))
    assert "| Sodde Verdure |" in section(text, "Sonstiges (1)")
    assert stats.unknown == ["Sodde Verdure"]


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_second_run_changes_nothing(newline):
    first = update(f"﻿Vorher{newline}")[0]
    second, stats = update(first)
    assert second == first
    assert (stats.added, stats.removed) == ([], [])
    if newline == "\r\n":
        assert "\n" not in first.replace("\r\n", "")


def test_own_and_price_columns_survive_with_prices(transform):
    text = set_function(update("")[0], "Sol Ring", "ramp \\| mana") + "\nDanach\n"
    priced = transform(text)[0]
    again = update(priced)[0]
    assert again == priced
    assert "ramp \\| mana" in again and "0,30 €" in again
    assert again.endswith("%% mtg-wants:end %%\n\nDanach\n")


def test_own_entries_follow_card_to_another_type():
    text = set_function(update("")[0], "Sol Ring", "ramp")
    cards = dict(CARDS)
    cards[match_key("Sol Ring")] = Card("Sol Ring", "Land", "https://scryfall.test/sol")
    assert "ramp" in section(note.update(text, FULL, cards)[0], "Land")


def test_removed_and_returned_cards():
    text = set_function(update("")[0], "Sol Ring", "ramp")
    rest = wishlist(("Delver of Secrets", 2))
    removed, stats = update(text, rest)
    assert sorted(stats.removed) == ["Sol Ring", "Soul's Fire"]
    assert "ramp" in section(removed, "Nicht mehr auf der Wishlist")
    assert "Soul's Fire" not in removed
    again, stats = update(removed, rest)
    assert again == removed and stats.removed == []
    back, stats = update(removed)
    assert "ramp" in section(back, "Artifact")
    assert "Nicht mehr" not in back
    assert sorted(stats.added) == ["Sol Ring", "Soul's Fire"]


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda t: t.replace("## Instant", "Meine Notiz\n## Instant"), "eigener Inhalt"),
        (lambda t: t.replace("## Instant", "```\nx\n```\n## Instant"), "eigener Inhalt"),
        (lambda t: t.replace("%% mtg-wants:end %%", ""), "unvollständig"),
        (lambda t: t + t, "mehrfach"),
        (lambda t: t.replace("start 12345", "start 999"), "Liste 999"),
        (lambda t: t.replace("## Instant", "| X |\n|---|\n| y |\n\n## Instant"), "ohne Spalte"),
    ],
)
def test_block_is_protected(change, message):
    with pytest.raises(MtgUtilsError, match=message):
        update(change(update("")[0]))


def test_marker_in_code_block_is_ignored():
    example = "```\n%% mtg-wants:start 1 %%\n```\n"
    assert update(example)[0].startswith(example + "\n%% mtg-wants:start 12345 %%")


def test_scryfall_batches_and_matches(monkeypatch):
    sent = []

    def post(payload):
        sent.append(payload["identifiers"])
        card = {
            "name": DELVER,
            "type_line": "Creature // Creature",
            "scryfall_uri": "https://scryfall.com/card/a/1/x?utm_source=api",
        }
        return {"data": [card]}

    monkeypatch.setattr(scryfall, "_post", post)
    monkeypatch.setattr(scryfall.time, "sleep", lambda seconds: None)
    names = ["Delver of Secrets / Insectile Aberration"] + [f"Karte {i}" for i in range(80)]
    cards = scryfall.fetch(names)
    assert [len(batch) for batch in sent] == [75, 6]
    assert sent[0][0] == {"name": "Delver of Secrets"}
    assert cards[match_key(names[0])].url == "https://scryfall.com/card/a/1/x"


def test_cli_creates_note_and_dry_run_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(scryfall, "fetch", lambda names: CARDS)
    target = tmp_path / "Wunsch Länder.md"
    assert cli.main(["wants", str(target), "--page", str(PAGE), "--dry-run"]) == 0
    assert os.listdir(tmp_path) == []
    assert cli.main(["wants", str(target), "--page", str(PAGE)]) == 0
    assert "## Artifact (1)" in target.read_text(encoding="utf-8")
    assert "Karten: 4, neu: 3, entfernt: 0" in capsys.readouterr().out
    assert os.listdir(tmp_path) == [target.name]


@pytest.mark.parametrize(
    "value",
    [
        r"C:\Meine Listen\w.html",
        r'"C:\Meine Listen\w.html"',
        r'"C:\\Meine Listen\\w.html"',
        r"'C:\Meine Listen\w.html'",
        r"""'"C:\Meine Listen\w.html"'""",
        r'"\"C:\\Meine Listen\\w.html\""',
    ],
)
def test_frontmatter_path_spellings(value):
    text = f"\ufeff---\r\ntags: [a]\r\nwants-page: {value}\r\n---\r\nText"
    assert frontmatter_value(text, "wants-page") == r"C:\Meine Listen\w.html"


@pytest.mark.parametrize(
    "text",
    ["", "wants-page: x", "---\nwants-page:\n---\n", "Text\n---\nwants-page: x\n---\n"],
)
def test_frontmatter_value_missing(text):
    assert frontmatter_value(text, "wants-page") == ""


@pytest.mark.parametrize("relative", [True, False])
def test_cli_reads_page_from_frontmatter(tmp_path, monkeypatch, relative):
    monkeypatch.setattr(scryfall, "fetch", lambda names: CARDS)
    page = tmp_path / "Meine Liste.html"
    page.write_bytes(PAGE.read_bytes())
    head = f"---\nwants-page: {page.name if relative else page}\n---\n"
    target = tmp_path / "Notiz.md"
    target.write_text(head, encoding="utf-8")
    assert cli.main(["wants", str(target)]) == 0
    text = target.read_text(encoding="utf-8")
    assert text.startswith(head + "\n%% mtg-wants:start 12345 %%")


def test_cli_without_page_explains_property(tmp_path, capsys):
    target = tmp_path / "Notiz.md"
    target.write_text("Text\n", encoding="utf-8")
    assert cli.main(["wants", str(target)]) == 1
    assert "wants-page" in capsys.readouterr().err
    assert target.read_text(encoding="utf-8") == "Text\n"
