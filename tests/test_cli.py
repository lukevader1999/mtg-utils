import os

import pytest

from mtg_utils import cards, cli
from mtg_utils.errors import MtgUtilsError
from mtg_utils.prices import downloader
from mtg_utils.prices.catalog import parse_catalog

NOTE = "| Name |\r\n|---|\r\n| Sol Ring |\r\n"


@pytest.fixture
def note(tmp_path, monkeypatch, catalog, guide):
    monkeypatch.setattr(cli, "load_data", lambda refresh: (catalog, guide))
    monkeypatch.setattr(cards, "fetch", lambda names: {})
    path = tmp_path / "Länder Notiz.md"
    path.write_bytes(NOTE.encode())
    return path


def test_writes_note(note, capsys):
    assert cli.main(["prices", str(note)]) == 0
    assert "0,30 €" in note.read_bytes().decode()
    assert "Tabellen: 1, gefundene Karten: 1" in capsys.readouterr().out
    assert os.listdir(note.parent) == [note.name]


def test_dry_run_does_not_write(note, capsys):
    assert cli.main(["prices", str(note), "--dry-run"]) == 0
    assert note.read_bytes() == NOTE.encode()
    assert "+| Sol Ring" in capsys.readouterr().out


def test_download_error_leaves_note_unchanged(note, monkeypatch, capsys):
    def fail(refresh):
        raise MtgUtilsError("Download fehlgeschlagen")

    monkeypatch.setattr(cli, "load_data", fail)
    assert cli.main(["prices", str(note)]) == 1
    assert note.read_bytes() == NOTE.encode()
    assert "Download fehlgeschlagen" in capsys.readouterr().err


@pytest.mark.parametrize("content", [b"kein json", b'{"products": 1}'])
def test_invalid_download_is_not_cached(tmp_path, monkeypatch, content):
    monkeypatch.setattr(downloader, "_download", lambda url, t: t.write_bytes(content))
    with pytest.raises(MtgUtilsError):
        downloader.load("u", "c.json", parse_catalog, cache_dir=tmp_path)
    assert os.listdir(tmp_path) == []


def test_adds_remarks_column_and_keeps_entries(note):
    assert cli.main(["prices", str(note)]) == 0
    text = note.read_text(encoding="utf-8")
    assert text.count("Bemerkungen") == 1
    row = next(line for line in text.splitlines() if "Sol Ring |" in line)
    note.write_text(text.replace(row, row.rstrip(" |") + " | behalten |"), encoding="utf-8")
    assert cli.main(["prices", str(note)]) == 0
    again = note.read_text(encoding="utf-8")
    assert again.count("Bemerkungen") == 1 and "behalten" in again


def test_sorts_by_trend_unless_disabled(note):
    source = "| Name |\n|---|\n| Unbekannt |\n| Sol Ring |\n"
    note.write_text(source, encoding="utf-8")
    assert cli.main(["prices", str(note), "--no-sort"]) == 0
    text = note.read_text(encoding="utf-8")
    assert text.index("Unbekannt") < text.index("Sol Ring")
    assert cli.main(["prices", str(note)]) == 0
    text = note.read_text(encoding="utf-8")
    assert text.index("Sol Ring") < text.index("Unbekannt")
