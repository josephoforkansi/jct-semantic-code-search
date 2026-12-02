"""Tests for the machine-readable JSON response contract."""

import json
from io import StringIO

from jct.json_output import format_search_response, write_json_response


def test_format_search_response_includes_query_count_and_results():
    results = [{"file": "reader.py", "score": 0.9}]

    response = format_search_response("read a file", results)

    assert response == {
        "query": "read a file",
        "result_count": 1,
        "results": results,
    }


def test_write_json_response_writes_parseable_json_and_newline():
    output = StringIO()
    results = [{"file": "reader.py", "code": "print(\"hello\")"}]

    write_json_response("read a file", results, output=output)

    serialized = output.getvalue()
    assert serialized.endswith("\n")
    assert json.loads(serialized) == {
        "query": "read a file",
        "result_count": 1,
        "results": results,
    }


def test_write_json_response_supports_empty_results():
    output = StringIO()

    write_json_response("find missing behavior", [], output=output)

    assert json.loads(output.getvalue()) == {
        "query": "find missing behavior",
        "result_count": 0,
        "results": [],
    }


def test_write_json_response_preserves_unicode():
    output = StringIO()

    write_json_response("find café handling", [], output=output)

    assert "café" in output.getvalue()
    assert "\\u00e9" not in output.getvalue()


def test_write_json_response_uses_stdout_binary_buffer_when_output_is_default(monkeypatch):
    class BinaryStdout:
        def __init__(self):
            from io import BytesIO
            class TrackingBuffer(BytesIO):
                flushed = False
                def flush(self):
                    self.flushed = True
                    super().flush()
            self.buffer = TrackingBuffer()

    import sys
    fake_stdout = BinaryStdout()
    monkeypatch.setattr(sys, "stdout", fake_stdout)

    write_json_response("find café", [{"name": "café.py"}])

    payload = fake_stdout.buffer.getvalue().decode("utf-8")
    assert json.loads(payload)["query"] == "find café"
    assert payload.endswith("\n")
    assert fake_stdout.buffer.flushed is True


def test_write_json_response_uses_binary_stdout_when_explicitly_passed(monkeypatch):
    class BinaryStdout:
        def __init__(self):
            from io import BytesIO
            self.buffer = BytesIO()
            self.flushed = False

        def flush(self):
            self.flushed = True

    import sys
    fake_stdout = BinaryStdout()
    monkeypatch.setattr(sys, "stdout", fake_stdout)

    write_json_response("query", [], output=fake_stdout)

    assert json.loads(fake_stdout.buffer.getvalue()) == {
        "query": "query",
        "result_count": 0,
        "results": [],
    }
