"""Tests for the focused natural-language benchmark helper."""
from jct import evaluate_natural_language as natural


def test_is_target_is_case_insensitive():
    assert natural.is_target({"name": "interface"}, "Interface")
    assert not natural.is_target({"name": "other"}, "Interface")


def test_evaluate_queries_stops_when_index_is_empty(monkeypatch, capsys):
    monkeypatch.setattr(natural, "index_folder", lambda folder: ([], None))
    natural.evaluate_queries("project")
    assert "Evaluation stopped" in capsys.readouterr().out


def test_evaluate_queries_reports_rank_and_threshold(monkeypatch, capsys):
    monkeypatch.setattr(natural, "index_folder", lambda folder: ([{"name": "Interface"}], object()))
    calls = []
    def fake_search(query, chunks, embeddings, **kwargs):
        calls.append(kwargs["min_score"])
        return [{"name": "Interface", "score": 0.9, "file": "src.py", "type": "class"}]
    monkeypatch.setattr(natural, "search", fake_search)
    monkeypatch.setattr(natural, "QUERY_VARIATIONS", ["query one", "query two"])
    natural.evaluate_queries("project", target_name="Interface", top_k=3)
    output = capsys.readouterr().out
    assert "Top-3 success rate: 2/2 (100.0%)" in output
    assert calls == [-1.0, 0.5, -1.0, 0.5]
