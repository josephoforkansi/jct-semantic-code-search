"""Deterministic tests for JCT's private Ollama runtime helpers."""
import json
import platform
import urllib.error
import zipfile
from pathlib import Path

import pytest

from jct import llm_runtime as runtime


def test_data_dir_uses_localappdata_on_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    assert runtime.get_data_dir() == tmp_path / "Local" / "JCT"


def test_data_dir_uses_home_when_localappdata_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime.sys, "platform", "win32")
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(runtime.Path, "home", lambda: tmp_path)
    assert runtime.get_data_dir() == tmp_path / "AppData" / "Local" / "JCT"


def test_data_dir_uses_xdg_style_location_on_non_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime.sys, "platform", "linux")
    monkeypatch.setattr(runtime.Path, "home", lambda: tmp_path)
    assert runtime.get_data_dir() == tmp_path / ".local" / "share" / "JCT"


def test_runtime_paths_are_nested(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime, "get_data_dir", lambda: tmp_path / "JCT")
    assert runtime.get_runtime_dir() == tmp_path / "JCT" / "ollama"
    assert runtime.get_ollama_executable() == tmp_path / "JCT" / "ollama" / "ollama.exe"


def test_safe_extract_zip_extracts_valid_archive(tmp_path):
    archive = tmp_path / "runtime.zip"
    destination = tmp_path / "runtime"
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("ollama.exe", b"binary")
        zipped.writestr("lib/helper.dll", b"library")
    runtime._safe_extract_zip(archive, destination)
    assert (destination / "ollama.exe").read_bytes() == b"binary"
    assert (destination / "lib" / "helper.dll").read_bytes() == b"library"


def test_safe_extract_zip_rejects_parent_traversal(tmp_path):
    archive = tmp_path / "malicious.zip"
    destination = tmp_path / "runtime"
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("../outside.txt", "unsafe")
    with pytest.raises(RuntimeError, match="unsafe file path"):
        runtime._safe_extract_zip(archive, destination)
    assert not (tmp_path / "outside.txt").exists()


def test_install_runtime_rejects_non_windows(monkeypatch):
    monkeypatch.setattr(runtime.sys, "platform", "linux")
    with pytest.raises(RuntimeError, match="Windows only"):
        runtime.install_runtime()


def test_install_runtime_rejects_unsupported_architecture(monkeypatch):
    monkeypatch.setattr(runtime.sys, "platform", "win32")
    monkeypatch.setattr(runtime.platform, "machine", lambda: "arm64")
    with pytest.raises(RuntimeError, match="x86-64"):
        runtime.install_runtime()


def test_install_runtime_reuses_existing_executable(monkeypatch, tmp_path):
    executable = tmp_path / "ollama.exe"
    executable.write_bytes(b"existing")
    monkeypatch.setattr(runtime.sys, "platform", "win32")
    monkeypatch.setattr(runtime.platform, "machine", lambda: "AMD64")
    monkeypatch.setattr(runtime, "get_runtime_dir", lambda: tmp_path)
    monkeypatch.setattr(runtime, "get_ollama_executable", lambda: executable)
    assert runtime.install_runtime() == executable


def test_runtime_environment_sets_private_host_and_model_directory(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime, "get_data_dir", lambda: tmp_path)
    env = runtime._runtime_environment()
    assert env["OLLAMA_HOST"] == runtime.OLLAMA_HOST
    assert env["OLLAMA_MODELS"] == str(tmp_path / "models")


def test_api_get_returns_json_object(monkeypatch):
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self): return b'{"version":"1.0"}'
    monkeypatch.setattr(runtime.urllib.request, "urlopen", lambda *a, **k: Response())
    assert runtime._api_get("/api/version") == {"version": "1.0"}


def test_api_get_rejects_non_object_json(monkeypatch):
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self): return b'[1, 2]'
    monkeypatch.setattr(runtime.urllib.request, "urlopen", lambda *a, **k: Response())
    with pytest.raises(RuntimeError, match="unexpected response"):
        runtime._api_get("/api/version")


def test_generate_fallback_rejects_empty_query_response(monkeypatch):
    class Server:
        def __enter__(self): return (Path("ollama.exe"), {})
        def __exit__(self, *args): return False
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self): return b'{"response":"   "}'
    monkeypatch.setattr(runtime, "_running_server", lambda: Server())
    monkeypatch.setattr(runtime.urllib.request, "urlopen", lambda *a, **k: Response())
    with pytest.raises(RuntimeError, match="empty response"):
        runtime.generate_fallback("Explain file handling")


def test_generate_fallback_maps_missing_model_error(monkeypatch):
    class Server:
        def __enter__(self): return (Path("ollama.exe"), {})
        def __exit__(self, *args): return False
    error = urllib.error.HTTPError("url", 404, "missing", {}, None)
    monkeypatch.setattr(runtime, "_running_server", lambda: Server())
    monkeypatch.setattr(runtime.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(error))
    with pytest.raises(RuntimeError, match="model is not installed"):
        runtime.generate_fallback("Explain file handling")


def test_generate_fallback_maps_server_error(monkeypatch, tmp_path):
    class Server:
        def __enter__(self): return (Path("ollama.exe"), {})
        def __exit__(self, *args): return False
    error = urllib.error.HTTPError("url", 500, "server error", {}, None)
    monkeypatch.setattr(runtime, "_running_server", lambda: Server())
    monkeypatch.setattr(runtime, "get_runtime_dir", lambda: tmp_path)
    monkeypatch.setattr(runtime.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(error))
    with pytest.raises(RuntimeError, match="insufficient available RAM"):
        runtime.generate_fallback("Explain file handling")


def test_generate_fallback_maps_invalid_json(monkeypatch):
    class Server:
        def __enter__(self): return (Path("ollama.exe"), {})
        def __exit__(self, *args): return False
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self): return b"not json"
    monkeypatch.setattr(runtime, "_running_server", lambda: Server())
    monkeypatch.setattr(runtime.urllib.request, "urlopen", lambda *a, **k: Response())
    with pytest.raises(RuntimeError, match="invalid JSON"):
        runtime.generate_fallback("Explain file handling")


def test_generate_fallback_maps_connection_failure(monkeypatch):
    class Server:
        def __enter__(self): return (Path("ollama.exe"), {})
        def __exit__(self, *args): return False
    monkeypatch.setattr(runtime, "_running_server", lambda: Server())
    monkeypatch.setattr(runtime.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("offline")))
    with pytest.raises(RuntimeError, match="Could not contact"):
        runtime.generate_fallback("Explain file handling")


def test_port_is_available_when_bind_succeeds(monkeypatch):
    class FakeSocket:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def bind(self, address): self.address = address
    monkeypatch.setattr(runtime.socket, "socket", lambda *a: FakeSocket())
    assert runtime._port_is_available() is True


def test_port_is_unavailable_when_bind_fails(monkeypatch):
    class FakeSocket:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def bind(self, address): raise OSError("in use")
    monkeypatch.setattr(runtime.socket, "socket", lambda *a: FakeSocket())
    assert runtime._port_is_available() is False


def test_running_server_starts_yields_and_terminates(monkeypatch, tmp_path):
    class Process:
        terminated = False
        def poll(self): return None if not self.terminated else 0
        def terminate(self): self.terminated = True
        def wait(self, timeout): return 0
    process = Process()
    runtime_dir = tmp_path / "ollama"
    runtime_dir.mkdir()
    executable = runtime_dir / "ollama.exe"
    executable.touch()
    monkeypatch.setattr(runtime, "install_runtime", lambda: executable)
    monkeypatch.setattr(runtime, "_port_is_available", lambda: True)
    monkeypatch.setattr(runtime, "get_runtime_dir", lambda: runtime_dir)
    monkeypatch.setattr(runtime, "_runtime_environment", lambda: {"OLLAMA_HOST": runtime.OLLAMA_HOST})
    monkeypatch.setattr(runtime.subprocess, "Popen", lambda *a, **k: process)
    monkeypatch.setattr(runtime, "_api_get", lambda *a, **k: {"version": "1"})
    with runtime._running_server() as (actual_executable, env):
        assert actual_executable == executable
        assert env["OLLAMA_HOST"] == runtime.OLLAMA_HOST
    assert process.terminated


def test_running_server_rejects_conflicting_port(monkeypatch, tmp_path):
    executable = tmp_path / "ollama.exe"
    executable.touch()
    monkeypatch.setattr(runtime, "install_runtime", lambda: executable)
    monkeypatch.setattr(runtime, "_port_is_available", lambda: False)
    with pytest.raises(RuntimeError, match="already in use"):
        with runtime._running_server():
            pass


def test_running_server_reports_early_process_exit(monkeypatch, tmp_path):
    class Process:
        def poll(self): return 1
    runtime_dir = tmp_path / "ollama"
    runtime_dir.mkdir()
    executable = runtime_dir / "ollama.exe"
    executable.touch()
    monkeypatch.setattr(runtime, "install_runtime", lambda: executable)
    monkeypatch.setattr(runtime, "_port_is_available", lambda: True)
    monkeypatch.setattr(runtime, "get_runtime_dir", lambda: runtime_dir)
    monkeypatch.setattr(runtime, "_runtime_environment", lambda: {})
    monkeypatch.setattr(runtime.subprocess, "Popen", lambda *a, **k: Process())
    with pytest.raises(RuntimeError, match="exited unexpectedly"):
        with runtime._running_server():
            pass


def test_running_server_times_out_and_cleans_up(monkeypatch, tmp_path):
    class Process:
        terminated = False
        def poll(self): return None if not self.terminated else 0
        def terminate(self): self.terminated = True
        def wait(self, timeout): return 0
    process = Process()
    runtime_dir = tmp_path / "ollama"
    runtime_dir.mkdir()
    executable = runtime_dir / "ollama.exe"
    executable.touch()
    monkeypatch.setattr(runtime, "install_runtime", lambda: executable)
    monkeypatch.setattr(runtime, "_port_is_available", lambda: True)
    monkeypatch.setattr(runtime, "get_runtime_dir", lambda: runtime_dir)
    monkeypatch.setattr(runtime, "_runtime_environment", lambda: {})
    monkeypatch.setattr(runtime.subprocess, "Popen", lambda *a, **k: process)
    monkeypatch.setattr(runtime, "_api_get", lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("not ready")))
    monkeypatch.setattr(runtime.time, "sleep", lambda seconds: None)
    with pytest.raises(RuntimeError, match="did not become ready"):
        with runtime._running_server():
            pass
    assert process.terminated


def test_running_server_kills_process_when_terminate_times_out(monkeypatch, tmp_path):
    class Process:
        terminated = False
        killed = False
        def poll(self): return None if not self.killed else 0
        def terminate(self): self.terminated = True
        def wait(self, timeout):
            if timeout == 10: raise runtime.subprocess.TimeoutExpired("ollama", timeout)
            return 0
        def kill(self): self.killed = True
    process = Process()
    runtime_dir = tmp_path / "ollama"
    runtime_dir.mkdir()
    executable = runtime_dir / "ollama.exe"
    executable.touch()
    monkeypatch.setattr(runtime, "install_runtime", lambda: executable)
    monkeypatch.setattr(runtime, "_port_is_available", lambda: True)
    monkeypatch.setattr(runtime, "get_runtime_dir", lambda: runtime_dir)
    monkeypatch.setattr(runtime, "_runtime_environment", lambda: {})
    monkeypatch.setattr(runtime.subprocess, "Popen", lambda *a, **k: process)
    monkeypatch.setattr(runtime, "_api_get", lambda *a, **k: {"version": "1"})
    with runtime._running_server():
        pass
    assert process.terminated and process.killed


def test_setup_model_pulls_model_inside_server(monkeypatch):
    calls = []
    class Server:
        def __enter__(self): return (Path("ollama.exe"), {"OLLAMA_HOST": runtime.OLLAMA_HOST})
        def __exit__(self, *args): return False
    monkeypatch.setattr(runtime, "_running_server", lambda: Server())
    monkeypatch.setattr(runtime, "get_runtime_dir", lambda: Path("runtime"))
    monkeypatch.setattr(runtime.subprocess, "run", lambda *a, **k: calls.append((a, k)))
    runtime.setup_model()
    assert calls[0][0][0] == ["ollama.exe", "pull", runtime.MODEL_NAME]
    assert calls[0][1]["check"] is True


def test_install_runtime_downloads_and_extracts_archive(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    runtime_dir = data_dir / "ollama"
    executable = runtime_dir / "ollama.exe"
    monkeypatch.setattr(runtime.sys, "platform", "win32")
    monkeypatch.setattr(runtime.platform, "machine", lambda: "AMD64")
    monkeypatch.setattr(runtime, "get_data_dir", lambda: data_dir)
    monkeypatch.setattr(runtime, "get_runtime_dir", lambda: runtime_dir)
    monkeypatch.setattr(runtime, "get_ollama_executable", lambda: executable)

    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def __init__(self): self.sent = False
        def read(self, size):
            if self.sent: return b""
            self.sent = True
            return b"fake archive"

    def extract(archive, destination):
        destination.mkdir(parents=True, exist_ok=True)
        executable.write_bytes(b"ollama")

    monkeypatch.setattr(runtime.urllib.request, "urlopen", lambda *a, **k: Response())
    monkeypatch.setattr(runtime, "_safe_extract_zip", extract)
    assert runtime.install_runtime() == executable
    assert executable.read_bytes() == b"ollama"
    assert not (data_dir / "ollama-download.zip").exists()


def test_install_runtime_cleans_partial_download_on_failure(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    runtime_dir = data_dir / "ollama"
    monkeypatch.setattr(runtime.sys, "platform", "win32")
    monkeypatch.setattr(runtime.platform, "machine", lambda: "AMD64")
    monkeypatch.setattr(runtime, "get_data_dir", lambda: data_dir)
    monkeypatch.setattr(runtime, "get_runtime_dir", lambda: runtime_dir)
    monkeypatch.setattr(runtime, "get_ollama_executable", lambda: runtime_dir / "ollama.exe")

    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def __init__(self): self.sent = False
        def read(self, size):
            if self.sent: return b""
            self.sent = True
            return b"partial"

    monkeypatch.setattr(runtime.urllib.request, "urlopen", lambda *a, **k: Response())
    monkeypatch.setattr(runtime, "_safe_extract_zip", lambda *a: (_ for _ in ()).throw(RuntimeError("bad archive")))
    with pytest.raises(RuntimeError, match="bad archive"):
        runtime.install_runtime()
    assert not (data_dir / "ollama-download.zip.part").exists()
    assert not (data_dir / "ollama-download.zip").exists()


def test_install_runtime_rejects_archive_without_executable(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    runtime_dir = data_dir / "ollama"
    monkeypatch.setattr(runtime.sys, "platform", "win32")
    monkeypatch.setattr(runtime.platform, "machine", lambda: "AMD64")
    monkeypatch.setattr(runtime, "get_data_dir", lambda: data_dir)
    monkeypatch.setattr(runtime, "get_runtime_dir", lambda: runtime_dir)
    monkeypatch.setattr(runtime, "get_ollama_executable", lambda: runtime_dir / "ollama.exe")

    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def __init__(self): self.sent = False
        def read(self, size):
            if self.sent: return b""
            self.sent = True
            return b"archive"

    monkeypatch.setattr(runtime.urllib.request, "urlopen", lambda *a, **k: Response())
    monkeypatch.setattr(runtime, "_safe_extract_zip", lambda *a: runtime_dir.mkdir(exist_ok=True))
    with pytest.raises(RuntimeError, match="did not contain"):
        runtime.install_runtime()


def test_generate_fallback_maps_other_http_error(monkeypatch):
    class Server:
        def __enter__(self): return (Path("ollama.exe"), {})
        def __exit__(self, *args): return False
    error = urllib.error.HTTPError("url", 401, "unauthorized", {}, None)
    monkeypatch.setattr(runtime, "_running_server", lambda: Server())
    monkeypatch.setattr(runtime.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(error))
    with pytest.raises(RuntimeError, match="API request failed"):
        runtime.generate_fallback("Explain file handling")


def test_generate_fallback_success_applies_output_safety(monkeypatch):
    class Server:
        def __enter__(self): return (Path("ollama.exe"), {})
        def __exit__(self, *args): return False
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self): return b'{"response":"Intro\\n```python\\nprint(1)\\n```"}'
    monkeypatch.setattr(runtime, "_running_server", lambda: Server())
    monkeypatch.setattr(runtime.urllib.request, "urlopen", lambda *a, **k: Response())
    result = runtime.generate_fallback("Explain file handling")
    assert "Code block omitted" in result
    assert "print(1)" not in result


def test_running_server_kills_process_when_terminate_times_out(monkeypatch, tmp_path):
    class Process:
        terminated = False
        killed = False
        def poll(self): return None
        def terminate(self): self.terminated = True
        def wait(self, timeout):
            if timeout == 10:
                raise runtime.subprocess.TimeoutExpired("ollama", timeout)
            return 0
        def kill(self): self.killed = True
    process = Process()
    runtime_dir = tmp_path / "ollama"
    runtime_dir.mkdir()
    executable = runtime_dir / "ollama.exe"
    executable.touch()
    monkeypatch.setattr(runtime, "install_runtime", lambda: executable)
    monkeypatch.setattr(runtime, "_port_is_available", lambda: True)
    monkeypatch.setattr(runtime, "get_runtime_dir", lambda: runtime_dir)
    monkeypatch.setattr(runtime, "_runtime_environment", lambda: {})
    monkeypatch.setattr(runtime.subprocess, "Popen", lambda *a, **k: process)
    monkeypatch.setattr(runtime, "_api_get", lambda *a, **k: {"version": "1"})
    with runtime._running_server():
        pass
    assert process.terminated and process.killed

@pytest.mark.parametrize(
    ("query", "expected_instruction"),
    [
        ("Explain Raft consensus", "distributed consensus"),
        ("write code for a parser", "starter implementation"),
    ],
)
def test_generate_fallback_builds_query_specific_prompt(
    monkeypatch, query, expected_instruction
):
    class Server:
        def __enter__(self): return (Path("ollama.exe"), {})
        def __exit__(self, *args): return False
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self): return b'{"response":"A safe explanation."}'
    captured = {}
    def fake_urlopen(request, **kwargs):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return Response()
    monkeypatch.setattr(runtime, "_running_server", lambda: Server())
    monkeypatch.setattr(runtime.urllib.request, "urlopen", fake_urlopen)
    runtime.generate_fallback(query)
    assert expected_instruction in captured["payload"]["prompt"]
