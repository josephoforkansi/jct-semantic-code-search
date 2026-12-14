"""Tests for JCT's top-level interactive and command dispatch."""
from argparse import Namespace

from jct import cli


def test_run_interactive_quits_cleanly(monkeypatch):
    messages = []
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "display_success", messages.append)
    monkeypatch.setattr("builtins.input", lambda prompt="": "q")
    assert cli.run_interactive() == 0
    assert messages == ["Goodbye!"]


def test_run_interactive_help_then_quit(monkeypatch):
    calls = []
    answers = iter(["4", "q"])
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "display_help", lambda: calls.append("help"))
    monkeypatch.setattr(cli, "display_success", lambda message: None)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert cli.run_interactive() == 0
    assert calls == ["help"]


def test_run_interactive_settings_then_quit(monkeypatch):
    warnings = []
    answers = iter(["5", "q"])
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    monkeypatch.setattr(cli, "display_success", lambda message: None)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert cli.run_interactive() == 0
    assert len(warnings) == 1 and "default top 5" in warnings[0]


def test_run_interactive_invalid_choice_reprompts(monkeypatch):
    errors = []
    answers = iter(["x", "q"])
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "display_error", errors.append)
    monkeypatch.setattr(cli, "display_success", lambda message: None)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert cli.run_interactive() == 0
    assert errors and "Please enter" in errors[0]


def test_run_interactive_skips_source_when_selection_cancelled(monkeypatch):
    answers = iter(["1", "q"])
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "_choose_source", lambda **kwargs: None)
    monkeypatch.setattr(cli, "display_success", lambda message: None)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert cli.run_interactive() == 0


def test_main_without_arguments_runs_interactive(monkeypatch):
    monkeypatch.setattr(cli.sys, "argv", ["jct"])
    monkeypatch.setattr(cli, "run_interactive", lambda: 7)
    assert cli.main() == 7


def test_main_dispatches_setup(monkeypatch):
    monkeypatch.setattr(cli.sys, "argv", ["jct", "setup", "--path", "."])
    monkeypatch.setattr(cli, "run_setup", lambda args: 3)
    assert cli.main() == 3


def test_main_dispatches_search(monkeypatch):
    monkeypatch.setattr(cli.sys, "argv", ["jct", "search", "find parser"])
    monkeypatch.setattr(cli, "run_search", lambda args: 4)
    assert cli.main() == 4


def test_main_prints_help_for_no_subcommand(monkeypatch, capsys):
    monkeypatch.setattr(cli.sys, "argv", ["jct", "--help"])
    # argparse handles --help by raising SystemExit(0).
    try:
        cli.main()
    except SystemExit as exc:
        assert exc.code == 0


def test_main_prints_parser_help_for_empty_subcommand(monkeypatch, capsys):
    monkeypatch.setattr(cli.sys, "argv", ["jct"])
    monkeypatch.setattr(cli, "run_interactive", lambda: 0)
    assert cli.main() == 0


def test_run_fallback_skips_runtime_when_disabled(monkeypatch):
    warnings = []
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli.run_fallback("query", no_llm=True) == 1
    assert warnings and "disabled" in warnings[0]


def test_run_fallback_handles_missing_runtime_import(monkeypatch):
    import builtins
    original_import = builtins.__import__
    def blocked(name, *args, **kwargs):
        if name == "jct.llm_runtime":
            raise ImportError("runtime missing")
        return original_import(name, *args, **kwargs)
    warnings = []
    monkeypatch.setattr(builtins, "__import__", blocked)
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli.run_fallback("query") == 1
    assert "unavailable" in warnings[0]


def test_run_fallback_handles_generation_error(monkeypatch):
    from jct import llm_runtime
    warnings = []
    monkeypatch.setattr(llm_runtime, "generate_fallback", lambda query: (_ for _ in ()).throw(RuntimeError("offline")))
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    assert cli.run_fallback("query") == 1
    assert "offline" in warnings[0]


def test_load_source_warns_when_indexed_project_has_no_chunks(monkeypatch, tmp_path):
    class Progress:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def add_task(self, *args, **kwargs): return 1
        def update(self, *args, **kwargs): pass
    warnings = []
    monkeypatch.setattr(cli, "display_search_progress", lambda *a, **k: Progress())
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: ([], None))
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    chunks, embeddings = cli._load_source(tmp_path)
    assert chunks == [] and embeddings is None
    assert warnings


def test_run_search_returns_failure_when_no_results_and_llm_disabled(monkeypatch, tmp_path):
    args = Namespace(query="find parser", path=str(tmp_path), json=False, top_k=5,
                     min_score=0.5, no_cache=False, no_llm=True,
                     no_query_expansion=False, no_typo_correction=False,
                     no_query_reformulation=True)
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: ([{"code": "x"}], object()))
    monkeypatch.setattr(cli, "search", lambda *a, **k: [])
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False)
    monkeypatch.setattr(cli.sys.stdout, "isatty", lambda: False)
    warnings = []
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    monkeypatch.setattr(cli, "display_source_info", lambda *a: None)
    monkeypatch.setattr(cli, "display_no_results", lambda *a: None)
    assert cli.run_search(args) == 1
    assert any("disabled" in message for message in warnings)


def test_run_search_json_mode_writes_empty_response_after_search_error(monkeypatch, tmp_path):
    args = Namespace(query="find parser", path=str(tmp_path), json=True, top_k=5,
                     min_score=0.5, no_cache=False, no_llm=True,
                     no_query_expansion=False, no_typo_correction=False,
                     no_query_reformulation=True)
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: ([{"code": "x"}], object()))
    monkeypatch.setattr(cli, "search", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("search broke")))
    monkeypatch.setattr(cli, "write_json_response", lambda **kwargs: setattr(test_run_search_json_mode_writes_empty_response_after_search_error, "payload", kwargs))
    assert cli.run_search(args) == 1
    assert test_run_search_json_mode_writes_empty_response_after_search_error.payload["results"] == []


def test_run_interactive_folder_source_then_empty_index_returns_to_menu(monkeypatch, tmp_path):
    answers = iter(["1", "q"])
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "_choose_source", lambda **kwargs: tmp_path)
    monkeypatch.setattr(cli, "_load_source", lambda path: ([], None))
    monkeypatch.setattr(cli, "display_success", lambda message: None)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert cli.run_interactive() == 0


def test_run_interactive_search_action_repeats_search(monkeypatch, tmp_path):
    answers = iter(["1", "q"])
    calls = []
    actions = iter(["search", "quit"])
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "_choose_source", lambda **kwargs: tmp_path)
    monkeypatch.setattr(cli, "_load_source", lambda path: ([{"code": "x"}], object()))
    monkeypatch.setattr(cli, "_interactive_search", lambda *a: calls.append(True) or next(actions))
    monkeypatch.setattr(cli, "display_success", lambda message: None)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert cli.run_interactive() == 0
    assert calls == [True, True]


def test_run_interactive_opens_live_monitor_then_quits(monkeypatch):
    calls = []
    answers = iter(["6", "q"])
    monkeypatch.setattr(cli, "display_banner", lambda: None)
    monkeypatch.setattr(cli, "display_main_menu", lambda: None)
    monkeypatch.setattr(cli, "display_live_system_status", lambda: calls.append("live"))
    monkeypatch.setattr(cli, "display_success", lambda message: None)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert cli.run_interactive() == 0
    assert calls == ["live"]
