import pytest

from mtg_utils import cli
from mtg_utils.collection import moxfield, textlist

CSV = (
    '"Count","Name","Edition","Proxy"\n'
    '"2","Wrath of God","a","False"\n'
    '"1","Sol Ring","b","False"\n'
    '"1","sol ring","c","False"\n'
    '"1","Pyroclasm","d","True"\n'
    '"1","Delver of Secrets // Insectile Aberration","e","False"\n'
)


def test_to_text_sorted_and_summed():
    text = textlist.to_text(moxfield.parse(CSV, include_proxies=True))
    assert text == (
        "1 Delver of Secrets // Insectile Aberration\n"
        "1 Pyroclasm\n2 Sol Ring\n2 Wrath of God\n"
    )


def test_cli_writes_next_to_csv(tmp_path, capsys):
    csv = tmp_path / "deck.csv"
    csv.write_text(CSV, encoding="utf-8")
    assert cli.main(["textlist", str(csv)]) == 0
    assert (tmp_path / "deck.txt").read_text(encoding="utf-8").startswith("1 Delver")
    assert "4 Zeilen (6 Karten)" in capsys.readouterr().out


def test_cli_output_stdout_and_proxies(tmp_path, capsys):
    csv = tmp_path / "deck.csv"
    csv.write_text(CSV, encoding="utf-8")
    target = tmp_path / "out" / "x.txt"
    target.parent.mkdir()
    assert cli.main(["textlist", str(csv), "-o", str(target), "--no-proxies"]) == 0
    assert "Pyroclasm" not in target.read_text(encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["textlist", str(csv), "--stdout"]) == 0
    assert "1 Pyroclasm" in capsys.readouterr().out
    assert cli.main(["textlist", str(csv), "--dry-run"]) == 0
    assert not (tmp_path / "deck.txt").exists()


def test_cli_errors(tmp_path, capsys):
    assert cli.main(["textlist", str(tmp_path / "nope.csv")]) == 1
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n", encoding="utf-8")
    assert cli.main(["textlist", str(bad)]) == 1
    csv = tmp_path / "deck.csv"
    csv.write_text(CSV, encoding="utf-8")
    assert cli.main(["textlist", str(csv), "-o", str(csv)]) == 1
    assert "Fehler" in capsys.readouterr().err
