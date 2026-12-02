"""Regression tests for remaining CLI branches and user-facing paths."""
from __future__ import annotations

import argparse
from pathlib import Path
from types import SimpleNamespace

import pytest

from jct import cli


def test_choose_query_manual_selection_with_original(monkeypatch):
    answers = iter(["m", "1,2"])
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "reformulate_query", lambda _q: ["first", "second"])
    monkeypatch.setattr(cli, "display_original_query", lambda *_: None)
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda *_: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    assert cli._choose_search_query("original") == ("first\nsecond", "manual")


def test_choose_query_manual_selects_only_original(monkeypatch):
    answers = iter(["m", "3"])
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "reformulate_query", lambda _q: ["first", "second"])
    for name in ("display_original_query", "display_reformulated_queries", "display_search_strategy_menu"):
        monkeypatch.setattr(cli, name, lambda *_: None)
    assert cli._choose_search_query("original") == ("original", "single")


def test_choose_query_manual_retries_invalid_then_accepts(monkeypatch):
    answers = iter(["m", "0,1", "m", "1"])
    errors = []
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "reformulate_query", lambda _q: ["first"])
    monkeypatch.setattr(cli, "display_error", errors.append)
    monkeypatch.setattr(cli, "display_original_query", lambda *_: None)
    monkeypatch.setattr(cli, "display_reformulated_queries", lambda *_: None)
    monkeypatch.setattr(cli, "display_search_strategy_menu", lambda: None)
    assert cli._choose_search_query("original") == ("first", "single")
    assert errors


def test_choose_query_reformulation_exception_falls_back(monkeypatch):
    warnings = []
    monkeypatch.setattr(cli, "reformulate_query", lambda *_: (_ for _ in ()).throw(RuntimeError("offline")))
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    monkeypatch.setattr(cli, "display_original_query", lambda *_: None)
    assert cli._choose_search_query("original") == ("original", "single")
    assert any("offline" in warning for warning in warnings)


@pytest.mark.parametrize("required,answers,expected", [
    ("folder", ["1"], "cwd"),
    ("zip", ["3", "archive.ZIP"], "zip"),
])
def test_choose_source_valid_selection(monkeypatch, tmp_path, required, answers, expected):
    archive = tmp_path / "archive.ZIP"
    archive.write_bytes(b"zip")
    responses = iter([str(archive) if item == "archive.ZIP" else item for item in answers])
    monkeypatch.setattr("builtins.input", lambda _="": next(responses))
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    result = cli._choose_source(required)
    if expected == "cwd":
        assert result == Path.cwd()
    else:
        assert result == archive


def test_choose_source_retries_invalid_path_and_bad_extension(monkeypatch, tmp_path):
    plain = tmp_path / "notes.txt"
    plain.write_text("not a zip")
    valid = tmp_path / "project.zip"
    valid.write_bytes(b"zip")
    answers = iter(["2", str(tmp_path / "missing"), "2", str(plain), "3", str(valid)])
    errors = []
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr(cli, "display_error", errors.append)
    assert cli._choose_source() == valid
    assert len(errors) == 2


def test_choose_source_rejects_empty_path_then_back(monkeypatch):
    answers = iter(["2", "", "b"])
    warnings = []
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli._choose_source() is None
    assert warnings


def test_run_search_indexing_exception_returns_one(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: (_ for _ in ()).throw(OSError("denied")))
    errors = []
    monkeypatch.setattr(cli, "display_error", errors.append)
    args = argparse.Namespace(query="find", path=str(tmp_path), json=False)
    assert cli.run_search(args) == 1
    assert any("denied" in error for error in errors)


def test_run_search_json_search_exception_writes_empty_response(monkeypatch, tmp_path):
    responses = []
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: ([{"code": "pass"}], object()))
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False)
    monkeypatch.setattr(cli.sys.stdout, "isatty", lambda: False)
    monkeypatch.setattr(cli, "search", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("search broke")))
    monkeypatch.setattr(cli, "write_json_response", lambda **kwargs: responses.append(kwargs))
    args = argparse.Namespace(query="find", path=str(tmp_path), json=True)
    assert cli.run_search(args) == 1
    assert responses == [{"query": "find", "results": []}]


def test_run_search_interactive_cancel_returns_zero(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: ([{"code": "pass"}], object()))
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(cli, "display_source_info", lambda *_: None)
    monkeypatch.setattr(cli, "_choose_search_query", lambda *_a, **_k: ("find", "cancel"))
    args = argparse.Namespace(query="find", path=str(tmp_path), json=False)
    assert cli.run_search(args) == 0


def test_interactive_search_no_results_and_fallback_declined(monkeypatch, tmp_path):
    answers = iter(["find", "n", "q"])
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "_choose_search_query", lambda q: (q, "single"))
    monkeypatch.setattr(cli, "_search_selected_queries", lambda *a, **k: [])
    monkeypatch.setattr(cli, "display_no_results", lambda *_: None)
    monkeypatch.setattr(cli, "_display_next_menu", lambda **_: None)
    monkeypatch.setattr(cli, "display_search_progress", lambda *a, **k: _NullProgress())
    assert cli._interactive_search([], None, tmp_path) == "quit"


class _NullProgress:
    def __enter__(self):
        return self
    def __exit__(self, *_args):
        return False
    def add_task(self, *_args, **_kwargs):
        return 1
    def update(self, *_args, **_kwargs):
        return None


def test_run_interactive_help_settings_then_quit(monkeypatch):
    answers = iter(["4", "5", "q"])
    calls = []
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "display_help", lambda: calls.append("help"))
    monkeypatch.setattr(cli, "display_warning", lambda *_: calls.append("settings"))
    monkeypatch.setattr(cli, "display_success", lambda *_: None)
    assert cli.run_interactive() == 0
    assert calls == ["help", "settings"]


def test_run_interactive_invalid_choice_then_cancel_source(monkeypatch):
    answers = iter(["x", "1", "b", "q"])
    errors = []
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "display_error", errors.append)
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr(cli, "display_success", lambda *_: None)
    assert cli.run_interactive() == 0
    assert errors


def test_run_interactive_loads_empty_source_then_returns_to_menu(monkeypatch, tmp_path):
    answers = iter(["1", "1", "q"])
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr(cli, "_load_source", lambda *_: ([], None))
    monkeypatch.setattr(cli, "display_success", lambda *_: None)
    assert cli.run_interactive() == 0


def test_run_interactive_search_action_and_quit(monkeypatch):
    answers = iter(["1", "1"])
    actions = iter(["search", "quit"])
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr(cli, "_load_source", lambda *_: ([{"code": "x"}], object()))
    monkeypatch.setattr(cli, "_interactive_search", lambda *_a, **_k: next(actions))
    monkeypatch.setattr(cli, "display_success", lambda *_: None)
    assert cli.run_interactive() == 0


def test_choose_source_enforces_required_zip_and_folder(monkeypatch, tmp_path):
    archive = tmp_path / "valid.zip"
    archive.write_bytes(b"zip")
    answers = iter(["2", "3", "", "3", str(archive)])
    warnings = []
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli._choose_source("zip") == archive
    assert len(warnings) == 2


def test_choose_source_folder_requirement_rejects_zip_then_back(monkeypatch):
    answers = iter(["3", "b"])
    warnings = []
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli._choose_source("folder") is None
    assert warnings


def test_choose_source_zip_missing_path_retries(monkeypatch, tmp_path):
    archive = tmp_path / "good.zip"
    archive.write_bytes(b"zip")
    answers = iter(["3", "", "3", str(tmp_path / "missing.zip"), "3", str(archive)])
    warnings, errors = [], []
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    monkeypatch.setattr(cli, "display_error", errors.append)
    assert cli._choose_source() == archive
    assert warnings and errors


def test_run_search_non_json_search_exception(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: ([{"code": "x"}], object()))
    monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(isatty=lambda: False))
    monkeypatch.setattr(cli.sys, "stdout", SimpleNamespace(isatty=lambda: False))
    monkeypatch.setattr(cli, "display_source_info", lambda *_: None)
    monkeypatch.setattr(cli, "search", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    errors = []
    monkeypatch.setattr(cli, "display_error", errors.append)
    args = argparse.Namespace(query="find", path=str(tmp_path), json=False)
    assert cli.run_search(args) == 1
    assert any("boom" in item for item in errors)


def test_run_search_interactive_strategy_searches_selected_queries(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: ([{"code": "x"}], object()))
    monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(cli.sys, "stdout", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(cli, "display_source_info", lambda *_: None)
    monkeypatch.setattr(cli, "_choose_search_query", lambda *_a, **_k: ("chosen", "manual"))
    calls = []
    monkeypatch.setattr(cli, "_search_selected_queries", lambda query, *_a, **_k: calls.append(query) or [{"name": "hit"}])
    monkeypatch.setattr(cli, "_print_results", lambda *_a, **_k: None)
    args = argparse.Namespace(query="original", path=str(tmp_path), json=False)
    assert cli.run_search(args) == 0
    assert calls == ["chosen"]


def test_interactive_search_inspects_result_then_quits(monkeypatch, tmp_path):
    answers = iter(["find", "1", "q"])
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "_choose_search_query", lambda q: (q, "single"))
    monkeypatch.setattr(cli, "_search_selected_queries", lambda *a, **k: [{"name": "hit"}])
    monkeypatch.setattr(cli, "_print_results", lambda *_a, **_k: None)
    monkeypatch.setattr(cli, "_show_result_details", lambda *_: None)
    monkeypatch.setattr(cli, "_display_next_menu", lambda **_: None)
    monkeypatch.setattr(cli, "display_search_progress", lambda *a, **k: _NullProgress())
    assert cli._interactive_search([], None, tmp_path) == "quit"


def test_run_interactive_selects_zip_then_returns_to_menu(monkeypatch):
    answers = iter(["2", "q"])
    actions = iter(["menu"])
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr(cli, "_choose_source", lambda **_k: Path("project.zip"))
    monkeypatch.setattr(cli, "_load_source", lambda *_: ([{"code": "x"}], object()))
    monkeypatch.setattr(cli, "_interactive_search", lambda *_a, **_k: next(actions))
    monkeypatch.setattr(cli, "display_success", lambda *_: None)
    assert cli.run_interactive() == 0


def test_run_interactive_choose_new_source_then_cancel(monkeypatch):
    answers = iter(["3", "q"])
    actions = iter(["source"])
    sources = iter([Path("first"), None])
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "_choose_source", lambda **_k: next(sources))
    monkeypatch.setattr(cli, "_load_source", lambda *_: ([{"code": "x"}], object()))
    monkeypatch.setattr(cli, "_interactive_search", lambda *_a, **_k: next(actions))
    monkeypatch.setattr(cli, "display_success", lambda *_: None)
    assert cli.run_interactive() == 0


def test_run_interactive_folder_selection_and_menu_return(monkeypatch):
    answers = iter(["1", "q"])
    actions = iter(["menu"])
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "_choose_source", lambda **_k: Path("folder"))
    monkeypatch.setattr(cli, "_load_source", lambda *_: ([{"code": "x"}], object()))
    monkeypatch.setattr(cli, "_interactive_search", lambda *_a, **_k: next(actions))
    monkeypatch.setattr(cli, "display_success", lambda *_: None)
    assert cli.run_interactive() == 0


def test_main_without_command_parser_help(monkeypatch, capsys):
    monkeypatch.setattr(cli.sys, "argv", ["jct", "--help"])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 0
    assert "usage:" in capsys.readouterr().out.lower()


def test_run_interactive_accepts_replacement_source(monkeypatch):
    answers = iter(["3", "q"])
    actions = iter(["source", "menu"])
    sources = iter([Path("first"), Path("second")])
    loaded = []
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "_choose_source", lambda **_k: next(sources))
    monkeypatch.setattr(cli, "_load_source", lambda path: (loaded.append(path) or [{"code": "x"}], object()))
    monkeypatch.setattr(cli, "_interactive_search", lambda *_a, **_k: next(actions))
    monkeypatch.setattr(cli, "display_success", lambda *_: None)
    assert cli.run_interactive() == 0
    assert loaded == [Path("first"), Path("second")]


def test_run_interactive_unrecognized_search_action_exits_source_loop(monkeypatch):
    answers = iter(["3", "q"])
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "_choose_source", lambda **_k: Path("project"))
    monkeypatch.setattr(cli, "_load_source", lambda *_: ([{"code": "x"}], object()))
    monkeypatch.setattr(cli, "_interactive_search", lambda *_a, **_k: "unexpected")
    monkeypatch.setattr(cli, "display_success", lambda *_: None)
    assert cli.run_interactive() == 0


def test_main_dispatches_setup_command(monkeypatch):
    monkeypatch.setattr(cli.sys, "argv", ["jct", "setup"])
    monkeypatch.setattr(cli, "run_setup", lambda args: 17)
    assert cli.main() == 17


def test_main_dispatches_search_command(monkeypatch):
    monkeypatch.setattr(cli.sys, "argv", ["jct", "search", "find code"])
    monkeypatch.setattr(cli, "run_search", lambda args: 19)
    assert cli.main() == 19


def test_main_prints_help_when_parser_returns_no_command(monkeypatch):
    class _ParserWithoutCommand:
        def parse_args(self):
            return SimpleNamespace(command=None)
        def print_help(self):
            self.printed = True
    parser = _ParserWithoutCommand()
    monkeypatch.setattr(cli.sys, "argv", ["jct", "--placeholder"])
    monkeypatch.setattr(cli, "build_parser", lambda: parser)
    assert cli.main() == 0
    assert parser.printed
