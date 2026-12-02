
"""Tests for JCT CLI search and Llama fallback behavior."""

from argparse import Namespace

import numpy as np
import pytest

from jct import cli


def make_args(path, *, no_llm=False):
    """Build arguments for a CLI search."""
    return Namespace(
        query="find code that safely reads a file",
        path=str(path),
        top_k=5,
        min_score=0.5,
        no_query_expansion=False,
        no_typo_correction=False,
        no_cache=False,
        no_llm=no_llm,
    )


def test_found_results_do_not_trigger_llm(tmp_path, monkeypatch, capsys):
    """Successful retrieval should return archive code without calling Llama."""
    chunks = [{"name": "read_file"}]
    embeddings = np.ones((1, 384))

    monkeypatch.setattr(
        cli,
        "index_folder",
        lambda *args, **kwargs: (chunks, embeddings),
    )
    monkeypatch.setattr(
        cli,
        "search",
        lambda *args, **kwargs: [
            {
                "score": 0.82,
                "file": "reader.py",
                "start_line": 1,
                "type": "function",
                "name": "read_file",
                "code": (
                    "def read_file(path):\n"
                    "    with open(path) as f:\n"
                    "        return f.read()"
                ),
            }
        ],
    )

    def unexpected_fallback(query):
        raise AssertionError("Llama must not run when results are found.")

    monkeypatch.setattr(cli, "run_fallback", unexpected_fallback)

    exit_code = cli.run_search(make_args(tmp_path))

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "reader.py:1" in output
    assert "read_file" in output


def test_no_results_trigger_llm(tmp_path, monkeypatch):
    """An unsuccessful semantic search should invoke Llama."""
    chunks = [{"name": "unrelated_function"}]
    embeddings = np.ones((1, 384))
    fallback_calls = []

    monkeypatch.setattr(
        cli,
        "index_folder",
        lambda *args, **kwargs: (chunks, embeddings),
    )
    monkeypatch.setattr(cli, "search", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        cli,
        "run_fallback",
        lambda query: fallback_calls.append(query) or 0,
    )

    exit_code = cli.run_search(make_args(tmp_path))

    assert exit_code == 0
    assert fallback_calls == ["find code that safely reads a file"]


def test_empty_archive_triggers_llm(tmp_path, monkeypatch):
    """An archive with no searchable Python chunks should invoke Llama."""
    fallback_calls = []

    monkeypatch.setattr(
        cli,
        "index_folder",
        lambda *args, **kwargs: ([], np.array([])),
    )
    monkeypatch.setattr(
        cli,
        "run_fallback",
        lambda query: fallback_calls.append(query) or 0,
    )

    exit_code = cli.run_search(make_args(tmp_path))

    assert exit_code == 0
    assert len(fallback_calls) == 1


def test_no_llm_disables_fallback(tmp_path, monkeypatch):
    """The --no-llm option should prevent fallback on an empty archive."""
    monkeypatch.setattr(
        cli,
        "index_folder",
        lambda *args, **kwargs: ([], np.array([])),
    )

    def unexpected_fallback(query):
        raise AssertionError("Fallback should be disabled.")

    monkeypatch.setattr(cli, "run_fallback", unexpected_fallback)

    exit_code = cli.run_search(make_args(tmp_path, no_llm=True))

    assert exit_code == 1


def test_missing_path_does_not_trigger_llm(tmp_path, monkeypatch):
    """A missing source path is an error, not a search miss."""
    missing_path = tmp_path / "does-not-exist"

    def unexpected_fallback(query):
        raise AssertionError("A missing path must not trigger Llama.")

    monkeypatch.setattr(cli, "run_fallback", unexpected_fallback)

    exit_code = cli.run_search(make_args(missing_path))

    assert exit_code == 2


def test_zip_file_is_indexed_as_zip(tmp_path, monkeypatch):
    """ZIP archives should be passed to the ZIP indexer."""
    archive = tmp_path / "project.zip"
    archive.touch()

    chunks = [{"name": "read_file"}]
    embeddings = np.ones((1, 384))
    calls = []

    monkeypatch.setattr(
        cli,
        "index_zip",
        lambda path, **kwargs: calls.append(path) or (chunks, embeddings),
    )
    monkeypatch.setattr(
        cli,
        "search",
        lambda *args, **kwargs: [
            {
                "score": 0.9,
                "file": "reader.py",
                "start_line": 1,
                "type": "function",
                "name": "read_file",
                "code": "def read_file(): pass",
            }
        ],
    )

    exit_code = cli.run_search(make_args(archive))

    assert exit_code == 0
    assert calls == [archive]


def test_parser_accepts_search_options():
    """The CLI parser should expose reproducible search options."""
    args = cli.build_parser().parse_args([
        "search",
        "find safe file handling",
        "--path",
        "./demo_codebase",
        "--top-k",
        "3",
        "--min-score",
        "0.4",
        "--no-cache",
        "--no-llm",
        "--json",
    ])

    assert args.command == "search"
    assert args.query == "find safe file handling"
    assert args.path == "./demo_codebase"
    assert args.top_k == 3
    assert args.min_score == 0.4
    assert args.no_cache is True
    assert args.no_llm is True
    assert args.json is True


def test_search_selected_queries_uses_single_strategy(monkeypatch):
    """Single-query strategy delegates to the regular retrieval function."""
    expected = [{"name": "read_file"}]
    calls = []

    def fake_search(query, chunks, embeddings, **kwargs):
        calls.append((query, kwargs))
        return expected

    monkeypatch.setattr(cli, "search", fake_search)

    results = cli._search_selected_queries(
        "read a file",
        [{"name": "placeholder"}],
        np.ones((1, 2)),
        strategy="single",
    )

    assert results == expected
    assert calls[0][0] == "read a file"


def test_search_selected_queries_uses_automatic_reformulation(monkeypatch):
    """Automatic strategy delegates to the reformulated retrieval pipeline."""
    expected = [{"name": "read_file"}]
    calls = []

    def fake_search(query, chunks, embeddings, **kwargs):
        calls.append(query)
        return expected

    monkeypatch.setattr(cli, "search_with_reformulation", fake_search)

    results = cli._search_selected_queries(
        "read a file",
        [{"name": "placeholder"}],
        np.ones((1, 2)),
        strategy="automatic",
    )

    assert results == expected
    assert calls == ["read a file"]


def test_search_selected_queries_fuses_manual_query_selections(monkeypatch):
    """Manual multi-query selections are deduplicated and rank-fused."""
    searched = []
    fused = [{"name": "combined"}]

    def fake_search(query, *args, **kwargs):
        searched.append(query)
        return [{"name": query, "file": f"{query}.py", "code": "pass"}]

    def fake_fusion(ranked_lists, **kwargs):
        assert len(ranked_lists) == 2
        return fused

    monkeypatch.setattr(cli, "search", fake_search)
    monkeypatch.setattr(cli, "reciprocal_rank_fusion", fake_fusion)

    results = cli._search_selected_queries(
        "file handling\nfile validation\nfile handling",
        [{"name": "placeholder"}],
        np.ones((1, 2)),
        strategy="manual",
    )

    assert searched == ["file handling", "file validation"]
    assert results == fused


@pytest.mark.parametrize("top_k", [0, -1])
def test_run_search_rejects_nonpositive_top_k(tmp_path, monkeypatch, top_k):
    """Invalid result limits fail before the project is indexed."""
    args = make_args(tmp_path)
    args.top_k = top_k
    calls = []
    monkeypatch.setattr(
        cli, "index_folder", lambda *a, **k: calls.append((a, k))
    )

    assert cli.run_search(args) == 2
    assert calls == []


@pytest.mark.parametrize("min_score", [-0.01, 1.01, float("nan"), float("inf")])
def test_run_search_rejects_invalid_min_score(
    tmp_path, monkeypatch, min_score
):
    """Similarity thresholds must be finite values in the inclusive 0-1 range."""
    args = make_args(tmp_path)
    args.min_score = min_score
    calls = []
    monkeypatch.setattr(
        cli, "index_folder", lambda *a, **k: calls.append((a, k))
    )

    assert cli.run_search(args) == 2
    assert calls == []


def test_json_validation_errors_do_not_write_diagnostics_to_stdout(
    tmp_path, monkeypatch, capsys
):
    """JSON mode keeps validation diagnostics on stderr, not stdout."""
    args = make_args(tmp_path)
    args.top_k = 0
    args.json = True

    assert cli.run_search(args) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "--top-k" in captured.err


def test_run_search_rejects_non_zip_file_source(tmp_path, monkeypatch):
    """A regular file is not accepted as a project directory or ZIP."""
    source = tmp_path / "notes.txt"
    source.write_text("not a project", encoding="utf-8")
    calls = []
    monkeypatch.setattr(
        cli, "index_folder", lambda *a, **k: calls.append("folder")
    )
    monkeypatch.setattr(
        cli, "index_zip", lambda *a, **k: calls.append("zip")
    )

    assert cli.run_search(make_args(source)) == 2
    assert calls == []


def test_json_search_writes_results_without_terminal_output(
    tmp_path, monkeypatch
):
    """JSON mode returns structured results and skips interactive fallback."""
    args = make_args(tmp_path)
    args.json = True
    expected = [{"file": "reader.py", "score": 0.91}]
    responses = []

    monkeypatch.setattr(
        cli,
        "index_folder",
        lambda *a, **k: ([{"name": "reader"}], np.ones((1, 2))),
    )
    monkeypatch.setattr(cli, "search", lambda *a, **k: expected)
    monkeypatch.setattr(
        cli,
        "write_json_response",
        lambda query, results: responses.append((query, results)),
    )
    monkeypatch.setattr(
        cli,
        "run_fallback",
        lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("JSON mode must not invoke fallback")
        ),
    )

    assert cli.run_search(args) == 0
    assert responses == [(args.query, expected)]


def test_json_search_failure_writes_empty_response(
    tmp_path, monkeypatch
):
    """A search exception produces an empty JSON result and failure status."""
    args = make_args(tmp_path)
    args.json = True
    responses = []

    monkeypatch.setattr(
        cli,
        "index_folder",
        lambda *a, **k: ([{"name": "reader"}], np.ones((1, 2))),
    )
    def failed_search(*args, **kwargs):
        raise RuntimeError("broken")

    monkeypatch.setattr(cli, "search", failed_search)
    monkeypatch.setattr(
        cli,
        "write_json_response",
        lambda query, results: responses.append((query, results)),
    )

    assert cli.run_search(args) == 1
    assert responses == [(args.query, [])]
