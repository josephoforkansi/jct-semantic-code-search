"""Additional tests for terminal startup, system metrics, and live monitoring."""
import io
import json
import sys
from types import SimpleNamespace

import pytest
from rich.console import Console

from jct import terminal


def test_set_command_center_background_emits_osc_when_tty(monkeypatch):
    output = io.StringIO()
    output.isatty = lambda: True
    monkeypatch.setattr(terminal, "console", SimpleNamespace(is_terminal=True))
    monkeypatch.setattr(terminal.sys, "stdout", output)
    terminal._set_command_center_background()
    assert "\x1b]11;#05111a\x07" in output.getvalue()


def test_set_command_center_background_skips_non_tty(monkeypatch):
    output = io.StringIO()
    output.isatty = lambda: False
    monkeypatch.setattr(terminal, "console", SimpleNamespace(is_terminal=True))
    monkeypatch.setattr(terminal.sys, "stdout", output)
    terminal._set_command_center_background()
    assert output.getvalue() == ""


@pytest.mark.parametrize("payload,expected", [
    ("not-json", False),
    ("[]", False),
])
def test_cobra_startup_rejects_invalid_or_empty_frames(monkeypatch, tmp_path, payload, expected):
    asset = tmp_path / "cobra_startup_frames.json.gz"
    asset.write_text("placeholder")
    monkeypatch.setattr(terminal, "console", SimpleNamespace(is_terminal=True))
    monkeypatch.setattr(terminal.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(terminal.Path, "is_file", lambda self: True)
    class Stream:
        def __enter__(self): return io.StringIO(payload)
        def __exit__(self, *args): return False
    monkeypatch.setattr(terminal.gzip, "open", lambda *a, **k: Stream())
    assert terminal._play_cobra_startup(.01) is expected


def test_cobra_startup_returns_false_when_asset_missing(monkeypatch):
    monkeypatch.setattr(terminal, "console", SimpleNamespace(is_terminal=True))
    monkeypatch.setattr(terminal.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(terminal.Path, "is_file", lambda self: False)
    assert terminal._play_cobra_startup(.01) is False


def test_cobra_startup_plays_frames_and_restores_cursor(monkeypatch):
    output = io.StringIO()
    output.isatty = lambda: True
    monkeypatch.setattr(terminal, "console", SimpleNamespace(is_terminal=True))
    monkeypatch.setattr(terminal.sys, "stdout", output)
    class Stream:
        def __enter__(self): return io.StringIO(json.dumps(["FRAME-A", "FRAME-B"]))
        def __exit__(self, *args): return False
    monkeypatch.setattr(terminal.gzip, "open", lambda *a, **k: Stream())
    monkeypatch.setattr(terminal.Path, "is_file", lambda self: True)
    ticks = iter([0.0, 0.0, 0.01, 0.02, 0.03, 0.04, 0.2, 0.2])
    monkeypatch.setattr(terminal.time, "monotonic", lambda: next(ticks, 0.2))
    monkeypatch.setattr(terminal.time, "sleep", lambda seconds: None)
    assert terminal._play_cobra_startup(.1) is True
    assert "FRAME-A" in output.getvalue()
    assert "\x1b[?25h" in output.getvalue()


def test_cobra_startup_handles_terminal_write_error(monkeypatch):
    class BrokenOutput:
        def isatty(self): return True
        def write(self, value): return len(value)
        def flush(self): raise BrokenPipeError()
    monkeypatch.setattr(terminal, "console", SimpleNamespace(is_terminal=True))
    monkeypatch.setattr(terminal, "sys", SimpleNamespace(stdout=BrokenOutput()))
    class Stream:
        def __enter__(self): return io.StringIO('["FRAME"]')
        def __exit__(self, *args): return False
    monkeypatch.setattr(terminal.gzip, "open", lambda *a, **k: Stream())
    monkeypatch.setattr(terminal.Path, "is_file", lambda self: True)
    assert terminal._play_cobra_startup(.1) is False


def test_display_banner_runs_tty_setup_and_animation(monkeypatch):
    output = io.StringIO()
    output.isatty = lambda: True
    calls = []
    class FakeConsole:
        is_terminal = True
        def print(self, *args, **kwargs): pass
    monkeypatch.setattr(terminal, "console", FakeConsole())
    monkeypatch.setattr(terminal.sys, "stdout", output)
    monkeypatch.setattr(terminal, "_set_command_center_background", lambda: calls.append("background"))
    monkeypatch.setattr(terminal, "_play_cobra_startup", lambda duration: calls.append(duration))
    terminal.display_banner()
    assert calls == ["background", 10.0]


def test_ollama_status_online_and_offline(monkeypatch):
    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): return False
    monkeypatch.setattr(terminal.urllib.request, "urlopen", lambda *a, **k: Response())
    assert terminal._ollama_is_online() is True
    monkeypatch.setattr(terminal.urllib.request, "urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(terminal.urllib.error.URLError("offline")))
    assert terminal._ollama_is_online() is False


def test_read_system_metrics_linux_success_and_cpu_delta(monkeypatch):
    monkeypatch.setattr(terminal.sys, "platform", "linux")
    samples = iter([
        "cpu  100 0 50 200 10 0 0 0\n",
        "cpu  120 0 60 220 10 0 0 0\n",
    ])
    meminfo = "MemTotal: 8388608 kB\nMemAvailable: 4194304 kB\nOther: 1 kB\n"
    def fake_open(path, *args, **kwargs):
        if str(path) == "/proc/stat":
            return io.StringIO(next(samples))
        if str(path) == "/proc/meminfo":
            return io.StringIO(meminfo)
        raise OSError(path)
    monkeypatch.setattr("builtins.open", fake_open)
    monkeypatch.setattr(terminal, "_CPU_SAMPLE", None)
    first_cpu, first_mem = terminal._read_system_metrics()
    second_cpu, second_mem = terminal._read_system_metrics()
    assert first_cpu is None
    assert first_mem["percent"] == 50.0
    assert second_cpu is not None
    assert second_mem["total_gb"] == 8.0


def test_read_system_metrics_returns_none_on_invalid_proc_files(monkeypatch):
    monkeypatch.setattr(terminal.sys, "platform", "linux")
    monkeypatch.setattr("builtins.open", lambda *a, **k: (_ for _ in ()).throw(OSError("missing")))
    assert terminal._read_system_metrics() == (None, None)


def test_read_system_metrics_windows_failure_is_safe(monkeypatch):
    import ctypes
    monkeypatch.setattr(terminal.sys, "platform", "win32")
    kernel = SimpleNamespace(GetSystemTimes=lambda *args: False)
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(kernel32=kernel), raising=False)
    assert terminal._read_system_metrics() == (None, None)


def test_metric_bar_handles_unknown_and_clamps_values():
    assert "not available" in terminal._metric_bar(None)
    # The bar fill is clamped, while the displayed measurement remains raw.
    assert "150%" in terminal._metric_bar(150)
    assert "-10%" in terminal._metric_bar(-10)


def test_live_system_panel_handles_missing_memory_and_offline_ollama():
    from rich.console import Console
    output = io.StringIO()
    snapshot = {"timestamp": "10:00:00", "ollama": False, "cpu": None, "memory": None}
    Console(file=output, force_terminal=False).print(terminal._live_system_panel(snapshot))
    rendered = output.getvalue()
    assert "Unavailable" in rendered
    assert "OFFLINE" in rendered


def test_live_monitor_renderable_yields_panel_and_instructions(monkeypatch):
    renderable = terminal._LiveMonitorRenderable()
    monkeypatch.setattr(terminal, "_system_snapshot", lambda: {
        "timestamp": "10:00:00", "ollama": False, "cpu": None, "memory": None
    })
    rendered = list(renderable.__rich_console__(None, None))
    assert len(rendered) == 2


def test_live_status_noninteractive_prints_snapshot(monkeypatch):
    output = io.StringIO()
    monkeypatch.setattr(terminal, "console", Console(file=output, force_terminal=False))
    monkeypatch.setattr(terminal, "_system_snapshot", lambda: {
        "timestamp": "10:00:00", "ollama": False, "cpu": None, "memory": None
    })
    terminal.display_live_system_status()
    assert "LIVE SYSTEM" in output.getvalue()


def test_live_status_interactive_handles_eof(monkeypatch):
    class FakeConsole:
        is_terminal = True
        def input(self, prompt): raise EOFError()
    class FakeLive:
        def __init__(self, *args, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
    class TTY:
        def isatty(self): return True
    monkeypatch.setattr(terminal, "console", FakeConsole())
    monkeypatch.setattr(terminal.sys, "stdin", TTY())
    monkeypatch.setattr(terminal.sys, "stdout", TTY())
    monkeypatch.setattr(terminal, "Live", FakeLive)
    monkeypatch.setattr(terminal, "_system_snapshot", lambda: {
        "timestamp": "10:00:00", "ollama": False, "cpu": None, "memory": None
    })
    terminal.display_live_system_status()


def test_cobra_startup_covers_early_and_late_frame_status(monkeypatch):
    output = io.StringIO()
    output.isatty = lambda: True
    monkeypatch.setattr(terminal, "console", SimpleNamespace(is_terminal=True))
    monkeypatch.setattr(terminal.sys, "stdout", output)

    class Stream:
        def __enter__(self):
            return io.StringIO(json.dumps([f"FRAME-{i}" for i in range(25)]))
        def __exit__(self, *args):
            return False

    monkeypatch.setattr(terminal.gzip, "open", lambda *a, **k: Stream())
    monkeypatch.setattr(terminal.Path, "is_file", lambda self: True)
    # duration=2.1 gives 21 frames: index 0 is before the final-20
    # threshold, while index 1 is inside it.
    ticks = iter([0.0, 0.0, 0.0, 0.11, 0.11, 2.1])
    monkeypatch.setattr(terminal.time, "monotonic", lambda: next(ticks, 2.1))
    monkeypatch.setattr(terminal.time, "sleep", lambda _seconds: None)

    assert terminal._play_cobra_startup(2.1) is True
    rendered = output.getvalue()
    assert "FRAME-0" in rendered
    assert "INITIALIZING JCT COMMAND CENTER" in rendered


def test_read_system_metrics_linux_zero_cpu_delta(monkeypatch):
    monkeypatch.setattr(terminal.sys, "platform", "linux")
    monkeypatch.setattr(terminal, "_CPU_SAMPLE", (360, 210))
    proc_stat = "cpu  100 0 50 200 10 0 0 0\n"
    meminfo = "MemTotal: 8388608 kB\nMemAvailable: 4194304 kB\n"
    def fake_open(path, *args, **kwargs):
        if str(path) == "/proc/stat":
            return io.StringIO(proc_stat)
        if str(path) == "/proc/meminfo":
            return io.StringIO(meminfo)
        raise OSError(path)
    monkeypatch.setattr("builtins.open", fake_open)
    cpu, memory = terminal._read_system_metrics()
    assert cpu is None
    assert memory is not None


@pytest.mark.parametrize(
    "baseline, expected_cpu",
    [
        (None, None),     # first sample has no previous CPU measurement
        ((50, 10), None), # no elapsed CPU ticks
        ((1, 1), pytest.approx(100.0 * 40 / 49)),  # positive total delta
    ],
)
@pytest.mark.parametrize("memory_available", [True, False])
def test_read_system_metrics_windows_cpu_and_memory_paths(
    monkeypatch, baseline, expected_cpu, memory_available
):
    import ctypes

    monkeypatch.setattr(terminal.sys, "platform", "win32")
    monkeypatch.setattr(terminal, "_CPU_SAMPLE", baseline)

    def get_system_times(idle_ptr, kernel_ptr, user_ptr):
        idle_ptr._obj.low, idle_ptr._obj.high = 10, 0
        kernel_ptr._obj.low, kernel_ptr._obj.high = 20, 0
        user_ptr._obj.low, user_ptr._obj.high = 30, 0
        return 1

    def get_memory_status(memory_ptr):
        if not memory_available:
            return 0
        memory = memory_ptr._obj
        memory.dwMemoryLoad = 25
        memory.ullTotalPhys = 8 * 1024**3
        memory.ullAvailPhys = 6 * 1024**3
        return 1

    kernel = SimpleNamespace(
        GetSystemTimes=get_system_times,
        GlobalMemoryStatusEx=get_memory_status,
    )
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(kernel32=kernel), raising=False)

    cpu, memory = terminal._read_system_metrics()
    assert cpu == expected_cpu
    if memory_available:
        assert memory == {"used_gb": 2.0, "total_gb": 8.0, "percent": 25.0}
    else:
        assert memory is None


def test_read_system_metrics_windows_handles_api_exception(monkeypatch):
    import ctypes

    monkeypatch.setattr(terminal.sys, "platform", "win32")
    kernel = SimpleNamespace(
        GetSystemTimes=lambda *_args: (_ for _ in ()).throw(OSError("API unavailable"))
    )
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(kernel32=kernel), raising=False)
    assert terminal._read_system_metrics() == (None, None)
