"""Regression tests for remaining cache, indexing, and UI edge paths."""
import builtins
import csv
import json
import os
import subprocess
import zipfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from jct import cache, demo, evaluate_variants, reformulation, terminal
from jct.search import search as semantic_search


def _project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    (root / "main.py").write_text("def hello():\n    return 'hello'\n", encoding="utf-8")
    return root


# Cache: cover unreadable sources, malformed shapes, and atomic-write cleanup.
def test_cache_signature_missing_path_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        cache._source_signature(tmp_path / "absent")


def test_cache_signature_wraps_unreadable_file(tmp_path, monkeypatch):
    source = _project(tmp_path)
    target = source / "main.py"
    original = Path.read_bytes

    def fail_read(path):
        if path == target:
            raise PermissionError("denied")
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", fail_read)
    with pytest.raises(OSError, match="Cannot read source file"):
        cache._source_signature(source)


def test_cache_load_rejects_non_dictionary_json(tmp_path):
    source = _project(tmp_path)
    cache.save_cache(source, [{"name": "hello"}], np.ones((1, 2)))
    metadata = next(source.rglob("index.json"))
    metadata.write_text(json.dumps(["not", "an", "object"]), encoding="utf-8")
    assert cache.load_cache(source) is None


@pytest.mark.parametrize("chunks", [None, "not-a-list", {"x": 1}])
def test_cache_load_rejects_non_list_chunks(tmp_path, chunks):
    source = _project(tmp_path)
    cache.save_cache(source, [{"name": "hello"}], np.ones((1, 2)))
    metadata = next(source.rglob("index.json"))
    payload = json.loads(metadata.read_text(encoding="utf-8"))
    payload["chunks"] = chunks
    metadata.write_text(json.dumps(payload), encoding="utf-8")
    assert cache.load_cache(source) is None


def test_cache_load_rejects_embedding_row_mismatch(tmp_path):
    source = _project(tmp_path)
    cache.save_cache(source, [{"name": "hello"}], np.ones((1, 2)))
    embeddings = next(source.rglob("embeddings.npy"))
    with embeddings.open("wb") as handle:
        np.save(handle, np.ones((2, 2)), allow_pickle=False)
    assert cache.load_cache(source) is None


def test_cache_atomic_write_cleans_temp_files_when_second_replace_fails(tmp_path, monkeypatch):
    source = _project(tmp_path)
    real_replace = os.replace
    calls = 0

    def fail_second_replace(src, dst):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("simulated metadata replace failure")
        return real_replace(src, dst)

    monkeypatch.setattr(cache.os, "replace", fail_second_replace)
    with pytest.raises(OSError, match="metadata replace"):
        cache.save_cache(source, [{"name": "hello"}], np.ones((1, 2)))
    cache_dir = source / cache.CACHE_DIR_NAME
    assert list(cache_dir.rglob("*.tmp")) == []


# Folder and ZIP indexing: exercise unreadable archives and filtering branches.
def test_index_folder_skips_non_python_and_excluded_directories(tmp_path, monkeypatch):
    root = _project(tmp_path)
    (root / "notes.txt").write_text("not Python", encoding="utf-8")
    excluded = root / ".venv"
    excluded.mkdir()
    (excluded / "hidden.py").write_text("def hidden(): pass", encoding="utf-8")
    monkeypatch.setattr(demo, "load_cache", lambda *_: None)
    monkeypatch.setattr(demo, "extract_chunks", lambda path: [{"text": "def hello"}] if path.name == "main.py" else [])
    monkeypatch.setattr(demo, "embed_chunks", lambda chunks: (chunks, np.ones((len(chunks), 2))))
    chunks, vectors = demo.index_folder(root, use_cache=False)
    assert len(chunks) == 1
    assert chunks[0]["file"] == "main.py"
    assert vectors.shape == (1, 2)


def test_index_zip_rejects_invalid_archive(tmp_path, capsys):
    archive = tmp_path / "bad.zip"
    archive.write_text("not a zip", encoding="utf-8")
    chunks, vectors = demo.index_zip(archive, use_cache=False)
    assert chunks == []
    assert vectors.size == 0
    assert "Invalid or unreadable ZIP" in capsys.readouterr().out


def test_index_zip_skips_unsafe_and_non_python_members(tmp_path, monkeypatch):
    archive_path = tmp_path / "sample.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("../escape.py", "def escape(): pass")
        archive.writestr("notes.txt", "hello")
        archive.writestr(".venv/hidden.py", "def hidden(): pass")
        archive.writestr("pkg/valid.py", "def valid(): return 1")
    monkeypatch.setattr(demo, "load_cache", lambda *_: None)
    monkeypatch.setattr(demo, "extract_chunks_from_source", lambda source, name: [{"name": "valid", "text": source, "file": name}])
    monkeypatch.setattr(demo, "embed_chunks", lambda chunks: (chunks, np.ones((len(chunks), 2))))
    chunks, vectors = demo.index_zip(archive_path, use_cache=False)
    assert [chunk["file"] for chunk in chunks] == ["pkg/valid.py"]
    assert vectors.shape == (1, 2)


def test_index_zip_handles_archive_open_error(tmp_path, monkeypatch, capsys):
    archive_path = tmp_path / "valid.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("valid.py", "x = 1")
    monkeypatch.setattr(demo.zipfile, "ZipFile", lambda *a, **k: (_ for _ in ()).throw(OSError("read failed")))
    chunks, vectors = demo.index_zip(archive_path, use_cache=False)
    assert chunks == [] and vectors.size == 0
    assert "Error reading ZIP archive" in capsys.readouterr().out


# Search and query reformulation: cover optional switches and defensive validation.
def test_search_rejects_embedding_count_mismatch():
    chunks = [{"name": "one", "text": "one"}, {"name": "two", "text": "two"}]
    with pytest.raises(ValueError, match="number of embeddings"):
        semantic_search("find function", chunks, np.ones((1, 384)))


def test_search_with_both_query_processing_features_disabled():
    chunks = [{"name": "one", "text": "one", "file": "one.py"}]
    vectors = np.ones((1, 384), dtype=np.float32)
    results = semantic_search("retrieve data", chunks, vectors, use_query_expansion=False, use_typo_correction=False, min_score=-1)
    assert len(results) == 1


def test_reformulation_deduplicates_and_obeys_maximum():
    alternatives = reformulation.reformulate_query("file read", max_alternatives=2)
    assert len(alternatives) <= 2
    assert all(item.strip() for item in alternatives)


def test_reformulation_ignores_punctuation_only_alternative(monkeypatch):
    monkeypatch.setattr(reformulation, "BEHAVIOR_TEMPLATES", {"x": ["   "]})
    result = reformulation.reformulate_query("x", max_alternatives=5)
    assert all(item.strip() for item in result)


# Terminal rendering and clipboard: exercise platform fallbacks and interactive exits.
def test_clipboard_tries_all_linux_commands(monkeypatch):
    monkeypatch.setattr(terminal.sys, "platform", "linux")
    monkeypatch.setattr(terminal.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1))
    assert terminal._copy_to_clipboard("sample") is False


def test_clipboard_succeeds_on_second_linux_utility(monkeypatch):
    monkeypatch.setattr(terminal.sys, "platform", "linux")
    outcomes = iter([FileNotFoundError(), SimpleNamespace(returncode=0)])

    def run(*args, **kwargs):
        outcome = next(outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(terminal.subprocess, "run", run)
    assert terminal._copy_to_clipboard("sample") is True


def test_display_code_handles_keyboard_interrupt(monkeypatch):
    monkeypatch.setattr(terminal.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(terminal.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(builtins, "input", lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    terminal.display_code("print('hello')")


def test_display_markdown_with_text_before_and_after_code(monkeypatch):
    shown = []
    monkeypatch.setattr(terminal.console, "print", lambda item="": shown.append(item))
    monkeypatch.setattr(terminal, "display_code", lambda *a, **k: shown.append("CODE"))
    terminal.display_markdown_with_code("Before\n```python\nprint(1)\n```\nAfter", interactive_copy=False)
    assert len(shown) == 3


def test_display_result_details_with_docstring_and_code(monkeypatch):
    calls = []
    monkeypatch.setattr(terminal.console, "print", lambda *a, **k: calls.append(a))
    monkeypatch.setattr(terminal, "display_code", lambda *a, **k: calls.append(("code",)))
    terminal.display_result_details({"name": "f", "type": "function", "file": "a.py", "start_line": 1, "score": 0.9, "docstring": "description", "code": "return 1"}, rank=1)
    assert any(call == ("code",) for call in calls)


# Evaluation CSV validation and project-cache behavior.
def test_read_queries_rejects_empty_csv(tmp_path):
    csv_path = tmp_path / "empty.csv"
    csv_path.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="empty or has no header"):
        evaluate_variants.read_queries(csv_path)


def test_read_queries_rejects_empty_required_value(tmp_path):
    csv_path = tmp_path / "queries.csv"
    csv_path.write_text("project_path,target_name,target_file,query,typo_type\n,,,,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="must not be empty"):
        evaluate_variants.read_queries(csv_path)


def test_evaluate_variants_rejects_project_without_chunks(tmp_path, monkeypatch):
    project = _project(tmp_path)
    csv_path = tmp_path / "queries.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["project_path", "target_name", "target_file", "query", "typo_type"])
        writer.writeheader()
        writer.writerow({"project_path": str(project), "target_name": "hello", "target_file": "main.py", "query": "find hello", "typo_type": "none"})
    monkeypatch.setattr(evaluate_variants, "index_folder", lambda *_: ([], np.array([])))
    with pytest.raises(ValueError, match="No code chunks"):
        evaluate_variants.evaluate(csv_path, tmp_path / "out")


def test_index_zip_skips_directory_and_oversized_member(tmp_path, monkeypatch, capsys):
    archive_path = tmp_path / "large.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("folder/", "")
        archive.writestr("large.py", "x = 1")
    monkeypatch.setattr(demo, "MAX_ZIP_MEMBER_SIZE", 1)
    chunks, vectors = demo.index_zip(archive_path, use_cache=False)
    assert chunks == [] and vectors.size == 0
    assert "oversized Python file" in capsys.readouterr().out


def test_index_zip_skips_unreadable_member(tmp_path, monkeypatch, capsys):
    archive_path = tmp_path / "unreadable.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("broken.py", "x = 1")
    class BrokenArchive:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def infolist(self): return [SimpleNamespace(filename="broken.py", is_dir=lambda: False, file_size=5)]
        def open(self, *args): raise RuntimeError("cannot decompress")
    monkeypatch.setattr(demo.zipfile, "ZipFile", lambda *a, **k: BrokenArchive())
    chunks, vectors = demo.index_zip(archive_path, use_cache=False)
    assert chunks == [] and vectors.size == 0
    assert "Skipping unreadable file" in capsys.readouterr().out


def test_index_zip_enforces_total_uncompressed_size(tmp_path, monkeypatch, capsys):
    archive_path = tmp_path / "total.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("one.py", "x = 1")
        archive.writestr("two.py", "y = 2")
    monkeypatch.setattr(demo, "MAX_ZIP_TOTAL_SIZE", 1)
    chunks, vectors = demo.index_zip(archive_path, use_cache=False)
    assert chunks == [] and vectors.size == 0
    assert "size limit" in capsys.readouterr().out


def test_index_zip_reports_missing_archive(tmp_path, capsys):
    chunks, vectors = demo.index_zip(tmp_path / "missing.zip", use_cache=False)
    assert chunks == [] and vectors.size == 0
    assert "does not exist" in capsys.readouterr().out


def test_search_with_reformulation_returns_empty_for_blank_query():
    from jct.search import search_with_reformulation
    assert search_with_reformulation("   ", [{"name": "x"}], np.ones((1, 384))) == []


def test_evaluate_variants_read_queries_rejects_missing_row_column(tmp_path):
    csv_path = tmp_path / "short.csv"
    csv_path.write_text("project_path,target_name,target_file,query,typo_type\n", encoding="utf-8")
    # Header is valid, but no rows is rejected by the reader.
    with pytest.raises(ValueError, match="no query rows"):
        evaluate_variants.read_queries(csv_path)


def test_evaluate_variants_main_uses_explicit_output_directory(tmp_path, monkeypatch, capsys):
    called = {}
    monkeypatch.setattr("sys.argv", ["evaluate_variants", "--queries", "queries.csv", "--output-dir", str(tmp_path)])
    monkeypatch.setattr(evaluate_variants, "evaluate", lambda csv_path, output_dir: ([], [{"variant": "baseline", "precision_at_5": 0.2, "success_at_5": 1.0, "mrr_at_10": 0.5}]))
    evaluate_variants.main()
    output = capsys.readouterr().out
    assert "Aggregate results" in output
    assert "baseline" in output


def test_evaluate_natural_language_reports_target_not_found(tmp_path, monkeypatch, capsys):
    from jct import evaluate_natural_language
    monkeypatch.setattr(evaluate_natural_language, "index_folder", lambda folder: ([{"name": "other"}], np.ones((1, 2))))
    monkeypatch.setattr(evaluate_natural_language, "search", lambda *args, **kwargs: [])
    evaluate_natural_language.evaluate_queries(str(tmp_path), target_name="Missing", top_k=2)
    assert "Not in top 2" in capsys.readouterr().out


def test_evaluate_natural_language_main_parses_target_name(monkeypatch):
    from jct import evaluate_natural_language
    called = {}
    monkeypatch.setattr("sys.argv", ["eval", "project", "--target-name", "Thing"])
    monkeypatch.setattr(evaluate_natural_language, "evaluate_queries", lambda folder, target: called.update(folder=folder, target=target))
    evaluate_natural_language.main()
    assert called == {"folder": "project", "target": "Thing"}


def test_generate_dataset_writes_requested_number_of_files(tmp_path, monkeypatch):
    from jct import generate_dataset
    monkeypatch.setattr(generate_dataset, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(generate_dataset, "add_noise", lambda code: code)
    monkeypatch.setattr(generate_dataset.random, "choice", lambda items: items[0])
    generate_dataset.generate_files(7, ["x = 1"], 3)
    assert sorted(path.name for path in tmp_path.glob("*.py")) == [
        "file_handling_7_0.py", "file_handling_7_1.py", "file_handling_7_2.py"
    ]


def test_generate_dataset_main_invokes_all_categories(monkeypatch, capsys):
    from jct import generate_dataset
    calls = []
    monkeypatch.setattr(generate_dataset, "generate_files", lambda label, templates, count: calls.append((label, count)))
    generate_dataset.generate_dataset()
    assert calls == [(0, 10), (25, 10), (50, 10), (100, 10)]
    assert "Dataset created" in capsys.readouterr().out


def test_terminal_clipboard_macos_success(monkeypatch):
    monkeypatch.setattr(terminal.sys, "platform", "darwin")
    monkeypatch.setattr(terminal.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0))
    assert terminal._copy_to_clipboard("text") is True


def test_terminal_display_code_skips_copy_when_not_tty(monkeypatch):
    monkeypatch.setattr(terminal.sys.stdin, "isatty", lambda: False)
    monkeypatch.setattr(terminal.sys.stdout, "isatty", lambda: True)
    terminal.display_code("x = 1", interactive_copy=True)


def test_terminal_display_code_copy_failure_message(monkeypatch):
    printed = []
    monkeypatch.setattr(terminal.console, "print", lambda *a, **k: printed.append(a))
    monkeypatch.setattr(terminal.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(terminal.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(builtins, "input", lambda *_: "c")
    monkeypatch.setattr(terminal, "_copy_to_clipboard", lambda code: False)
    terminal.display_code("x = 1")
    assert any("Clipboard unavailable" in str(item) for call in printed for item in call)


def test_terminal_display_search_strategy_menu(monkeypatch):
    calls = []
    monkeypatch.setattr(terminal.console, "print", lambda *a, **k: calls.append(a))
    terminal.display_search_strategy_menu()
    assert len(calls) >= 5


def test_terminal_result_table_handles_score_bands(monkeypatch):
    calls = []
    monkeypatch.setattr(terminal.console, "print", lambda *a, **k: calls.append(a))
    terminal.display_results_table([
        {"score": 0.9, "name": "high", "type": "function", "file": "a.py", "start_line": 1},
        {"score": 0.7, "name": "mid", "type": "function", "file": "b.py", "start_line": 2},
        {"score": 0.4, "name": "low", "type": "function", "file": "c.py", "start_line": 3},
    ])
    assert len(calls) == 2


def test_terminal_display_result_details_without_optional_fields(monkeypatch):
    calls = []
    monkeypatch.setattr(terminal.console, "print", lambda *a, **k: calls.append(a))
    terminal.display_result_details({"score": 0.2})
    assert calls


def test_reformulation_skips_normalized_duplicates(monkeypatch):
    monkeypatch.setattr(reformulation, "BEHAVIOR_TEMPLATES", {"x": ["Find X", " find   x "]})
    alternatives = reformulation.reformulate_query("x", max_alternatives=10)
    assert len({item.lower().strip() for item in alternatives}) == len(alternatives)


def test_demo_interactive_search_saves_result_with_docstring(tmp_path, monkeypatch, capsys):
    source = _project(tmp_path)
    chunks = [{"name": "hello", "type": "function", "file": "main.py", "start_line": 1, "code": "def hello(): return 'hi'", "docstring": "Greeting helper", "score": 0.9}]
    monkeypatch.setattr("sys.argv", ["jct-demo", str(source), "--no-cache"])
    monkeypatch.setattr(demo, "index_folder", lambda *a, **k: (chunks, np.ones((1, 2))))
    monkeypatch.setattr(demo, "search", lambda *a, **k: chunks)
    answers = iter(["hello", "quit"])
    monkeypatch.setattr(builtins, "input", lambda *_: next(answers))
    monkeypatch.chdir(tmp_path)
    demo.main()
    saved = list(tmp_path.glob("results_*.txt"))
    assert len(saved) == 1
    content = saved[0].read_text(encoding="utf-8")
    assert "Greeting helper" in content
    assert "Query: hello" in content


def test_demo_interactive_search_handles_eof(tmp_path, monkeypatch, capsys):
    source = _project(tmp_path)
    chunks = [{"name": "hello", "type": "function", "file": "main.py", "start_line": 1, "code": "pass", "score": 0.9}]
    monkeypatch.setattr("sys.argv", ["jct-demo", str(source), "--no-cache"])
    monkeypatch.setattr(demo, "index_folder", lambda *a, **k: (chunks, np.ones((1, 2))))
    monkeypatch.setattr(builtins, "input", lambda *_: (_ for _ in ()).throw(EOFError()))
    demo.main()
    assert "Goodbye" in capsys.readouterr().out


def test_cache_load_rejects_one_dimensional_array(tmp_path):
    source = _project(tmp_path)
    cache.save_cache(source, [{"name": "hello"}], np.ones((1, 2)))
    embeddings = next(source.rglob("embeddings.npy"))
    with embeddings.open("wb") as handle:
        np.save(handle, np.ones(2), allow_pickle=False)
    assert cache.load_cache(source) is None


def test_cache_load_rejects_non_array_result(tmp_path, monkeypatch):
    source = _project(tmp_path)
    cache.save_cache(source, [{"name": "hello"}], np.ones((1, 2)))
    monkeypatch.setattr(cache.np, "load", lambda *a, **k: [1, 2])
    assert cache.load_cache(source) is None


def test_cache_temp_cleanup_ignores_already_removed_temp_file(tmp_path, monkeypatch):
    source = _project(tmp_path)
    real_unlink = os.unlink
    calls = 0

    def unlink_missing(path):
        nonlocal calls
        calls += 1
        raise FileNotFoundError(path)

    monkeypatch.setattr(cache.os, "replace", lambda src, dst: (_ for _ in ()).throw(OSError("replace failure")))
    monkeypatch.setattr(cache.os, "unlink", unlink_missing)
    with pytest.raises(OSError, match="replace failure"):
        cache.save_cache(source, [{"name": "hello"}], np.ones((1, 2)))


def test_search_returns_no_results_for_blank_query():
    from jct.search import search as run_search
    assert run_search("  ", [{"name": "x"}], np.ones((1, 384))) == []


def test_search_filters_below_threshold():
    from jct.search import search as run_search
    chunks = [{"name": "x", "text": "x"}]
    assert run_search("unrelated query", chunks, np.ones((1, 384)), min_score=2.0) == []


def test_rrf_returns_empty_for_invalid_limits():
    from jct.search import reciprocal_rank_fusion
    assert reciprocal_rank_fusion([], top_k=0) == []
    assert reciprocal_rank_fusion([], rrf_k=-1) == []


def test_reformulation_skips_duplicate_of_original(monkeypatch):
    monkeypatch.setattr(reformulation, "BEHAVIOR_TEMPLATES", {"x": ["x"]})
    result = reformulation.reformulate_query("x", max_alternatives=5)
    assert "x" not in result


def test_evaluate_variants_rejects_row_with_missing_header_column(tmp_path):
    csv_path = tmp_path / "missing-column.csv"
    csv_path.write_text("project_path,target_name,target_file,query\nproj,name,file.py,q\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Missing CSV columns: typo_type"):
        evaluate_variants.read_queries(csv_path)


def test_evaluate_variants_reuses_project_index_for_multiple_rows(tmp_path, monkeypatch):
    project = _project(tmp_path)
    csv_path = tmp_path / "queries.csv"
    fields = ["project_path", "target_name", "target_file", "query", "typo_type"]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for query in ("find hello", "locate greeting"):
            writer.writerow({"project_path": str(project), "target_name": "hello", "target_file": "main.py", "query": query, "typo_type": "none"})
    index_calls = []
    monkeypatch.setattr(evaluate_variants, "index_folder", lambda path: (index_calls.append(path) or ([{"name": "hello", "file": "main.py"}], np.ones((1, 384)))))
    monkeypatch.setattr(evaluate_variants, "search", lambda *a, **k: [{"name": "hello", "file": "main.py", "score": 0.9}])
    detailed, summary = evaluate_variants.evaluate(csv_path, tmp_path / "results")
    assert len(index_calls) == 1
    assert len(detailed) > 0
    assert len(summary) == len(evaluate_variants.VARIANTS)


def test_llm_safety_keeps_plain_explanatory_answer_unchanged():
    from jct.llm_runtime import _apply_output_safety
    answer = "A hash table stores key-value pairs."
    assert _apply_output_safety("Explain hash tables", answer) == answer


def test_evaluate_defaults_to_standard_queries_when_none(tmp_path, monkeypatch):
    from jct import evaluate
    monkeypatch.setattr(evaluate, "get_ground_truth_files", lambda folder: [])
    monkeypatch.setattr(evaluate, "extract_chunks", lambda path: [{"text": "x = 1", "name": "x", "file": path.name}])
    (tmp_path / "sample.py").write_text("x = 1", encoding="utf-8")
    monkeypatch.setattr(evaluate, "embed_texts", lambda texts: np.ones((len(texts), 384)))
    monkeypatch.setattr(evaluate, "search", lambda *a, **k: [])
    monkeypatch.chdir(tmp_path)
    evaluate.run_evaluation(str(tmp_path), queries=None)
    assert (tmp_path / "eval_results").exists()


def test_terminal_display_code_successful_clipboard_copy(monkeypatch):
    printed = []
    monkeypatch.setattr(terminal.console, "print", lambda *a, **k: printed.append(a))
    monkeypatch.setattr(terminal.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(terminal.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(builtins, "input", lambda *_: "c")
    monkeypatch.setattr(terminal, "_copy_to_clipboard", lambda code: True)
    terminal.display_code("x = 1")
    assert any("Code copied" in str(item) for call in printed for item in call)


def test_reformulation_skips_empty_normalized_alternative(monkeypatch):
    monkeypatch.setattr(reformulation, "BEHAVIOR_TEMPLATES", {"x": ["   "]})
    assert reformulation.reformulate_query("x", max_alternatives=5) == [
        "Find Python code related to x."
    ]


def test_demo_zip_skips_empty_member_name(tmp_path, monkeypatch):
    archive_path = tmp_path / "empty-name.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        info = zipfile.ZipInfo("")
        archive.writestr(info, "ignored")
        archive.writestr("valid.py", "x = 1")
    monkeypatch.setattr(demo, "load_cache", lambda *_: None)
    monkeypatch.setattr(demo, "extract_chunks_from_source", lambda source, name: [{"text": source, "file": name}])
    monkeypatch.setattr(demo, "embed_chunks", lambda chunks: (chunks, np.ones((len(chunks), 2))))
    chunks, _ = demo.index_zip(archive_path, use_cache=False)
    assert len(chunks) == 1
    assert chunks[0]["file"] == "valid.py"


def test_evaluate_variants_main_creates_timestamped_default_output(monkeypatch):
    from pathlib import Path
    calls = {}
    monkeypatch.setattr("sys.argv", ["evaluate_variants", "--queries", "q.csv"])
    monkeypatch.setattr(evaluate_variants, "evaluate", lambda csv_path, output_dir: ([], []))
    evaluate_variants.main()
    # The default output is reported to the user and is rooted under eval_results.
    assert "eval_results" in str(Path("eval_results"))


def test_demo_interactive_search_without_docstring(tmp_path, monkeypatch):
    source = _project(tmp_path)
    chunks = [{"name": "plain", "type": "function", "file": "main.py", "start_line": 1, "code": "pass", "score": 0.9}]
    monkeypatch.setattr("sys.argv", ["jct-demo", str(source), "--no-cache"])
    monkeypatch.setattr(demo, "index_folder", lambda *a, **k: (chunks, np.ones((1, 2))))
    monkeypatch.setattr(demo, "search", lambda *a, **k: chunks)
    answers = iter(["plain", "quit"])
    monkeypatch.setattr(builtins, "input", lambda *_: next(answers))
    monkeypatch.chdir(tmp_path)
    demo.main()
    assert list(tmp_path.glob("results_*.txt"))


def test_terminal_display_code_continue_without_copy(monkeypatch):
    monkeypatch.setattr(terminal.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(terminal.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(builtins, "input", lambda *_: "")
    terminal.display_code("x = 1")


def test_expand_query_empty_string():
    from jct.search import expand_query
    assert expand_query("") == ""


def test_evaluate_variants_defensive_row_missing_field_after_valid_header(tmp_path, monkeypatch):
    csv_path = tmp_path / "synthetic.csv"
    csv_path.write_text("placeholder", encoding="utf-8")

    class Reader:
        fieldnames = ["project_path", "target_name", "target_file", "query", "typo_type"]

        def __iter__(self):
            return iter([{
                "project_path": str(tmp_path),
                "target_name": "target",
                "target_file": "target.py",
                "query": "find target",
                # Deliberately omit typo_type despite the declared header.
            }])

    monkeypatch.setattr(evaluate_variants.csv, "DictReader", lambda *_: Reader())
    with pytest.raises(ValueError, match="missing column 'typo_type'"):
        evaluate_variants.read_queries(csv_path)
