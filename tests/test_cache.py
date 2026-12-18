import gzip
import json
import os
import time

import pytest

from mtg_utils import cache
from mtg_utils.errors import MtgUtilsError

OLD = time.time() - cache.CACHE_MAX_AGE_SECONDS - 60


@pytest.fixture
def downloads(monkeypatch):
    """Ersetzt den Download; `calls` sammelt die URLs, `content` ist die Antwort."""
    state = {"calls": [], "content": b'{"v": 1}'}

    def fake(url, target):
        state["calls"].append(url)
        target.write_bytes(state["content"])

    monkeypatch.setattr(cache, "_download", fake)
    return state


def _load(tmp_path, url="u", **kwargs):
    return cache.load(url, "c.json", lambda d: d, cache_dir=tmp_path, **kwargs)


def test_fresh_cache_needs_no_download_and_no_url_call(tmp_path, downloads):
    (tmp_path / "c.json").write_text('{"v": 0}')

    def url():
        raise AssertionError("URL-Funktion darf nicht aufgerufen werden")

    assert _load(tmp_path, url=url) == {"v": 0}
    assert downloads["calls"] == []


def test_stale_cache_is_downloaded(tmp_path, downloads):
    path = tmp_path / "c.json"
    path.write_text('{"v": 0}')
    os.utime(path, (OLD, OLD))
    assert _load(tmp_path) == {"v": 1}
    assert downloads["calls"] == ["u"]


def test_refresh_ignores_fresh_cache(tmp_path, downloads):
    (tmp_path / "c.json").write_text('{"v": 0}')
    assert _load(tmp_path, refresh=True) == {"v": 1}
    assert downloads["calls"] == ["u"]


def test_corrupt_cache_is_downloaded_again(tmp_path, downloads):
    (tmp_path / "c.json").write_text("kaputt")
    assert _load(tmp_path) == {"v": 1}
    assert json.loads((tmp_path / "c.json").read_text()) == {"v": 1}


def test_url_function_is_called_once_on_download(tmp_path, downloads):
    calls = []

    def url():
        calls.append(1)
        return "resolved"

    assert _load(tmp_path, url=url) == {"v": 1}
    assert calls == [1] and downloads["calls"] == ["resolved"]


def test_invalid_download_keeps_existing_cache(tmp_path, downloads):
    path = tmp_path / "c.json"
    path.write_text('{"v": 0}')
    os.utime(path, (OLD, OLD))
    downloads["content"] = b"kein json"
    with pytest.raises(MtgUtilsError):
        _load(tmp_path)
    assert path.read_text() == '{"v": 0}'
    assert os.listdir(tmp_path) == ["c.json"]


def test_invalid_download_is_not_cached(tmp_path, downloads):
    downloads["content"] = b"kein json"
    with pytest.raises(MtgUtilsError):
        _load(tmp_path)
    assert os.listdir(tmp_path) == []


def test_no_temp_files_remain(tmp_path, downloads):
    _load(tmp_path)
    assert os.listdir(tmp_path) == ["c.json"]


def _gz(tmp_path, text: str | bytes):
    path = tmp_path / "x.jsonl.gz"
    data = text.encode() if isinstance(text, str) else text
    path.write_bytes(gzip.compress(data))
    return path


def test_read_jsonl_gz_skips_empty_lines(tmp_path):
    path = _gz(tmp_path, '{"a": 1}\n\n  \n{"b": 2}\n')
    assert cache.read_jsonl_gz(path) == [{"a": 1}, {"b": 2}]


def test_read_jsonl_gz_reports_line_number(tmp_path):
    path = _gz(tmp_path, '{"a": 1}\n\n{kaputt\n')
    with pytest.raises(MtgUtilsError, match="Zeile 3"):
        cache.read_jsonl_gz(path)


def test_read_jsonl_gz_requires_objects(tmp_path):
    with pytest.raises(MtgUtilsError, match="Zeile 2"):
        cache.read_jsonl_gz(_gz(tmp_path, '{"a": 1}\n[1, 2]\n'))


def test_read_jsonl_gz_bad_gzip(tmp_path):
    path = tmp_path / "x.gz"
    path.write_bytes(b"das ist kein gzip")
    with pytest.raises(MtgUtilsError):
        cache.read_jsonl_gz(path)


def test_read_jsonl_gz_truncated(tmp_path):
    path = tmp_path / "x.gz"
    path.write_bytes(gzip.compress(b'{"a": 1}\n' * 1000)[:-20])
    with pytest.raises(MtgUtilsError):
        cache.read_jsonl_gz(path)


def test_read_jsonl_gz_not_utf8(tmp_path):
    with pytest.raises(MtgUtilsError):
        cache.read_jsonl_gz(_gz(tmp_path, b'{"a": "\xff\xfe"}\n'))


def test_read_jsonl_gz_missing_file(tmp_path):
    with pytest.raises(MtgUtilsError):
        cache.read_jsonl_gz(tmp_path / "fehlt.gz")


def test_load_with_jsonl_reader_caches_gzip_as_is(tmp_path, monkeypatch):
    payload = gzip.compress(b'{"a": 1}\n')
    monkeypatch.setattr(cache, "_download", lambda url, t: t.write_bytes(payload))
    result = cache.load(
        "u", "t.jsonl.gz", lambda rows: rows, cache_dir=tmp_path, read=cache.read_jsonl_gz
    )
    assert result == [{"a": 1}]
    assert (tmp_path / "t.jsonl.gz").read_bytes() == payload


@pytest.mark.parametrize("content", [b"kein json", b'{"products": 1}'])
def test_invalid_catalog_download_is_not_cached(tmp_path, monkeypatch, content):
    from mtg_utils.prices.catalog import parse_catalog

    monkeypatch.setattr(cache, "_download", lambda url, t: t.write_bytes(content))
    with pytest.raises(MtgUtilsError):
        cache.load("u", "c.json", parse_catalog, cache_dir=tmp_path)
    assert os.listdir(tmp_path) == []
