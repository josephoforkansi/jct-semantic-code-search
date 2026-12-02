"""Focused regression tests for remaining public and internal edge paths."""
from __future__ import annotations

import subprocess

import numpy as np
import pytest

from jct import cli, llm_runtime, terminal


@pytest.mark.parametrize("query", [
    "Paxos protocol", "Explain Raft", "distributed consensus", "leader election",
    "Byzantine fault tolerance", "distributed agreement",
])
def test_consensus_detector_recognizes_protocol_terms(query):
    assert llm_runtime._is_consensus_query(query)


@pytest.mark.parametrize("query", [
    "write code", "generate code", "show me the code", "provide code",
    "code example", "example code", "implement a parser", "write a function",
    "create a class", "build a script", "show me how to code", "python code",
])
def test_explicit_code_request_patterns(query):
    assert llm_runtime._explicitly_requests_code(query)


@pytest.mark.parametrize("query", [
    "AST chunking", "Python AST chunking", "chunking Python code",
    "chunk Python code", "Python code chunking", "parse Python source",
    "Python source parsing", "Python AST parser",
])
def test_supported_starter_code_topics(query):
    assert llm_runtime._should_include_starter_code(query)


@pytest.mark.parametrize("query", ["explain recursion", "what is a hash map", "describe sorting"])
def test_general_queries_do_not_request_code(query):
    assert not llm_runtime._should_include_starter_code(query)


@pytest.mark.parametrize("answer", [
    "Before\n```python\nprint('hi')\n```\nAfter",
    "~~~js\nalert(1)\n~~~",
    "```\nplain code\n```",
])
def test_code_fences_are_removed_by_safety_filter(answer):
    cleaned = llm_runtime._remove_code_blocks(answer)
    assert "print('hi')" not in cleaned
    assert "alert(1)" not in cleaned
    assert "plain code" not in cleaned


def test_consensus_output_always_adds_safety_notice():
    result = llm_runtime._apply_output_safety("Explain Raft", "Raft overview")
    assert "Raft overview" in result
    assert "SAFETY NOTICE" in result


def test_non_code_query_removes_unrequested_fenced_code():
    result = llm_runtime._apply_output_safety("Explain lists", "Intro\n```python\n[]\n```")
    assert "Code block omitted" in result
    assert "SAFETY NOTICE" in result


def test_code_request_preserves_code_answer():
    answer = "```python\nprint('ok')\n```"
    assert llm_runtime._apply_output_safety("write code", answer) == answer


def test_search_selected_queries_single_strategy(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "search", lambda query, *a, **k: calls.append(query) or [{"name": query}])
    result = cli._search_selected_queries("alpha", [], np.empty((0, 2)), strategy="single")
    assert calls == ["alpha"]
    assert result == [{"name": "alpha"}]


def test_search_selected_queries_automatic_strategy(monkeypatch):
    expected = [{"name": "automatic"}]
    monkeypatch.setattr(cli, "search_with_reformulation", lambda *a, **k: expected)
    assert cli._search_selected_queries("alpha", [], None, strategy="automatic") == expected


def test_search_selected_queries_manual_deduplicates_and_fuses(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "search", lambda query, *a, **k: calls.append(query) or [{"name": query}])
    monkeypatch.setattr(cli, "reciprocal_rank_fusion", lambda lists, top_k: [item for group in lists for item in group])
    result = cli._search_selected_queries("alpha\nbeta\nalpha\n", [], None, strategy="manual")
    assert calls == ["alpha", "beta"]
    assert [item["name"] for item in result] == ["alpha", "beta"]


def test_search_selected_queries_manual_empty_results(monkeypatch):
    monkeypatch.setattr(cli, "search", lambda *a, **k: [])
    assert cli._search_selected_queries("alpha\nbeta", [], None, strategy="manual") == []


def test_print_results_skips_empty_results(monkeypatch):
    called = []
    monkeypatch.setattr(cli, "display_results_table", lambda *a, **k: called.append(True))
    cli._print_results([])
    assert called == []


def test_print_results_displays_nonempty_results(monkeypatch):
    called = []
    rows = [{"name": "f"}]
    monkeypatch.setattr(cli, "display_results_table", lambda results, **k: called.append(results))
    cli._print_results(rows, query="find f")
    assert called == [rows]


def test_show_result_details_returns_for_empty_results(monkeypatch):
    warnings = []
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    cli._show_result_details([])
    assert warnings


def test_show_result_details_back_returns(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "back")
    cli._show_result_details([{"name": "f"}])


def test_show_result_details_quit_returns(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "q")
    cli._show_result_details([{"name": "f"}])


def test_show_result_details_retries_invalid_then_shows_valid(monkeypatch):
    choices = iter(["oops", "9", "1", ""])
    shown, errors = [], []
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    monkeypatch.setattr(cli, "display_error", errors.append)
    monkeypatch.setattr(cli, "display_result_details", lambda result, rank: shown.append((result, rank)))
    result = {"name": "f"}
    cli._show_result_details([result])
    assert len(errors) == 2
    assert shown == [(result, 1)]


def test_display_next_menu_uses_results_menu(monkeypatch):
    called = []
    monkeypatch.setattr(cli, "display_results_menu", lambda: called.append(True))
    cli._display_next_menu(True)
    assert called == [True]


def test_display_next_menu_without_results_prints_choices(capsys):
    cli._display_next_menu(False)
    output = capsys.readouterr().out
    assert "Search again" in output
    assert "Quit" in output


@pytest.mark.parametrize("choice", ["q", "quit", "exit"])
def test_interactive_app_quits_cleanly(monkeypatch, choice):
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _: choice)
    monkeypatch.setattr(cli, "display_success", lambda message: None)
    assert cli.run_interactive() == 0


def test_main_without_arguments_enters_interactive(monkeypatch):
    monkeypatch.setattr(cli.sys, "argv", ["jct"])
    monkeypatch.setattr(cli, "run_interactive", lambda: 7)
    assert cli.main() == 7


def test_main_unknown_command_is_rejected_by_argparse(monkeypatch):
    monkeypatch.setattr(cli.sys, "argv", ["jct", "unknown"])
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 2


def test_clipboard_tries_next_command_after_missing_utility(monkeypatch):
    monkeypatch.setattr(terminal.sys, "platform", "linux")
    outcomes = iter([FileNotFoundError(), subprocess.CompletedProcess([], 0)])
    calls = []
    def fake_run(command, **kwargs):
        calls.append(command)
        outcome = next(outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome
    monkeypatch.setattr(terminal.subprocess, "run", fake_run)
    assert terminal._copy_to_clipboard("hello") is True
    assert len(calls) == 2


def test_clipboard_returns_false_when_all_utilities_missing(monkeypatch):
    monkeypatch.setattr(terminal.sys, "platform", "linux")
    monkeypatch.setattr(terminal.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(OSError("missing")))
    assert terminal._copy_to_clipboard("hello") is False


def test_clipboard_returns_false_for_nonzero_exit(monkeypatch):
    monkeypatch.setattr(terminal.sys, "platform", "win32")
    monkeypatch.setattr(terminal.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess([], 1))
    assert terminal._copy_to_clipboard("hello") is False


def test_display_code_skips_blank_source():
    terminal.display_code("   \n")


def test_display_code_noninteractive_does_not_prompt(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("should not prompt"))
    terminal.display_code("print('hi')", interactive_copy=False)


def test_display_markdown_empty_response(capsys):
    terminal.display_markdown_with_code("  ")
    assert "empty" in capsys.readouterr().out.lower()


def test_display_markdown_renders_text_around_code(monkeypatch):
    calls = []
    monkeypatch.setattr(terminal.console, "print", lambda item: calls.append(item))
    monkeypatch.setattr(terminal, "display_code", lambda *a, **k: calls.append("CODE"))
    terminal.display_markdown_with_code("Before\n```python\nprint(1)\n```\nAfter", interactive_copy=False)
    assert "CODE" in calls
    assert len(calls) == 3


def test_display_result_details_without_optional_fields(monkeypatch):
    calls = []
    monkeypatch.setattr(terminal.console, "print", lambda item: calls.append(item))
    terminal.display_result_details({})
    assert calls


def test_display_result_details_includes_docstring_and_code(monkeypatch):
    calls = []
    monkeypatch.setattr(terminal.console, "print", lambda item: calls.append(item))
    monkeypatch.setattr(terminal, "display_code", lambda *a, **k: calls.append("code"))
    terminal.display_result_details({"name": "f", "docstring": "desc", "code": "pass"}, rank=2)
    assert "code" in calls


@pytest.mark.parametrize("message", ["ok", "warning", "failure"])
def test_terminal_status_helpers_accept_messages(message):
    terminal.display_search_status(message)
    terminal.display_success(message)
    terminal.display_warning(message)
    terminal.display_error(message)


def test_terminal_displays_original_and_alternatives(monkeypatch):
    calls = []
    monkeypatch.setattr(terminal, "display_original_query", lambda q: calls.append(("original", q)))
    monkeypatch.setattr(terminal, "display_reformulated_queries", lambda q: calls.append(("alternatives", q)))
    terminal.display_original_and_alternatives("original", ["one", "two"])
    assert calls == [("original", "original"), ("alternatives", ["one", "two"])]


@pytest.mark.parametrize("choice,expected", [
    ("0", ("original query", "single")),
    ("o", ("original query", "single")),
    ("original", ("original query", "single")),
    ("a", ("original query", "automatic")),
    ("automatic", ("original query", "automatic")),
    ("b", ("original query", "cancel")),
    ("back", ("original query", "cancel")),
    ("cancel", ("original query", "cancel")),
])
def test_query_strategy_shortcuts(monkeypatch, choice, expected):
    monkeypatch.setattr(cli, "reformulate_query", lambda query: ["alternative"])
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda items: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda prompt: choice)
    assert cli._choose_search_query("original query") == expected


def test_query_strategy_noninteractive_skips_reformulation(monkeypatch):
    monkeypatch.setattr(cli, "reformulate_query", lambda query: pytest.fail("must not reformulate"))
    assert cli._choose_search_query("original query", interactive=False) == ("original query", "single")


def test_query_strategy_reformulation_failure_falls_back(monkeypatch):
    warnings = []
    monkeypatch.setattr(cli, "reformulate_query", lambda query: (_ for _ in ()).throw(RuntimeError("offline")))
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    assert cli._choose_search_query("original query") == ("original query", "single")
    assert any("offline" in warning for warning in warnings)


def test_query_strategy_manual_selects_multiple_and_original(monkeypatch):
    inputs = iter(["m", "1,3"])
    monkeypatch.setattr(cli, "reformulate_query", lambda query: ["first", "second"])
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda items: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    assert cli._choose_search_query("original") == ("original\nfirst", "manual")


def test_query_strategy_manual_retries_invalid_then_accepts(monkeypatch):
    inputs = iter(["m", "bad", "m", "99", "m", "1"])
    errors = []
    monkeypatch.setattr(cli, "reformulate_query", lambda query: ["first"])
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda items: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    monkeypatch.setattr(cli, "display_error", errors.append)
    monkeypatch.setattr(cli, "display_warning", lambda message: None)
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    assert cli._choose_search_query("original") == ("first", "single")
    assert len(errors) == 2


def test_query_strategy_manual_zero_must_be_alone(monkeypatch):
    inputs = iter(["m", "0,1", "m", "0"])
    errors = []
    monkeypatch.setattr(cli, "reformulate_query", lambda query: ["first"])
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda items: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    monkeypatch.setattr(cli, "display_error", errors.append)
    monkeypatch.setattr(cli, "display_warning", lambda message: None)
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    assert cli._choose_search_query("original") == ("original", "single")
    assert errors


def test_query_strategy_retries_blank_manual_selection(monkeypatch):
    inputs = iter(["m", "", "m", "1"])
    warnings = []
    monkeypatch.setattr(cli, "reformulate_query", lambda query: ["first"])
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda items: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    assert cli._choose_search_query("original") == ("first", "single")
    assert warnings


def test_query_strategy_retries_empty_alternative_selection(monkeypatch):
    inputs = iter(["m", ",,,", "m", "2"])
    warnings = []
    monkeypatch.setattr(cli, "reformulate_query", lambda query: ["first", "second"])
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda items: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    assert cli._choose_search_query("original") == ("second", "single")
    assert warnings


def test_query_strategy_retries_unrecognized_strategy(monkeypatch):
    inputs = iter(["?", "b"])
    errors = []
    monkeypatch.setattr(cli, "reformulate_query", lambda query: ["first"])
    monkeypatch.setattr(cli, "display_original_query", lambda query: None)
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda items: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    monkeypatch.setattr(cli, "display_error", errors.append)
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    assert cli._choose_search_query("original") == ("original", "cancel")
    assert errors


def test_run_fallback_returns_failure_when_disabled(monkeypatch):
    warnings = []
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli.run_fallback("query", no_llm=True) == 1
    assert warnings


def test_run_fallback_displays_generated_answer(monkeypatch):
    from jct import llm_runtime
    rendered = []
    monkeypatch.setattr(llm_runtime, "generate_fallback", lambda query: "An explanation")
    monkeypatch.setattr(cli, "display_markdown_with_code", rendered.append)
    assert cli.run_fallback("explain lists") == 0
    assert rendered == ["An explanation"]


def test_run_fallback_handles_empty_generated_answer(monkeypatch):
    from jct import llm_runtime
    warnings = []
    monkeypatch.setattr(llm_runtime, "generate_fallback", lambda query: "")
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli.run_fallback("explain lists") == 1
    assert warnings


def test_run_fallback_handles_runtime_failure(monkeypatch):
    from jct import llm_runtime
    warnings = []
    monkeypatch.setattr(llm_runtime, "generate_fallback", lambda query: (_ for _ in ()).throw(RuntimeError("runtime down")))
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli.run_fallback("explain lists") == 1
    assert any("runtime down" in warning for warning in warnings)


def _search_args(tmp_path, **overrides):
    from argparse import Namespace
    values = dict(query="find a function", path=str(tmp_path), top_k=5,
                  min_score=0.5, no_cache=False, no_llm=True,
                  no_query_expansion=False, no_typo_correction=False,
                  no_query_reformulation=True, json=False)
    values.update(overrides)
    return Namespace(**values)


def test_run_search_returns_two_for_blank_query(tmp_path, monkeypatch):
    errors = []
    monkeypatch.setattr(cli, "display_error", errors.append)
    assert cli.run_search(_search_args(tmp_path, query=" ")) == 2
    assert errors


def test_run_search_returns_two_for_missing_path(tmp_path, monkeypatch):
    errors = []
    monkeypatch.setattr(cli, "display_error", errors.append)
    assert cli.run_search(_search_args(tmp_path / "missing")) == 2


@pytest.mark.parametrize("top_k,min_score", [(0, 0.5), (1, -0.1), (1, 1.1), (1, float("nan")), (1, float("inf"))])
def test_run_search_rejects_invalid_numeric_options(tmp_path, monkeypatch, top_k, min_score):
    errors = []
    monkeypatch.setattr(cli, "display_error", errors.append)
    assert cli.run_search(_search_args(tmp_path, top_k=top_k, min_score=min_score)) == 2
    assert errors


def test_run_search_rejects_regular_file_source(tmp_path, monkeypatch):
    source = tmp_path / "notes.txt"
    source.write_text("not a project")
    errors = []
    monkeypatch.setattr(cli, "display_error", errors.append)
    assert cli.run_search(_search_args(tmp_path, path=str(source))) == 2
    assert errors


def test_run_search_handles_index_exception(tmp_path, monkeypatch):
    errors = []
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: (_ for _ in ()).throw(OSError("denied")))
    monkeypatch.setattr(cli, "display_error", errors.append)
    assert cli.run_search(_search_args(tmp_path)) == 1
    assert any("denied" in message for message in errors)


def test_run_search_handles_empty_index_with_llm_disabled(tmp_path, monkeypatch):
    warnings = []
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: ([], None))
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli.run_search(_search_args(tmp_path)) == 1
    assert warnings


def test_run_search_json_empty_index_writes_empty_results(tmp_path, monkeypatch):
    outputs = []
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: ([], None))
    monkeypatch.setattr(cli, "write_json_response", lambda **kwargs: outputs.append(kwargs))
    args = _search_args(tmp_path, json=True)
    assert cli.run_search(args) == 1
    assert outputs == [{"query": "find a function", "results": []}]


def test_run_search_search_exception_writes_json_empty_response(tmp_path, monkeypatch):
    outputs = []
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: ([{"name": "f"}], np.ones((1, 2))))
    monkeypatch.setattr(cli, "search", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("bad query")))
    monkeypatch.setattr(cli, "write_json_response", lambda **kwargs: outputs.append(kwargs))
    monkeypatch.setattr(cli, "display_error", lambda message: None)
    assert cli.run_search(_search_args(tmp_path, json=True)) == 1
    assert outputs[0]["results"] == []


def test_run_search_json_success_returns_zero(tmp_path, monkeypatch):
    outputs = []
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: ([{"name": "f"}], np.ones((1, 2))))
    monkeypatch.setattr(cli, "search", lambda *a, **k: [{"name": "f"}])
    monkeypatch.setattr(cli, "write_json_response", lambda **kwargs: outputs.append(kwargs))
    assert cli.run_search(_search_args(tmp_path, json=True)) == 0
    assert outputs[0]["results"] == [{"name": "f"}]


def test_run_search_no_results_and_llm_disabled(tmp_path, monkeypatch):
    warnings = []
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: ([{"name": "f"}], np.ones((1, 2))))
    monkeypatch.setattr(cli, "search", lambda *a, **k: [])
    monkeypatch.setattr(cli, "display_source_info", lambda *a: None)
    monkeypatch.setattr(cli, "display_no_results", lambda *a: None)
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli.run_search(_search_args(tmp_path)) == 1
    assert warnings


def test_run_search_success_displays_results(tmp_path, monkeypatch):
    displayed = []
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: ([{"name": "f"}], np.ones((1, 2))))
    monkeypatch.setattr(cli, "search", lambda *a, **k: [{"name": "f"}])
    monkeypatch.setattr(cli, "display_source_info", lambda *a: None)
    monkeypatch.setattr(cli, "_print_results", lambda results, **k: displayed.extend(results))
    assert cli.run_search(_search_args(tmp_path)) == 0
    assert displayed == [{"name": "f"}]


def test_interactive_search_quits_from_query_prompt(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: "q")
    assert cli._interactive_search([], None, __import__("pathlib").Path(".")) == "quit"


def test_interactive_search_rejects_blank_then_accepts_quit(monkeypatch):
    inputs = iter(["", "quit"])
    warnings = []
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli._interactive_search([], None, __import__("pathlib").Path(".")) == "quit"
    assert warnings


def test_interactive_search_returns_menu_after_results(monkeypatch):
    inputs = iter(["find function", "5"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    monkeypatch.setattr(cli, "_choose_search_query", lambda query: (query, "single"))
    monkeypatch.setattr(cli, "_search_selected_queries", lambda *a, **k: [{"name": "f"}])
    monkeypatch.setattr(cli, "_print_results", lambda *a, **k: None)
    assert cli._interactive_search([], None, __import__("pathlib").Path(".")) == "menu"


def test_interactive_search_returns_source_choice(monkeypatch):
    inputs = iter(["find function", "4"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    monkeypatch.setattr(cli, "_choose_search_query", lambda query: (query, "single"))
    monkeypatch.setattr(cli, "_search_selected_queries", lambda *a, **k: [{"name": "f"}])
    monkeypatch.setattr(cli, "_print_results", lambda *a, **k: None)
    assert cli._interactive_search([], None, __import__("pathlib").Path(".")) == "source"

# Additional coverage for source selection, interactive session transitions,
# and terminal output branches. These tests exercise user-visible behavior.

@pytest.mark.parametrize("choice", ["b", "back", "q", "quit"])
def test_choose_source_back_aliases(monkeypatch, choice):
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _: choice)
    assert cli._choose_source() is None


def test_choose_source_current_directory(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _: "1")
    monkeypatch.chdir(tmp_path)
    assert cli._choose_source() == tmp_path


def test_choose_source_rejects_folder_choice_when_zip_required(monkeypatch, tmp_path):
    choices = iter(["1", "3", str(tmp_path / "archive.zip")])
    archive = tmp_path / "archive.zip"
    archive.write_bytes(b"PK")
    warnings = []
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli._choose_source(required_kind="zip") == archive
    assert warnings


def test_choose_source_retries_blank_folder_path(monkeypatch, tmp_path):
    choices = iter(["2", "", "2", str(tmp_path)])
    warnings = []
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli._choose_source() == tmp_path
    assert warnings


def test_choose_source_retries_missing_folder(monkeypatch, tmp_path):
    choices = iter(["2", str(tmp_path / "missing"), "b"])
    errors = []
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    monkeypatch.setattr(cli, "display_error", errors.append)
    assert cli._choose_source() is None
    assert any("does not exist" in item for item in errors)


def test_choose_source_rejects_file_as_folder(monkeypatch, tmp_path):
    file_path = tmp_path / "not-folder.txt"
    file_path.write_text("x")
    choices = iter(["2", str(file_path), "b"])
    errors = []
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    monkeypatch.setattr(cli, "display_error", errors.append)
    assert cli._choose_source() is None
    assert any("not a directory" in item for item in errors)


def test_choose_source_accepts_zip_case_insensitively(monkeypatch, tmp_path):
    archive = tmp_path / "project.ZIP"
    archive.write_bytes(b"PK")
    choices = iter(["3", str(archive)])
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    assert cli._choose_source() == archive


def test_choose_source_rejects_non_zip_file(monkeypatch, tmp_path):
    file_path = tmp_path / "project.txt"
    file_path.write_text("not a zip")
    choices = iter(["3", str(file_path), "b"])
    errors = []
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    monkeypatch.setattr(cli, "display_error", errors.append)
    assert cli._choose_source() is None
    assert any("valid .zip" in item for item in errors)


def test_choose_source_rejects_invalid_menu_choice(monkeypatch):
    choices = iter(["x", "b"])
    errors = []
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    monkeypatch.setattr(cli, "display_error", errors.append)
    assert cli._choose_source() is None
    assert errors


def test_run_interactive_help_then_quit(monkeypatch):
    choices = iter(["4", "q"])
    calls = []
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "display_help", lambda: calls.append("help"))
    monkeypatch.setattr(cli, "display_success", lambda message: calls.append(message))
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    assert cli.run_interactive() == 0
    assert calls[0] == "help"


def test_run_interactive_settings_then_invalid_then_quit(monkeypatch):
    choices = iter(["5", "invalid", "q"])
    warnings, errors = [], []
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    monkeypatch.setattr(cli, "display_error", errors.append)
    monkeypatch.setattr(cli, "display_success", lambda _: None)
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    assert cli.run_interactive() == 0
    assert warnings and errors


def test_run_interactive_cancelled_source_returns_to_menu(monkeypatch):
    choices = iter(["1", "q"])
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "_choose_source", lambda **kwargs: None)
    monkeypatch.setattr(cli, "display_success", lambda _: None)
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    assert cli.run_interactive() == 0


def test_terminal_display_code_handles_eof(monkeypatch):
    monkeypatch.setattr(terminal.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(terminal.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(terminal.console, "print", lambda *a, **k: None)
    monkeypatch.setattr(terminal, "input", lambda *_: (_ for _ in ()).throw(EOFError()), raising=False)
    terminal.display_code("print('x')")


def test_terminal_display_code_handles_keyboard_interrupt(monkeypatch):
    monkeypatch.setattr(terminal.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(terminal.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(terminal.console, "print", lambda *a, **k: None)
    monkeypatch.setattr(terminal, "input", lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()), raising=False)
    terminal.display_code("print('x')")


@pytest.mark.parametrize("score", [0.9, 0.7, 0.4])
def test_terminal_results_table_formats_score_bands(monkeypatch, score):
    printed = []
    monkeypatch.setattr(terminal.console, "print", lambda item=None: printed.append(item))
    terminal.display_results_table([{"score": score, "name": "f", "type": "function", "file": "a.py", "start_line": 3}], query="find f")
    assert len(printed) >= 2


def test_terminal_results_table_empty_warns(monkeypatch):
    warnings = []
    monkeypatch.setattr(terminal, "display_warning", warnings.append)
    terminal.display_results_table([])
    assert warnings


def test_terminal_display_markdown_only_code_block(monkeypatch):
    seen = []
    monkeypatch.setattr(terminal, "display_code", lambda code, **kwargs: seen.append(code))
    monkeypatch.setattr(terminal.console, "print", lambda *a, **k: None)
    terminal.display_markdown_with_code("```python\nprint(1)\n```", interactive_copy=False)
    assert seen == ["print(1)\n"]


def test_terminal_display_banner_and_menus_render(monkeypatch):
    rendered = []
    monkeypatch.setattr(terminal.console, "print", lambda item="": rendered.append(item))
    terminal.display_banner()
    terminal.display_main_menu()
    terminal.display_source_menu()
    assert len(rendered) >= 5

class _FakeProgress:
    def __enter__(self):
        return self
    def __exit__(self, *_):
        return False
    def add_task(self, *_args, **_kwargs):
        return 1
    def update(self, *_args, **_kwargs):
        return None


@pytest.mark.parametrize("action", ["4", "5", "q"])
def test_interactive_search_returns_requested_navigation_action(monkeypatch, action):
    inputs = iter(["find a function", "0", action])
    monkeypatch.setattr("builtins.input", lambda *_: next(inputs))
    monkeypatch.setattr(cli, "_choose_search_query", lambda q: (q, "single"))
    monkeypatch.setattr(cli, "display_search_progress", _FakeProgress)
    monkeypatch.setattr(cli, "_search_selected_queries", lambda *a, **k: [{"name": "f"}])
    monkeypatch.setattr(cli, "_print_results", lambda *a, **k: None)
    monkeypatch.setattr(cli, "_display_next_menu", lambda **k: None)
    assert cli._interactive_search([], None, __import__("pathlib").Path(".")) == {"4": "source", "5": "menu", "q": "quit"}[action]


def test_interactive_search_empty_query_retries_then_quits(monkeypatch):
    inputs = iter(["", "q"])
    warnings = []
    monkeypatch.setattr("builtins.input", lambda *_: next(inputs))
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli._interactive_search([], None, __import__("pathlib").Path(".")) == "quit"
    assert warnings


def test_interactive_search_cancelled_query_selection_retries(monkeypatch):
    inputs = iter(["find code", "q"])
    monkeypatch.setattr("builtins.input", lambda *_: next(inputs))
    monkeypatch.setattr(cli, "_choose_search_query", lambda *_: (None, "cancel"))
    assert cli._interactive_search([], None, __import__("pathlib").Path(".")) == "quit"


def test_interactive_search_search_exception_retries(monkeypatch):
    inputs = iter(["find code", "0", "q"])
    errors = []
    monkeypatch.setattr("builtins.input", lambda *_: next(inputs))
    monkeypatch.setattr(cli, "_choose_search_query", lambda q: (q, "single"))
    monkeypatch.setattr(cli, "display_search_progress", _FakeProgress)
    monkeypatch.setattr(cli, "_search_selected_queries", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("bad search")))
    monkeypatch.setattr(cli, "display_error", errors.append)
    assert cli._interactive_search([], None, __import__("pathlib").Path(".")) == "quit"
    assert errors


def test_interactive_search_no_results_no_llm_and_invalid_menu(monkeypatch):
    inputs = iter(["find code", "0", "1", "x", "2", "q"])
    warnings = []
    monkeypatch.setattr("builtins.input", lambda *_: next(inputs))
    monkeypatch.setattr(cli, "_choose_search_query", lambda q: (q, "single"))
    monkeypatch.setattr(cli, "display_search_progress", _FakeProgress)
    monkeypatch.setattr(cli, "_search_selected_queries", lambda *a, **k: [])
    monkeypatch.setattr(cli, "display_no_results", lambda *a: None)
    monkeypatch.setattr(cli, "_display_next_menu", lambda **k: None)
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli._interactive_search([], None, __import__("pathlib").Path("."), no_llm=True) == "quit"
    assert len(warnings) >= 2


def test_interactive_search_threshold_validation_and_rerun(monkeypatch):
    inputs = iter(["find code", "3", "bad", "3", "1.5", "3", "0.7", "5"])
    errors = []
    search_calls = []
    monkeypatch.setattr("builtins.input", lambda *_: next(inputs))
    monkeypatch.setattr(cli, "_choose_search_query", lambda q: (q, "single"))
    monkeypatch.setattr(cli, "display_search_progress", _FakeProgress)
    monkeypatch.setattr(cli, "_search_selected_queries", lambda *a, **k: search_calls.append(k["min_score"]) or [{"name": "f"}])
    monkeypatch.setattr(cli, "_print_results", lambda *a, **k: None)
    monkeypatch.setattr(cli, "_display_next_menu", lambda **k: None)
    monkeypatch.setattr(cli, "display_error", errors.append)
    assert cli._interactive_search([], None, __import__("pathlib").Path(".")) == "menu"
    assert errors and search_calls == [0.5, 0.7]


def test_interactive_search_threshold_search_failure_is_recoverable(monkeypatch):
    inputs = iter(["find code", "3", "0.8", "5"])
    calls, errors = [], []
    def fake_search(*_a, **kwargs):
        calls.append(kwargs["min_score"])
        if len(calls) == 2:
            raise RuntimeError("rerun failed")
        return [{"name": "f"}]
    monkeypatch.setattr("builtins.input", lambda *_: next(inputs))
    monkeypatch.setattr(cli, "_choose_search_query", lambda q: (q, "single"))
    monkeypatch.setattr(cli, "display_search_progress", _FakeProgress)
    monkeypatch.setattr(cli, "_search_selected_queries", fake_search)
    monkeypatch.setattr(cli, "_print_results", lambda *a, **k: None)
    monkeypatch.setattr(cli, "_display_next_menu", lambda **k: None)
    monkeypatch.setattr(cli, "display_error", errors.append)
    assert cli._interactive_search([], None, __import__("pathlib").Path(".")) == "menu"
    assert errors


def test_interactive_search_fallback_yes(monkeypatch):
    inputs = iter(["find code", "yes", "2", "q"])
    fallback, warnings = [], []
    monkeypatch.setattr("builtins.input", lambda *_: next(inputs))
    monkeypatch.setattr(cli, "_choose_search_query", lambda q: (q, "single"))
    monkeypatch.setattr(cli, "display_search_progress", _FakeProgress)
    monkeypatch.setattr(cli, "_search_selected_queries", lambda *a, **k: [])
    monkeypatch.setattr(cli, "display_no_results", lambda *a: None)
    monkeypatch.setattr(cli, "run_fallback", fallback.append)
    monkeypatch.setattr(cli, "_display_next_menu", lambda **k: None)
    assert cli._interactive_search([], None, __import__("pathlib").Path(".")) == "quit"
    assert fallback == ["find code"]


def test_choose_search_query_falls_back_when_reformulation_raises(monkeypatch):
    warnings = []
    monkeypatch.setattr(cli, "display_original_query", lambda *_: None)
    monkeypatch.setattr(cli, "reformulate_query", lambda *_: (_ for _ in ()).throw(RuntimeError("offline")))
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli._choose_search_query("find parser", interactive=True) == ("find parser", "single")
    assert any("Could not generate" in message for message in warnings)


def test_run_fallback_reports_unavailable_runtime_on_import_error(monkeypatch):
    import builtins
    original_import = builtins.__import__
    warnings = []
    def blocked_import(name, *args, **kwargs):
        if name == "jct.llm_runtime":
            raise ImportError("runtime unavailable")
        return original_import(name, *args, **kwargs)
    monkeypatch.setattr(builtins, "__import__", blocked_import)
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli.run_fallback("explain this") == 1
    assert any("fallback is unavailable" in message for message in warnings)
