"""Additional cache validation and resilience tests."""

import json

import numpy as np
import pytest

from jct.cache import CACHE_VERSION, load_cache, save_cache


def _source(tmp_path):
    source = tmp_path / "project"
    source.mkdir()
    (source / "main.py").write_text("value = 1\n", encoding="utf-8")
    return source


def test_cache_miss_for_nonexistent_source(tmp_path):
    assert load_cache(tmp_path / "missing") is None


def test_cache_miss_for_old_cache_version(tmp_path):
    source = _source(tmp_path)
    save_cache(source, [{"name": "value"}], np.ones((1, 2)))
    metadata = next(source.rglob("index.json"))
    payload = json.loads(metadata.read_text(encoding="utf-8"))
    payload["cache_version"] = CACHE_VERSION + 1
    metadata.write_text(json.dumps(payload), encoding="utf-8")
    assert load_cache(source) is None


def test_cache_miss_for_non_dictionary_chunk(tmp_path):
    source = _source(tmp_path)
    save_cache(source, [{"name": "value"}], np.ones((1, 2)))
    metadata = next(source.rglob("index.json"))
    payload = json.loads(metadata.read_text(encoding="utf-8"))
    payload["chunks"] = ["not-a-dictionary"]
    metadata.write_text(json.dumps(payload), encoding="utf-8")
    assert load_cache(source) is None


def test_save_cache_rejects_non_numpy_embeddings(tmp_path):
    source = _source(tmp_path)
    with pytest.raises(TypeError, match="NumPy array"):
        save_cache(source, [], [[1.0, 2.0]])


def test_save_cache_rejects_non_dictionary_chunks(tmp_path):
    source = _source(tmp_path)
    with pytest.raises(TypeError, match="dictionary"):
        save_cache(source, ["bad"], np.ones((1, 2)))


def test_save_cache_rejects_one_dimensional_embeddings(tmp_path):
    source = _source(tmp_path)
    with pytest.raises(ValueError, match="matching row counts"):
        save_cache(source, [{"name": "value"}], np.ones(2))


def test_cache_ignores_excluded_directories(tmp_path):
    source = _source(tmp_path)
    save_cache(source, [{"name": "value"}], np.ones((1, 2)))
    excluded = source / ".venv"
    excluded.mkdir()
    (excluded / "generated.py").write_text("value = 2\n", encoding="utf-8")
    assert load_cache(source) is not None


def test_cache_miss_after_source_content_changes(tmp_path):
    source = _source(tmp_path)
    save_cache(source, [{"name": "value"}], np.ones((1, 2)))
    (source / "main.py").write_text("value = 2\n", encoding="utf-8")
    assert load_cache(source) is None


def test_cache_miss_for_malformed_metadata_json(tmp_path):
    source = _source(tmp_path)
    save_cache(source, [{"name": "value"}], np.ones((1, 2)))
    metadata = next(source.rglob("index.json"))
    metadata.write_text("{not-json", encoding="utf-8")
    assert load_cache(source) is None


def test_cache_miss_for_corrupted_embedding_file(tmp_path):
    source = _source(tmp_path)
    save_cache(source, [{"name": "value"}], np.ones((1, 2)))
    embeddings = next(source.rglob("embeddings.npy"))
    embeddings.write_bytes(b"not a numpy file")
    assert load_cache(source) is None


def test_save_cache_rejects_mismatched_chunk_and_embedding_counts(tmp_path):
    source = _source(tmp_path)
    with pytest.raises(ValueError, match="matching row counts"):
        save_cache(source, [{"name": "one"}, {"name": "two"}], np.ones((1, 2)))


def test_save_cache_rejects_missing_source(tmp_path):
    with pytest.raises(FileNotFoundError, match="Source does not exist"):
        save_cache(tmp_path / "missing", [], np.empty((0, 2)))


def test_cache_signature_supports_single_python_file(tmp_path):
    source_file = tmp_path / "single.py"
    source_file.write_text("def hello():\n    return 'hi'\n", encoding="utf-8")
    save_cache(source_file, [{"name": "hello"}], np.ones((1, 2)))
    loaded = load_cache(source_file)
    assert loaded is not None
    assert loaded[0] == [{"name": "hello"}]
