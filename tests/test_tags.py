import gzip
import json
from pathlib import Path

import pytest

from mtg_utils import cache, scryfall
from mtg_utils.errors import MtgUtilsError
from mtg_utils.tags import bulk, config
from mtg_utils.tags.index import TagIndex

A = "aaaaaaaa-0000-0000-0000-000000000001"
B = "bbbbbbbb-0000-0000-0000-000000000002"
C = "cccccccc-0000-0000-0000-000000000003"
SAMPLE = Path(__file__).parent / "fixtures" / "oracle_tags_sample.jsonl"


@pytest.fixture
def index():
    return TagIndex.build(json.loads(line) for line in SAMPLE.read_text(encoding="utf-8").splitlines() if line.strip())


def slugs(tags):
    return {t.slug for t in tags}


def test_direct_tags(index):
    assert slugs(index.tags_of(A)) == {"sweeper", "ritual"}
    assert slugs(index.tags_of(B)) == {"sweeper"}


def test_duplicate_tagging_counts_once_and_ids_are_case_insensitive(index):
    assert slugs(index.tags_of(C)) == {"ritual", "cyc-a"}
    assert slugs(index.tags_of(C.upper())) == {"ritual", "cyc-a"}


def test_ancestors(index):
    assert slugs(index.tags_of(A, include_ancestors=True)) == {
        "sweeper", "ritual", "removal", "ramp"
    }


def test_cycle_terminates(index):
    assert slugs(index.tags_of(C, include_ancestors=True)) >= {"cyc-a", "cyc-b"}


def test_unknown_oracle_id(index):
    assert index.tags_of("nope") == frozenset()
    assert index.tags_of("nope", include_ancestors=True) == frozenset()


def test_tag_by_slug_and_alias(index):
    sweeper = index.tag_by_slug("sweeper")
    assert sweeper is not None and sweeper.label == "Sweeper"
    assert index.tag_by_slug("wipe") == sweeper
    assert index.tag_by_slug("boardwipe") == sweeper
    assert index.tag_by_slug("board-wipe") is None
    assert index.tag_by_slug("removal").slug == "removal"


def test_non_oracle_objects_are_ignored(index):
    assert index.tag_by_slug("art-thing") is None


def test_missing_id_or_slug():
    ok = {"type": "oracle", "id": "1", "slug": "a", "taggings": []}
    with pytest.raises(MtgUtilsError, match="slug"):
        TagIndex.build([ok, {"type": "oracle", "id": "2"}])
    with pytest.raises(MtgUtilsError, match="id"):
        TagIndex.build([ok, {"type": "oracle", "slug": "b"}])


def test_tagging_without_oracle_id():
    bad = {"type": "oracle", "id": "1", "slug": "broken", "taggings": [{"weight": "median"}]}
    with pytest.raises(MtgUtilsError, match="broken"):
        TagIndex.build([bad])


def test_no_oracle_tags_is_unexpected_file():
    with pytest.raises(MtgUtilsError, match="unerwartete Datei"):
        TagIndex.build([{"type": "illustration", "id": "1", "slug": "a"}])
    with pytest.raises(MtgUtilsError, match="unerwartete Datei"):
        TagIndex.build([])


def _directory(monkeypatch, response):
    monkeypatch.setattr(scryfall, "request_json", lambda url, *a, **k: response)


def test_resolve_url_uses_jsonl_download_uri(monkeypatch):
    _directory(monkeypatch, {"data": [
        {"type": "oracle_cards", "jsonl_download_uri": "x", "download_uri": "y"},
        {"type": "oracle_tags", "jsonl_download_uri": "https://d/tags.jsonl.gz"},
    ]})
    assert bulk.resolve_url() == "https://d/tags.jsonl.gz"


@pytest.mark.parametrize("response", [
    {"data": [{"type": "oracle_cards", "jsonl_download_uri": "x"}]},
    {"data": [{"type": "oracle_tags", "download_uri": "x"}]},
    {"data": [{"type": "oracle_tags", "jsonl_download_uri": ""}]},
    {"data": "nope"},
    {"object": "error"},
    [],
])
def test_resolve_url_errors(monkeypatch, response):
    _directory(monkeypatch, response)
    with pytest.raises(MtgUtilsError):
        bulk.resolve_url()


def test_load_index_uses_cache_without_directory_lookup(tmp_path, monkeypatch):
    (tmp_path / config.CACHE_FILE).write_bytes(gzip.compress(SAMPLE.read_bytes()))
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path)

    def fail(*args, **kwargs):
        raise AssertionError("Verzeichnis darf nicht abgefragt werden")

    monkeypatch.setattr(scryfall, "request_json", fail)
    assert slugs(bulk.load_index().tags_of(B)) == {"sweeper"}


def test_load_index_downloads_via_directory(tmp_path, monkeypatch):
    urls = []
    _directory(monkeypatch, {"data": [{"type": "oracle_tags", "jsonl_download_uri": "U"}]})
    monkeypatch.setattr(
        cache, "_download", lambda url, t: (urls.append(url), t.write_bytes(gzip.compress(SAMPLE.read_bytes())))
    )
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path)
    assert slugs(bulk.load_index(refresh=True).tags_of(A)) == {"sweeper", "ritual"}
    assert urls == ["U"]
    assert (tmp_path / config.CACHE_FILE).exists()
