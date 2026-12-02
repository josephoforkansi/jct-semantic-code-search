"""Tests for the standalone demo entry point."""
from argparse import Namespace
from pathlib import Path

from jct import demo


def test_demo_main_returns_when_index_is_empty(monkeypatch):
    monkeypatch.setattr(demo.argparse.ArgumentParser, "parse_args", lambda self: Namespace(source="project", min_score=0.5, no_cache=False))
    monkeypatch.setattr(demo, "index_folder", lambda *a, **k: ([], []))
    assert demo.main() is None


def test_demo_main_selects_zip_and_exits_on_quit(monkeypatch, tmp_path):
    archive = tmp_path / "project.zip"
    archive.touch()
    calls = []
    monkeypatch.setattr(demo.argparse.ArgumentParser, "parse_args", lambda self: Namespace(source=str(archive), min_score=0.4, no_cache=True))
    monkeypatch.setattr(demo, "index_zip", lambda *a, **k: ([{"name": "f"}], object()))
    monkeypatch.setattr(demo, "index_folder", lambda *a, **k: calls.append("folder"))
    monkeypatch.setattr("builtins.input", lambda prompt="": "quit")
    demo.main()
    assert calls == []


def test_demo_main_reprompts_after_empty_query(monkeypatch, tmp_path):
    source = tmp_path / "project"
    source.mkdir()
    monkeypatch.setattr(demo.argparse.ArgumentParser, "parse_args", lambda self: Namespace(source=str(source), min_score=0.5, no_cache=False))
    monkeypatch.setattr(demo, "index_folder", lambda *a, **k: ([{"name": "f"}], object()))
    answers = iter(["", "q"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    demo.main()


def test_demo_main_reports_no_results_and_continues(monkeypatch, tmp_path):
    source = tmp_path / "project"
    source.mkdir()
    monkeypatch.setattr(demo.argparse.ArgumentParser, "parse_args", lambda self: Namespace(source=str(source), min_score=0.5, no_cache=False))
    monkeypatch.setattr(demo, "index_folder", lambda *a, **k: ([{"name": "f"}], object()))
    monkeypatch.setattr(demo, "search", lambda *a, **k: [])
    answers = iter(["find parser", "q"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    demo.main()


def test_demo_main_saves_successful_search_results(monkeypatch, tmp_path):
    source = tmp_path / "project"
    source.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(demo.argparse.ArgumentParser, "parse_args", lambda self: Namespace(source=str(source), min_score=0.5, no_cache=False))
    monkeypatch.setattr(demo, "index_folder", lambda *a, **k: ([{"name": "f"}], object()))
    monkeypatch.setattr(demo, "search", lambda *a, **k: [{"score": 0.9, "file": "main.py", "start_line": 1, "type": "function", "name": "f", "code": "return 1", "docstring": "example"}])
    answers = iter(["find f", "q"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    demo.main()
    saved = list(tmp_path.glob("results_*.txt"))
    assert len(saved) == 1
    assert "Query: find f" in saved[0].read_text(encoding="utf-8")
