"""Tests for semantic code search."""

import importlib

import numpy as np

search_module = importlib.import_module("jct.search")

from jct.search import correct_typos, expand_query, search


def test_search_basic(monkeypatch):
    """Search returns matching chunks without loading a real model."""
    chunks = [
        {
            "file": "a.py",
            "name": "foo",
            "type": "function",
            "code": "def foo(): pass",
            "docstring": "",
            "concepts": ["file_handling"],
            "text": "file_handling open file",
            "start_line": 1,
        }
    ]

    class FakeModel:
        """Provide deterministic embeddings for testing."""

        def encode(self, texts):
            return np.zeros((len(texts), 384), dtype="float32")

    monkeypatch.setattr(
        search_module,
        "get_model",
        lambda: FakeModel(),
    )

    embeddings = np.zeros((1, 384), dtype="float32")

    results = search(
        "file handling",
        chunks,
        embeddings,
        top_k=1,
        min_score=0,
    )

    assert len(results) == 1
    assert results[0]["name"] == "foo"
    assert results[0]["file"] == "a.py"


def test_expand_query_removes_filler_phrases():
    """Query expansion removes filler words but preserves useful terms."""
    expanded = expand_query(
        "show me where the interface is defined"
    )

    words = expanded.split()

    assert "interface" in words
    assert "defined" in words
    assert "show" not in words
    assert "where" not in words
    assert "the" not in words


def test_expand_query_adds_interface_synonyms():
    """Query expansion adds synonyms for programming interfaces."""
    expanded = expand_query("interface")
    words = expanded.split()

    assert "interface" in words
    assert "class" in words
    assert "definition" in words
    assert "declaration" in words


def test_expand_query_preserves_project_identifier():
    """Query expansion preserves project-specific identifiers."""
    query = "JCT semantic code search"
    expanded = expand_query(query)

    assert "jct" in expanded.split()
    assert "semantic" in expanded.split()
    assert "code" in expanded.split()
    assert "search" in expanded.split()


def test_search_empty_query_returns_no_results():
    """An empty query returns no results without loading the model."""
    results = search(
        "",
        [],
        np.zeros((0, 384), dtype="float32"),
    )

    assert results == []


def test_correct_typos_fixes_lppk():
    """Common spelling mistakes are corrected."""
    assert correct_typos("lppk for code") == "look for code"


def test_correct_typos_preserves_function_call():
    """Correct words and function-call syntax remain intact."""
    query = "call read_file(path)"
    assert correct_typos(query) == query


def test_correct_typos_preserves_project_identifier():
    """Typo correction preserves the JCT identifier."""
    query = "JCT semantic code search"
    assert correct_typos(query) == query


def test_correct_typos_preserves_dotted_identifier():
    """Typo correction preserves dotted programming identifiers."""
    query = "os.path.isfile"
    assert correct_typos(query) == query


def test_correct_typos_preserves_correct_words():
    """Correctly spelled words are not modified."""
    query = "function retrieve file exception"
    assert correct_typos(query) == query


def test_search_rejects_embedding_count_mismatch(monkeypatch):
    """Search should fail clearly when chunks and vectors are misaligned."""
    class FakeModel:
        def encode(self, texts):
            return np.ones((len(texts), 2), dtype=np.float32)

    monkeypatch.setattr(search_module, "get_model", lambda: FakeModel())

    chunks = [{"file": "one.py", "name": "one", "code": "pass"}]
    embeddings = np.ones((2, 2), dtype=np.float32)

    import pytest

    with pytest.raises(ValueError, match="number of embeddings"):
        search("find a function", chunks, embeddings)


def test_search_returns_empty_for_nonpositive_top_k():
    """A nonpositive result limit should return no candidates."""
    assert search("find code", [{"name": "example"}], np.ones((1, 2)), top_k=0) == []


def test_reciprocal_rank_fusion_combines_ranked_lists():
    """RRF should combine ranks and retain the best similarity metadata."""
    first = [
        {"file": "a.py", "start_line": 1, "name": "alpha", "code": "pass", "score": 0.8},
        {"file": "b.py", "start_line": 1, "name": "beta", "code": "return 1", "score": 0.6},
    ]
    second = [
        {"file": "b.py", "start_line": 1, "name": "beta", "code": "return 1", "score": 0.9},
        {"file": "a.py", "start_line": 1, "name": "alpha", "code": "pass", "score": 0.7},
    ]

    results = search_module.reciprocal_rank_fusion(
        [first, second],
        top_k=2,
        rrf_k=0,
    )

    assert [result["name"] for result in results] == ["alpha", "beta"]
    assert results[0]["score"] == 1.5
    assert results[0]["best_similarity"] == 0.8
    assert results[0]["fusion_method"] == "weighted_reciprocal_rank_fusion"


def test_reciprocal_rank_fusion_does_not_double_count_duplicates_in_one_list():
    """Repeated chunks in one ranking contribute only their first position."""
    duplicate = {
        "file": "a.py",
        "start_line": 1,
        "name": "alpha",
        "code": "pass",
        "score": 0.8,
    }

    results = search_module.reciprocal_rank_fusion(
        [[duplicate, duplicate]],
        top_k=5,
        rrf_k=0,
    )

    assert len(results) == 1
    assert results[0]["score"] == 1.0


def test_reciprocal_rank_fusion_validates_weights():
    """RRF should reject weights that cannot be paired with rankings."""
    import pytest

    with pytest.raises(ValueError, match="number of weights"):
        search_module.reciprocal_rank_fusion([[]], weights=[])

    with pytest.raises(ValueError, match="non-negative"):
        search_module.reciprocal_rank_fusion([[]], weights=[-1.0])


def test_search_with_reformulation_fuses_original_and_alternative_queries(monkeypatch):
    """Reformulated queries should be combined with the original ranking."""
    calls = []

    def fake_search(query, *args, **kwargs):
        calls.append(query)
        if query == "safe file access":
            return [{"file": "safe.py", "start_line": 1, "name": "safe", "code": "pass", "score": 0.9}]
        return [{"file": "other.py", "start_line": 1, "name": "other", "code": "pass", "score": 0.8}]

    monkeypatch.setattr(search_module, "reformulate_query", lambda query: ["safe file access", "safe file access", "file safety"])
    monkeypatch.setattr(search_module, "search", fake_search)

    results = search_module.search_with_reformulation(
        "safe file access",
        [{"name": "placeholder"}],
        np.ones((1, 2)),
        top_k=5,
    )

    assert calls == ["safe file access", "file safety"]
    assert results
    assert results[0]["name"] == "safe"
