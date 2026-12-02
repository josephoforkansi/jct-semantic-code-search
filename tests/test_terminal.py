"""Tests for terminal rendering and clipboard fallback behavior."""
import sys

import pytest
from rich.console import Console

from jct import terminal


def _capture_console(monkeypatch):
    from io import StringIO
    output = StringIO()
    monkeypatch.setattr(terminal, "console", Console(file=output, force_terminal=False, color_system=None))
    return output


def test_clipboard_returns_false_when_all_commands_missing(monkeypatch):
    monkeypatch.setattr(terminal.sys, "platform", "linux")
    monkeypatch.setattr(terminal.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError()))
    assert terminal._copy_to_clipboard("hello") is False


def test_clipboard_returns_true_on_success(monkeypatch):
    class Result:
        returncode = 0
    monkeypatch.setattr(terminal.sys, "platform", "win32")
    monkeypatch.setattr(terminal.subprocess, "run", lambda *a, **k: Result())
    assert terminal._copy_to_clipboard("hello") is True


def test_clipboard_continues_after_nonzero_command(monkeypatch):
    class Result:
        def __init__(self, code): self.returncode = code
    monkeypatch.setattr(terminal.sys, "platform", "linux")
    results = iter([Result(1), Result(0)])
    calls = []
    monkeypatch.setattr(terminal.subprocess, "run", lambda *a, **k: calls.append(a[0]) or next(results))
    assert terminal._copy_to_clipboard("hello") is True
    assert len(calls) == 2


def test_display_code_ignores_empty_code(monkeypatch):
    output = _capture_console(monkeypatch)
    terminal.display_code("   ", interactive_copy=False)
    assert output.getvalue() == ""


def test_display_code_does_not_prompt_when_noninteractive(monkeypatch):
    output = _capture_console(monkeypatch)
    monkeypatch.setattr("builtins.input", lambda *a: pytest.fail("must not prompt"))
    terminal.display_code("x = 1", interactive_copy=False)
    assert "x = 1" in output.getvalue()


def test_display_markdown_handles_empty_answer(monkeypatch):
    output = _capture_console(monkeypatch)
    terminal.display_markdown_with_code("  ", interactive_copy=False)
    assert "response was empty" in output.getvalue()


def test_display_markdown_renders_prose_and_code(monkeypatch):
    output = _capture_console(monkeypatch)
    terminal.display_markdown_with_code("Intro\n\n```python\nx = 1\n```\n\nDone", interactive_copy=False)
    rendered = output.getvalue()
    assert "Intro" in rendered and "x = 1" in rendered and "Done" in rendered


def test_display_reformulated_queries_handles_empty(monkeypatch):
    output = _capture_console(monkeypatch)
    terminal.display_reformulated_queries([])
    assert "No alternative queries" in output.getvalue()


def test_display_reformulated_queries_cycles_color_palette(monkeypatch):
    output = _capture_console(monkeypatch)
    terminal.display_reformulated_queries([f"query {i}" for i in range(7)])
    assert "query 6" in output.getvalue()


def test_display_results_table_handles_empty(monkeypatch):
    output = _capture_console(monkeypatch)
    terminal.display_results_table([])
    assert "No results to display" in output.getvalue()


def test_display_results_table_formats_missing_fields(monkeypatch):
    output = _capture_console(monkeypatch)
    terminal.display_results_table([{}])
    rendered = output.getvalue()
    assert "<unnamed>" in rendered and "<unknown>" in rendered


def test_display_result_details_includes_docstring_and_code(monkeypatch):
    output = _capture_console(monkeypatch)
    code_calls = []
    monkeypatch.setattr(terminal, "display_code", lambda code, **kwargs: code_calls.append(code))
    terminal.display_result_details({"name": "read", "score": 0.8, "docstring": "Reads files", "code": "return 1"}, 2)
    rendered = output.getvalue()
    assert "RESULT #2 DETAILS" in rendered
    assert "Reads files" in rendered
    assert code_calls == ["return 1"]


def test_display_no_results_includes_threshold(monkeypatch):
    output = _capture_console(monkeypatch)
    terminal.display_no_results("find parser", 0.65)
    assert "0.650" in output.getvalue()


def test_display_help_mentions_unverified_fallback(monkeypatch):
    output = _capture_console(monkeypatch)
    terminal.display_help()
    assert "not retrieved code" in output.getvalue()


def test_display_original_and_alternatives_delegates(monkeypatch):
    calls = []
    monkeypatch.setattr(terminal, "display_original_query", lambda query: calls.append(("original", query)))
    monkeypatch.setattr(terminal, "display_reformulated_queries", lambda items: calls.append(("alternatives", items)))
    terminal.display_original_and_alternatives("original", ["one"])
    assert calls == [("original", "original"), ("alternatives", ["one"])]
