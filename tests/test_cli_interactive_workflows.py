"""Regression tests for JCT's interactive search and navigation workflows."""

from pathlib import Path

import pytest

from jct import cli


def test_choose_search_query_noninteractive_skips_reformulation(monkeypatch):
    monkeypatch.setattr(
        cli,
        "reformulate_query",
        lambda query: pytest.fail("non-interactive selection must not reformulate"),
    )
    assert cli._choose_search_query("find a parser", interactive=False) == (
        "find a parser",
        "single",
    )


def test_choose_search_query_falls_back_when_reformulation_fails(monkeypatch):
    warnings = []
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    monkeypatch.setattr(cli, "reformulate_query", lambda query: (_ for _ in ()).throw(RuntimeError("offline")))
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli._choose_search_query("find parser") == ("find parser", "single")
    assert any("offline" in message for message in warnings)


def test_choose_search_query_original_option(monkeypatch):
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    monkeypatch.setattr(cli, "reformulate_query", lambda query: ["parse source", "read syntax tree"])
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda alternatives: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda prompt="": "0")
    assert cli._choose_search_query("find parser") == ("find parser", "single")


def test_choose_search_query_automatic_option(monkeypatch):
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    monkeypatch.setattr(cli, "reformulate_query", lambda query: ["parse source"])
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda alternatives: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda prompt="": "a")
    assert cli._choose_search_query("find parser") == ("find parser", "automatic")


def test_choose_search_query_cancel_option(monkeypatch):
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    monkeypatch.setattr(cli, "reformulate_query", lambda query: ["parse source"])
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda alternatives: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda prompt="": "b")
    assert cli._choose_search_query("find parser") == ("find parser", "cancel")


def test_choose_search_query_manual_deduplicates_and_includes_original(monkeypatch):
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    monkeypatch.setattr(cli, "reformulate_query", lambda query: ["parse source", "read syntax tree"])
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda alternatives: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    answers = iter(["m", "1,1,3"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert cli._choose_search_query("find parser") == (
        "find parser\nparse source",
        "manual",
    )


def test_choose_search_query_retries_invalid_manual_selection(monkeypatch):
    errors = []
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    monkeypatch.setattr(cli, "reformulate_query", lambda query: ["parse source"])
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda alternatives: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    monkeypatch.setattr(cli, "display_error", errors.append)
    answers = iter(["m", "99", "0"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert cli._choose_search_query("find parser") == ("find parser", "single")
    assert errors


def test_interactive_search_quits_at_query_prompt(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt="": "q")
    assert cli._interactive_search([], None, Path(".")) == "quit"


def test_interactive_search_reprompts_after_empty_query(monkeypatch):
    warnings = []
    answers = iter(["", "q"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli._interactive_search([], None, Path(".")) == "quit"
    assert warnings


def test_interactive_search_cancelled_query_selection_retries(monkeypatch):
    answers = iter(["find parser", "q"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr(cli, "_choose_search_query", lambda query: (query, "cancel"))
    assert cli._interactive_search([], None, Path(".")) == "quit"


def test_interactive_search_returns_to_menu_after_results(monkeypatch):
    answers = iter(["find parser", "5"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr(cli, "_choose_search_query", lambda query: (query, "single"))
    monkeypatch.setattr(cli, "display_search_progress", lambda *a, **k: _NoProgress())
    monkeypatch.setattr(cli, "_search_selected_queries", lambda *a, **k: [{"name": "parse"}])
    monkeypatch.setattr(cli, "_print_results", lambda *a, **k: None)
    assert cli._interactive_search([], None, Path(".")) == "menu"


def test_interactive_search_returns_source_selection(monkeypatch):
    answers = iter(["find parser", "4"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr(cli, "_choose_search_query", lambda query: (query, "single"))
    monkeypatch.setattr(cli, "display_search_progress", lambda *a, **k: _NoProgress())
    monkeypatch.setattr(cli, "_search_selected_queries", lambda *a, **k: [{"name": "parse"}])
    monkeypatch.setattr(cli, "_print_results", lambda *a, **k: None)
    assert cli._interactive_search([], None, Path(".")) == "source"


def test_interactive_search_retries_after_search_exception(monkeypatch):
    errors = []
    answers = iter(["find parser", "q"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr(cli, "_choose_search_query", lambda query: (query, "single"))
    monkeypatch.setattr(cli, "display_search_progress", lambda *a, **k: _NoProgress())
    monkeypatch.setattr(cli, "display_search_progress", lambda *a, **k: _NoProgress())
    monkeypatch.setattr(cli, "display_error", errors.append)
    monkeypatch.setattr(cli, "_search_selected_queries", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("search broke")))
    assert cli._interactive_search([], None, Path(".")) == "quit"
    assert any("search broke" in message for message in errors)


def test_interactive_search_validates_threshold_and_reruns(monkeypatch):
    errors = []
    calls = []
    answers = iter(["find parser", "3", "nan", "3", "0.7", "5"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr(cli, "_choose_search_query", lambda query: (query, "single"))
    monkeypatch.setattr(cli, "display_search_progress", lambda *a, **k: _NoProgress())
    monkeypatch.setattr(cli, "_search_selected_queries", lambda *a, **k: calls.append(k) or [])
    monkeypatch.setattr(cli, "display_error", errors.append)
    monkeypatch.setattr(cli, "display_no_results", lambda *a: None)
    assert cli._interactive_search([], None, Path("."), no_llm=True) == "menu"
    assert len(calls) == 2
    assert calls[-1]["min_score"] == pytest.approx(0.7)
    assert errors


def test_interactive_search_disables_fallback_when_requested(monkeypatch):
    warnings = []
    answers = iter(["find parser", "5"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr(cli, "_choose_search_query", lambda query: (query, "single"))
    monkeypatch.setattr(cli, "display_search_progress", lambda *a, **k: _NoProgress())
    monkeypatch.setattr(cli, "_search_selected_queries", lambda *a, **k: [])
    monkeypatch.setattr(cli, "display_no_results", lambda *a: None)
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    monkeypatch.setattr(cli, "run_fallback", lambda *a: pytest.fail("fallback should be disabled"))
    assert cli._interactive_search([], None, Path("."), no_llm=True) == "menu"


class _NoProgress:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def add_task(self, *args, **kwargs):
        return 1

    def update(self, *args, **kwargs):
        return None


def test_show_result_details_returns_for_empty_results(monkeypatch):
    warnings = []
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    cli._show_result_details([])
    assert warnings


def test_show_result_details_retries_invalid_then_displays_valid(monkeypatch):
    errors = []
    details = []
    answers = iter(["abc", "9", "1", "b"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr(cli, "display_error", errors.append)
    monkeypatch.setattr(cli, "display_result_details", lambda result, rank: details.append((result, rank)))
    result = {"name": "parse"}
    cli._show_result_details([result])
    assert len(errors) == 2
    assert details == [(result, 1)]


def test_load_source_rejects_unsupported_path(tmp_path, monkeypatch):
    errors = []
    monkeypatch.setattr(cli, "display_source_info", lambda path: None)
    monkeypatch.setattr(cli, "display_error", errors.append)
    chunks, embeddings = cli._load_source(tmp_path / "unsupported.txt")
    assert chunks == []
    assert embeddings is None
    assert errors


def test_load_source_reports_indexing_failure(tmp_path, monkeypatch):
    errors = []
    monkeypatch.setattr(cli, "display_source_info", lambda path: None)
    monkeypatch.setattr(cli, "display_error", errors.append)
    monkeypatch.setattr(cli, "display_search_progress", lambda *a, **k: _NoProgress())
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: (_ for _ in ()).throw(OSError("permission denied")))
    chunks, embeddings = cli._load_source(tmp_path)
    assert chunks == []
    assert embeddings is None
    assert any("permission denied" in message for message in errors)


def test_load_source_indexes_zip_archive(tmp_path, monkeypatch):
    archive = tmp_path / "source.zip"
    archive.touch()
    calls = []
    monkeypatch.setattr(cli, "display_source_info", lambda path: None)
    monkeypatch.setattr(cli, "display_success", lambda message: None)
    monkeypatch.setattr(cli, "display_search_progress", lambda *a, **k: _NoProgress())
    expected = ([{"name": "entry"}], object())
    monkeypatch.setattr(cli, "index_zip", lambda path, **kwargs: calls.append((path, kwargs)) or expected)
    assert cli._load_source(archive, no_cache=True) == expected
    assert calls == [(str(archive), {"use_cache": False})]


def test_choose_search_query_manual_retries_empty_and_bad_numbers(monkeypatch):
    warnings, errors = [], []
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    monkeypatch.setattr(cli, "reformulate_query", lambda query: ["parse source"])
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda items: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    monkeypatch.setattr(cli, "display_error", errors.append)
    answers = iter(["m", "", "m", "abc", "m", "0,1", "m", "9", "m", "1"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert cli._choose_search_query("find parser") == ("parse source", "single")
    assert len(warnings) == 1
    assert len(errors) == 3


def test_choose_search_query_manual_selects_original_and_alternative(monkeypatch):
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    monkeypatch.setattr(cli, "reformulate_query", lambda query: ["parse source"])
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda items: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    answers = iter(["m", "1,2"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert cli._choose_search_query("find parser") == ("find parser\nparse source", "manual")


def test_search_selected_queries_automatic_delegates(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "search_with_reformulation", lambda *a, **k: calls.append((a, k)) or [{"name": "x"}])
    result = cli._search_selected_queries("query", [], None, strategy="automatic", use_query_expansion=False)
    assert result == [{"name": "x"}]
    assert calls[0][1]["use_query_expansion"] is False


def test_search_selected_queries_manual_deduplicates_and_fuses(monkeypatch):
    calls, fused = [], []
    monkeypatch.setattr(cli, "search", lambda query, *a, **k: calls.append(query) or ([{"name": query}] if query != "empty" else []))
    monkeypatch.setattr(cli, "reciprocal_rank_fusion", lambda lists, top_k: fused.append((lists, top_k)) or [{"name": "merged"}])
    result = cli._search_selected_queries("one\none\nempty\ntwo", [], None, strategy="manual", top_k=4)
    assert calls == ["one", "empty", "two"]
    assert result == [{"name": "merged"}]
    assert len(fused[0][0]) == 2 and fused[0][1] == 4


def test_search_selected_queries_manual_returns_empty_when_all_empty(monkeypatch):
    monkeypatch.setattr(cli, "search", lambda *a, **k: [])
    monkeypatch.setattr(cli, "reciprocal_rank_fusion", lambda *a, **k: pytest.fail("fusion must not run"))
    assert cli._search_selected_queries("one\ntwo", [], None, strategy="manual") == []


def test_search_selected_queries_single_delegates(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "search", lambda *a, **k: calls.append((a, k)) or [])
    assert cli._search_selected_queries("query", [], None) == []
    assert calls[0][0][0] == "query"


def test_print_results_only_displays_nonempty_results(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "display_results_table", lambda *a, **k: calls.append((a, k)))
    cli._print_results([])
    cli._print_results([{"name": "x"}], "query")
    assert len(calls) == 1
    assert calls[0][1]["query"] == "query"


def test_display_next_menu_selects_rich_menu_for_results(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "display_results_menu", lambda: calls.append("rich"))
    cli._display_next_menu(True)
    assert calls == ["rich"]


def test_display_next_menu_prints_empty_result_options(capsys):
    cli._display_next_menu(False)
    output = capsys.readouterr().out
    assert "Search again" in output and "Quit" in output
