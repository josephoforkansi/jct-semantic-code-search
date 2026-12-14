"""Behavioral tests for the PySide6 desktop interface.

The tests use Qt's offscreen platform so they can run in CI without a display.
Asynchronous workers are replaced with an inline test worker where deterministic
completion is more useful than timing-dependent thread assertions.
"""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from jct import desktop


@pytest.fixture(scope="module")
def app():
    instance = QApplication.instance() or QApplication([])
    yield instance


@pytest.fixture
def window(app, monkeypatch):
    # Avoid making a real HTTP request during window construction.
    monkeypatch.setattr(desktop.urllib.request, "urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(desktop.urllib.error.URLError("offline")))
    instance = desktop.JCTWindow()
    yield instance
    instance.close()


class _Signal:
    def __init__(self):
        self.callback = None

    def connect(self, callback):
        self.callback = callback

    def emit(self, value):
        if self.callback:
            self.callback(value)


class _InlineWorker:
    def __init__(self, fn):
        self.fn = fn
        self.signals = SimpleNamespace(finished=_Signal(), failed=_Signal())

    def run(self):
        try:
            self.signals.finished.emit(self.fn())
        except Exception as exc:
            self.signals.failed.emit(f"{type(exc).__name__}: {exc}")


class _InlinePool:
    def start(self, worker):
        worker.run()


def test_worker_emits_success_and_failure():
    good, bad = [], []
    worker = desktop.Worker(lambda: 42)
    worker.signals.finished.connect(good.append)
    worker.signals.failed.connect(bad.append)
    worker.run()
    assert good == [42]
    assert bad == []

    worker = desktop.Worker(lambda: (_ for _ in ()).throw(ValueError("broken")))
    worker.signals.failed.connect(bad.append)
    worker.run()
    assert bad == ["ValueError: broken"]


def test_ansi_to_html_escapes_text_and_converts_foreground_background():
    rendered = desktop.ansi_to_html(
        "safe <text>\x1b[38;2;1;2;3mgreen\x1b[48;2;4;5;6mblock\x1b[0m end"
    )
    assert "&lt;text&gt;" in rendered
    assert "#010203" in rendered
    assert "#040506" in rendered
    assert "block" in rendered and "end" in rendered


def test_splash_loads_frames_and_advances(monkeypatch, app):
    splash = desktop.CobraSplash()
    splash.frames = ["frame-one", "frame-two"]
    splash.advance()
    first = splash.frame.text()
    splash.advance()
    second = splash.frame.text()
    assert first == desktop.ansi_to_html("frame-one")
    assert second == desktop.ansi_to_html("frame-two")
    assert splash.index == 2
    splash.finish()


def test_splash_finish_stops_timer_and_emits_done(app):
    splash = desktop.CobraSplash()
    emitted = []
    splash.done.connect(lambda: emitted.append(True))
    splash.timer.start(1000)
    splash.finish()
    assert not splash.timer.isActive()
    assert emitted == [True]


def test_splash_start_uses_fallback_when_no_frames(monkeypatch, app):
    splash = desktop.CobraSplash()
    splash.frames = []
    calls = []
    monkeypatch.setattr(splash, "show", lambda: calls.append("show"))
    monkeypatch.setattr(desktop.QTimer, "singleShot", lambda delay, fn: calls.append((delay, fn)))
    splash.start()
    assert calls[0] == "show"
    assert splash.timer.isActive()
    assert calls[1][0] == 10000
    splash.timer.stop()


def test_splash_advance_finishes_after_last_frame(monkeypatch, app):
    splash = desktop.CobraSplash()
    splash.frames = []
    calls = []
    monkeypatch.setattr(splash, "finish", lambda: calls.append("finish"))
    splash.advance()
    assert calls == ["finish"]


def test_window_builds_workspace_and_starts_monitor(window):
    assert window.windowTitle() == "JCT — Python Code Intelligence"
    assert window.source_path is None
    assert window.chunks == []
    assert window.monitor.isActive()


def test_add_activity_keeps_only_seven_entries(window):
    for number in range(10):
        window.add_activity(f"event-{number}")
    assert len(window.activity) == 7
    assert "event-9" in window.activity[0]
    assert "event-2" not in " ".join(window.activity)


def test_clear_layout_deletes_widgets(app):
    from PySide6.QtWidgets import QVBoxLayout, QWidget, QLabel
    host = QWidget()
    layout = QVBoxLayout(host)
    layout.addWidget(QLabel("one"))
    layout.addWidget(QLabel("two"))
    desktop.JCTWindow._clear_layout(layout)
    assert layout.count() == 0


def test_refresh_system_updates_metrics_and_online_status(window, monkeypatch):
    fake_psutil = SimpleNamespace(
        cpu_percent=lambda interval=None: 37.8,
        virtual_memory=lambda: SimpleNamespace(used=2 * 1024**3, total=8 * 1024**3, percent=25),
    )
    monkeypatch.setitem(__import__("sys").modules, "psutil", fake_psutil)
    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): return False
    monkeypatch.setattr(desktop.urllib.request, "urlopen", lambda *a, **k: Response())
    window.refresh_system()
    assert "38%" in window.cpu_label.text()
    assert window.cpu_bar.value() == 38
    assert window.mem_bar.value() == 25
    assert "Online" in window.ollama_label.text()


def test_refresh_system_marks_ollama_offline(window, monkeypatch):
    monkeypatch.setattr(desktop.urllib.request, "urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(TimeoutError()))
    window.refresh_system()
    assert "offline" in window.ollama_label.text().lower()


def test_choose_project_sets_selected_path(window, monkeypatch, tmp_path):
    selected = tmp_path / "sample-project"
    selected.mkdir()
    monkeypatch.setattr(desktop.QFileDialog, "getExistingDirectory", lambda *a: str(selected))
    monkeypatch.setattr(window, "set_source", lambda path: setattr(window, "source_path", path))
    window.choose_project()
    assert window.source_path == selected


def test_choose_project_cancel_does_nothing(window, monkeypatch):
    monkeypatch.setattr(desktop.QFileDialog, "getExistingDirectory", lambda *a: "")
    window.choose_project()
    assert window.source_path is None


def test_choose_zip_sets_selected_path(window, monkeypatch, tmp_path):
    archive = tmp_path / "sample.zip"
    archive.write_bytes(b"zip")
    monkeypatch.setattr(desktop.QFileDialog, "getOpenFileName", lambda *a: (str(archive), "ZIP"))
    monkeypatch.setattr(window, "set_source", lambda path: setattr(window, "source_path", path))
    window.choose_zip()
    assert window.source_path == archive


def test_choose_zip_cancel_does_nothing(window, monkeypatch):
    monkeypatch.setattr(desktop.QFileDialog, "getOpenFileName", lambda *a: ("", ""))
    window.choose_zip()
    assert window.source_path is None


def test_set_source_updates_labels_and_starts_indexing(window, monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(window, "index_current", lambda: calls.append("index"))
    monkeypatch.setattr(window, "add_activity", lambda message: calls.append(message))
    source = tmp_path / "project"
    source.mkdir()
    window.set_source(source)
    assert window.source_path == source
    assert window.project_label.text() == "project"
    assert "project" in window.footer_project.text()
    assert calls[0] == "Source selected: project"
    assert calls[1] == "index"


def test_index_current_prompts_for_source_when_missing(window, monkeypatch):
    calls = []
    monkeypatch.setattr(window, "choose_project", lambda: calls.append("choose"))
    window.index_current()
    assert calls == ["choose"]


def test_index_current_returns_if_source_selection_cancelled(window, monkeypatch):
    monkeypatch.setattr(window, "choose_project", lambda: None)
    window.index_current()
    assert window.source_path is None


def test_index_current_indexes_folder_and_reports_payload(window, monkeypatch, tmp_path):
    source = tmp_path / "project"
    source.mkdir()
    window.source_path = source
    window.pool = _InlinePool()
    monkeypatch.setattr(desktop, "Worker", _InlineWorker)
    monkeypatch.setattr(desktop, "index_folder", lambda path: ([{"name": "f"}], [[0.1]]))
    monkeypatch.setattr(window, "add_activity", lambda message: None)
    window.index_current()
    assert len(window.chunks) == 1
    assert "1 chunks ready" in window.footer_index.text()


def test_index_current_indexes_zip(window, monkeypatch, tmp_path):
    archive = tmp_path / "project.zip"
    archive.write_bytes(b"zip")
    window.source_path = archive
    window.pool = _InlinePool()
    monkeypatch.setattr(desktop, "Worker", _InlineWorker)
    monkeypatch.setattr(desktop, "index_zip", lambda path: ([{"name": "z"}], [[0.2]]))
    monkeypatch.setattr(window, "add_activity", lambda message: None)
    window.index_current()
    assert window.chunks[0]["name"] == "z"


def test_index_finished_empty_shows_information(window, monkeypatch):
    messages = []
    monkeypatch.setattr(window, "show_info", messages.append)
    monkeypatch.setattr(window, "add_activity", lambda message: None)
    window.index_finished(([], None, ""))
    assert messages == ["No Python code chunks were found in this source."]


def test_index_finished_nonempty_updates_state(window, monkeypatch):
    monkeypatch.setattr(window, "add_activity", lambda message: None)
    chunks = [{"name": "f"}]
    window.index_finished((chunks, "embeddings", "log"))
    assert window.chunks == chunks
    assert window.embeddings == "embeddings"
    assert "1 CODE CHUNKS" in window.results_title.text()


def test_focus_search_focuses_and_selects_all(window):
    window.show()
    window.query.setText("find a file")
    window.focus_search()
    app = QApplication.instance()
    app.processEvents()
    assert window.focusWidget() == window.query
    assert window.query.selectedText() == "find a file"


def test_run_search_rejects_empty_query(window, monkeypatch):
    window.query.setText("  ")
    monkeypatch.setattr(window.query, "setFocus", lambda: None)
    window.run_search()
    assert window.recent == []


def test_run_search_requires_indexed_chunks(window, monkeypatch):
    messages = []
    monkeypatch.setattr(window, "show_info", messages.append)
    window.query.setText("find a file")
    window.run_search()
    assert messages == ["Choose and index a Python project or ZIP archive before searching."]


def test_run_search_executes_and_stores_recent_queries(window, monkeypatch):
    window.query.setText("  find a file  ")
    window.chunks = [{"name": "read"}]
    window.embeddings = [[0.1]]
    window.pool = _InlinePool()
    monkeypatch.setattr(desktop, "Worker", _InlineWorker)
    monkeypatch.setattr(desktop, "search", lambda *a, **k: [{"name": "read", "score": .9, "file": "a.py", "start_line": 2, "text": "open()"}])
    monkeypatch.setattr(window, "add_activity", lambda message: None)
    window.run_search()
    assert window.recent == ["find a file"]
    assert "1 MATCHES" in window.results_title.text()


def test_search_finished_empty_results(window):
    window.search_finished([])
    assert "0 MATCHES" in window.results_title.text()
    assert window.results.count() == 1


def test_search_finished_populates_ranked_result_cards(window):
    window.search_finished([
        {"name": "read", "score": .91, "file": "a.py", "start_line": 3, "text": "open(path)"},
        {"type": "function", "score": .62, "file": "b.py", "text": "read_text()"},
    ])
    assert window.results.count() == 2
    assert "2 MATCHES" in window.results_title.text()


def test_ai_fallback_requires_query(window, monkeypatch):
    messages = []
    monkeypatch.setattr(window, "show_info", messages.append)
    monkeypatch.setattr(window.query, "setFocus", lambda: None)
    window.query.clear()
    window.ai_fallback()
    assert messages == ["Enter a question in the search field first."]


def test_ai_fallback_runs_generation(window, monkeypatch):
    window.query.setText("write a safe file reader")
    window.pool = _InlinePool()
    monkeypatch.setattr(desktop, "Worker", _InlineWorker)
    import jct.llm_runtime
    monkeypatch.setattr(jct.llm_runtime, "generate_fallback", lambda query: "suggested code")
    monkeypatch.setattr(window, "add_activity", lambda message: None)
    window.ai_fallback()
    assert "AI-GENERATED" in window.results_title.text()
    assert window.results.count() == 1


def test_show_ai_result_displays_unverified_answer(window, monkeypatch):
    monkeypatch.setattr(window, "add_activity", lambda message: None)
    window.show_ai_result("print('hello')")
    assert "UNVERIFIED" in window.results_title.text()
    assert window.results.count() == 1


def test_refresh_recent_rebuilds_buttons(window):
    window.recent = ["first query", "second query"]
    window.refresh_recent()
    assert window.recent_box.count() == 2


@pytest.mark.parametrize("target", ["projects", "ai", "system", "settings", "search", "unknown"])
def test_navigate_routes_to_expected_action(window, monkeypatch, target):
    calls = []
    monkeypatch.setattr(window, "choose_project", lambda: calls.append("projects"))
    monkeypatch.setattr(window, "ai_fallback", lambda: calls.append("ai"))
    monkeypatch.setattr(window, "refresh_system", lambda: calls.append("system"))
    monkeypatch.setattr(window, "add_activity", lambda message: calls.append("activity"))
    monkeypatch.setattr(window, "focus_search", lambda: calls.append("search"))
    monkeypatch.setattr(desktop.QMessageBox, "information", lambda *a: calls.append("settings"))
    window.navigate(target)
    expected = {
        "projects": ["projects"], "ai": ["ai"],
        "system": ["system", "activity"], "settings": ["settings"],
        "search": ["search"], "unknown": ["search"],
    }
    assert calls == expected[target]


def test_show_error_and_info_use_message_boxes(window, monkeypatch):
    calls = []

    class FakeDialog:
        class Icon:
            Critical = "critical"
            Information = "information"

        def __init__(self, parent):
            calls.append(("created", parent))

        def setWindowTitle(self, title):
            calls.append(("title", title))

        def setIcon(self, icon):
            calls.append(("icon", icon))

        def setText(self, message):
            calls.append(("text", message))

        def setStyleSheet(self, stylesheet):
            calls.append(("stylesheet", stylesheet))

        def exec(self):
            calls.append(("exec",))

    monkeypatch.setattr(desktop, "QMessageBox", FakeDialog)
    monkeypatch.setattr(
        window, "add_activity",
        lambda message: calls.append(("activity", message))
    )

    window.show_error("failure")
    window.show_info("notice")

    assert ("text", "failure") in calls
    assert ("text", "notice") in calls
    assert calls.count(("exec",)) == 2
    assert ("activity", "Operation failed") in calls


def test_main_starts_splash_and_opens_window(monkeypatch):
    calls = []

    class FakeApp:
        def __init__(self, args): calls.append("app")
        def setApplicationName(self, name): calls.append("name")
        def setStyle(self, style): calls.append("style")
        def exec(self): return 17

    class FakeSignal:
        def connect(self, fn): self.fn = fn

    splashes = []
    class FakeSplash:
        def __init__(self):
            self.done = FakeSignal()
            splashes.append(self)
        def start(self): calls.append("splash-start")

    class FakeWindow:
        def show(self): calls.append("show")
        def raise_(self): calls.append("raise")
        def activateWindow(self): calls.append("activate")

    monkeypatch.setattr(desktop, "QApplication", FakeApp)
    monkeypatch.setattr(desktop, "CobraSplash", FakeSplash)
    monkeypatch.setattr(desktop, "JCTWindow", FakeWindow)
    assert desktop.main() == 17
    # Exercise the actual callback registered by main.
    assert "splash-start" in calls
    splashes[0].done.fn()
    assert calls[-3:] == ["show", "raise", "activate"]


def test_ansi_to_html_handles_empty_segments_and_empty_tail():
    rendered = desktop.ansi_to_html("\x1b[38;2;10;20;30mgreen\x1b[0m")
    assert "#0a141e" in rendered
    assert "green" in rendered


@pytest.mark.parametrize("error", [OSError("missing asset"), desktop.json.JSONDecodeError("bad", "x", 0)])
def test_splash_handles_unreadable_or_invalid_frame_asset(monkeypatch, app, error):
    monkeypatch.setattr(desktop.gzip, "open", lambda *a, **k: (_ for _ in ()).throw(error))
    splash = desktop.CobraSplash()
    assert splash.frames == []
    splash.finish()


def test_splash_start_with_frames_does_not_schedule_fallback(monkeypatch, app):
    splash = desktop.CobraSplash()
    splash.frames = ["frame"]
    calls = []
    monkeypatch.setattr(splash, "show", lambda: calls.append("show"))
    monkeypatch.setattr(desktop.QTimer, "singleShot", lambda *a: calls.append("single-shot"))
    splash.start()
    assert calls == ["show"]
    splash.timer.stop()


def test_center_uses_text_fallback_when_hero_asset_is_missing(window, monkeypatch):
    class MissingPixmap:
        def __init__(self, *_args):
            pass

        def isNull(self):
            return True

    monkeypatch.setattr(desktop, "QPixmap", MissingPixmap)

    center = window._center()

    assert center is not None
    assert window.hero_image.text() == "JCT / PYTHON"


def test_clear_layout_handles_non_widget_items(app):
    from PySide6.QtWidgets import QVBoxLayout, QWidget, QLabel
    host = QWidget()
    layout = QVBoxLayout(host)
    layout.addWidget(QLabel("one"))
    layout.addStretch(1)
    desktop.JCTWindow._clear_layout(layout)
    assert layout.count() == 0


def test_refresh_system_handles_missing_psutil(window, monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "psutil", None)
    monkeypatch.setattr(
        desktop.urllib.request,
        "urlopen",
        lambda *a, **k: (_ for _ in ()).throw(desktop.urllib.error.URLError("offline")),
    )
    window.refresh_system()
    assert "Monitoring package unavailable" in window.cpu_label.text()
    assert "Monitoring package unavailable" in window.mem_label.text()


def test_index_current_uses_source_selected_by_prompt(window, monkeypatch, tmp_path):
    source = tmp_path / "selected-project"
    source.mkdir()
    monkeypatch.setattr(window, "choose_project", lambda: setattr(window, "source_path", source))
    monkeypatch.setattr(window, "add_activity", lambda _message: None)
    monkeypatch.setattr(desktop, "Worker", _InlineWorker)
    window.pool = _InlinePool()
    monkeypatch.setattr(desktop, "index_folder", lambda _path: ([{"name": "selected"}], [[0.1]]))
    window.index_current()
    assert window.chunks == [{"name": "selected"}]
