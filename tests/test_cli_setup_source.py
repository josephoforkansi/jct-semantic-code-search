"""Tests for CLI project setup and interactive source selection."""

from pathlib import Path

import pytest

from jct import cli


def test_run_setup_rejects_missing_path(tmp_path, monkeypatch):
    missing = tmp_path / "missing"
    monkeypatch.setattr(cli, "display_error", lambda message: None)

    assert cli.run_setup(type("Args", (), {"path": str(missing)})()) == 2


def test_run_setup_rejects_file_path(tmp_path, monkeypatch):
    source = tmp_path / "file.py"
    source.write_text("print('hello')", encoding="utf-8")
    monkeypatch.setattr(cli, "display_error", lambda message: None)

    assert cli.run_setup(type("Args", (), {"path": str(source)})()) == 2


def test_run_setup_reports_indexing_exception(tmp_path, monkeypatch):
    errors = []
    monkeypatch.setattr(cli, "display_error", errors.append)

    def fail_index(*args, **kwargs):
        raise RuntimeError("indexing failed")

    monkeypatch.setattr(cli, "index_folder", fail_index)

    assert cli.run_setup(type("Args", (), {"path": str(tmp_path)})()) == 1
    assert any("indexing failed" in message for message in errors)


def test_run_setup_rejects_empty_project(tmp_path, monkeypatch):
    warnings = []
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    monkeypatch.setattr(cli, "index_folder", lambda *a, **k: ([], None))

    assert cli.run_setup(type("Args", (), {"path": str(tmp_path)})()) == 1
    assert warnings


def test_run_setup_indexes_project_and_returns_success(tmp_path, monkeypatch):
    calls = []
    successes = []
    monkeypatch.setattr(
        cli,
        "index_folder",
        lambda path, **kwargs: calls.append((path, kwargs)) or ([{"code": "pass"}], object()),
    )
    monkeypatch.setattr(cli, "display_success", successes.append)

    args = type("Args", (), {"path": str(tmp_path), "no_cache": True})()
    assert cli.run_setup(args) == 0
    assert calls == [(str(tmp_path), {"use_cache": False})]
    assert successes


def test_choose_source_returns_current_directory_for_option_one(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _prompt="": "1")

    assert cli._choose_source() == Path.cwd()


def test_choose_source_returns_none_when_user_goes_back(monkeypatch):
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _prompt="": "b")

    assert cli._choose_source() is None


def test_choose_source_accepts_valid_directory_path(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    answers = iter(["2", str(tmp_path)])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))

    assert cli._choose_source() == tmp_path


def test_choose_source_retries_after_invalid_directory(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    warnings = []
    errors = []
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    monkeypatch.setattr(cli, "display_error", errors.append)
    answers = iter(["2", "", "2", str(tmp_path)])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))

    assert cli._choose_source() == tmp_path
    assert warnings


def test_choose_source_accepts_valid_zip_and_rejects_wrong_kind(
    monkeypatch, tmp_path
):
    archive = tmp_path / "project.zip"
    archive.write_bytes(b"not-analyzed-here")
    monkeypatch.setattr(cli, "display_source_menu", lambda: None)
    warnings = []
    monkeypatch.setattr(cli, "display_warning", warnings.append)
    answers = iter(["1", "3", str(archive)])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))

    assert cli._choose_source(required_kind="zip") == archive
    assert warnings
