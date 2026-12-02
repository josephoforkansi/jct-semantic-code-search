"""Tests for evaluation metrics and dataset helper behavior."""
from pathlib import Path

import pytest

from jct import evaluate, evaluate_variants, generate_dataset


def test_precision_at_k_counts_relevant_results():
    results = [{"file": "a.py"}, {"file": "b.py"}, {"file": "c.py"}]
    assert evaluate.precision_at_k(results, {"a.py", "c.py"}, k=3) == pytest.approx(2 / 3)


def test_precision_at_k_returns_zero_without_ground_truth():
    assert evaluate.precision_at_k([{"file": "a.py"}], set(), 1) == 0.0


def test_ndcg_at_k_rewards_relevant_early_results():
    results = [{"file": "a.py"}, {"file": "x.py"}, {"file": "b.py"}]
    assert 0 < evaluate.ndcg_at_k(results, {"a.py", "b.py"}, 3) <= 1


def test_ndcg_at_k_returns_zero_without_ground_truth():
    assert evaluate.ndcg_at_k([], set(), 5) == 0.0


def test_success_rate_at_one_handles_empty_and_hit():
    assert evaluate.success_rate_at_1([], {"a.py"}) == 0.0
    assert evaluate.success_rate_at_1([{"file": "a.py"}], {"a.py"}) == 1.0


def test_get_ground_truth_files_only_returns_100_level(tmp_path):
    (tmp_path / "file_handling_100_0.py").touch()
    (tmp_path / "file_handling_50_0.py").touch()
    assert evaluate.get_ground_truth_files(tmp_path) == ["file_handling_100_0.py"]


def test_normalize_path_normalizes_separators_and_case():
    assert evaluate_variants.normalize_path("SRC\\Utils\\FILE.PY") == "src/utils/file.py"


def test_matches_target_accepts_exact_and_suffix_paths():
    assert evaluate_variants.matches_target({"name": "main", "file": "src/main.py"}, "main", "main.py")
    assert not evaluate_variants.matches_target({"name": "other", "file": "src/other.py"}, "main", "main.py")


def test_rank_metrics_for_found_and_missing_targets():
    assert evaluate_variants.precision_at_k(2, 5) == pytest.approx(0.2)
    assert evaluate_variants.precision_at_k(None, 5) == 0.0
    assert evaluate_variants.success_at_k(3, 5) == 1.0
    assert evaluate_variants.success_at_k(None, 5) == 0.0
    assert evaluate_variants.reciprocal_rank(4) == 0.25
    assert evaluate_variants.reciprocal_rank(None) == 0.0


def test_find_target_rank_returns_first_match():
    results = [{"name": "other", "file": "x.py"}, {"name": "main", "file": "src/main.py"}]
    assert evaluate_variants.find_target_rank(results, "main", "src/main.py") == 2
    assert evaluate_variants.find_target_rank(results, "missing", "missing.py") is None


def test_add_noise_preserves_string_and_adds_comment_when_selected(monkeypatch):
    monkeypatch.setattr(generate_dataset.random, "randint", lambda a, b: 1)
    monkeypatch.setattr(generate_dataset.random, "choice", lambda choices: choices[-1])
    result = generate_dataset.add_noise("def f():\n    return 1\n")
    assert result.endswith("# extra comment")


def test_generate_files_writes_requested_count(tmp_path, monkeypatch):
    monkeypatch.setattr(generate_dataset, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(generate_dataset.random, "choice", lambda choices: choices[0])
    generate_dataset.generate_files(100, ["value = 1"], 3)
    assert sorted(p.name for p in tmp_path.glob("*.py")) == [
        "file_handling_100_0.py", "file_handling_100_1.py", "file_handling_100_2.py"
    ]


def test_run_evaluation_returns_when_no_chunks(tmp_path, monkeypatch):
    monkeypatch.setattr(evaluate, "extract_chunks", lambda path: [])
    monkeypatch.setattr(evaluate, "embed_texts", lambda texts: pytest.fail("must not embed"))
    assert evaluate.run_evaluation(str(tmp_path), queries=["query"]) is None


def test_run_evaluation_writes_json_and_csv(tmp_path, monkeypatch):
    source = tmp_path / "benchmarks"
    source.mkdir()
    (source / "file_100_0.py").write_text("def safe(): return 1", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(evaluate, "extract_chunks", lambda path: [{"text": "safe", "file": path.name}])
    monkeypatch.setattr(evaluate, "embed_texts", lambda texts: [[1.0, 0.0]])
    monkeypatch.setattr(evaluate, "search", lambda *a, **k: [{"score": 0.9, "file": "file_100_0.py", "name": "safe", "start_line": 1}])
    evaluate.run_evaluation(str(source), queries=["safe file read"])
    output_dirs = list((tmp_path / "eval_results").iterdir())
    assert len(output_dirs) == 1
    assert (output_dirs[0] / "full_results.json").is_file()
    assert (output_dirs[0] / "summary.csv").is_file()


def test_run_evaluation_handles_no_ground_truth(tmp_path, monkeypatch, capsys):
    source = tmp_path / "benchmarks"
    source.mkdir()
    (source / "ordinary.py").write_text("def f(): return 1", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(evaluate, "extract_chunks", lambda path: [{"text": "f", "file": path.name}])
    monkeypatch.setattr(evaluate, "embed_texts", lambda texts: [[1.0]])
    monkeypatch.setattr(evaluate, "search", lambda *a, **k: [])
    evaluate.run_evaluation(str(source), queries=["query"])
    assert "No ground truth" in capsys.readouterr().out


def test_read_queries_validates_and_reads_csv(tmp_path):
    csv_path = tmp_path / "queries.csv"
    project = tmp_path / "project"
    project.mkdir()
    csv_path.write_text(
        "project_path,target_name,target_file,query,typo_type\n"
        f"{project},reader,main.py,find reader,none\n",
        encoding="utf-8",
    )
    rows = evaluate_variants.read_queries(csv_path)
    assert rows[0]["target_name"] == "reader"
    assert rows[0]["query"] == "find reader"


def test_read_queries_rejects_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        evaluate_variants.read_queries(tmp_path / "missing.csv")


def test_read_queries_rejects_missing_columns(tmp_path):
    csv_path = tmp_path / "queries.csv"
    csv_path.write_text("query,target_name\nfind,reader\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Missing CSV columns"):
        evaluate_variants.read_queries(csv_path)


def test_read_queries_rejects_empty_required_values(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    csv_path = tmp_path / "queries.csv"
    csv_path.write_text(
        "project_path,target_name,target_file,query,typo_type\n"
        f"{project},reader,main.py,,none\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="must not be empty"):
        evaluate_variants.read_queries(csv_path)


def test_read_queries_rejects_nonexistent_project(tmp_path):
    csv_path = tmp_path / "queries.csv"
    csv_path.write_text(
        "project_path,target_name,target_file,query,typo_type\n"
        "missing,reader,main.py,find reader,none\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="project directory does not exist"):
        evaluate_variants.read_queries(csv_path)


def test_read_queries_rejects_header_only_csv(tmp_path):
    csv_path = tmp_path / "queries.csv"
    csv_path.write_text("project_path,target_name,target_file,query,typo_type\n", encoding="utf-8")
    with pytest.raises(ValueError, match="contains no query rows"):
        evaluate_variants.read_queries(csv_path)


def test_evaluate_variants_writes_detailed_and_summary_outputs(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    csv_path = tmp_path / "queries.csv"
    csv_path.write_text(
        "project_path,target_name,target_file,query,typo_type\n"
        f"{project},reader,main.py,find reader,none\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(evaluate_variants, "index_folder", lambda path: ([{"name": "reader"}], object()))
    monkeypatch.setattr(evaluate_variants, "search", lambda *a, **k: [{"name": "reader", "file": "main.py", "score": 0.9}])
    detailed, summary = evaluate_variants.evaluate(csv_path, tmp_path / "out")
    assert len(detailed) == len(evaluate_variants.VARIANTS)
    assert len(summary) == len(evaluate_variants.VARIANTS)
    assert (tmp_path / "out" / "query_results.csv").is_file()
    assert (tmp_path / "out" / "summary.csv").is_file()


def test_evaluate_variants_rejects_project_with_no_chunks(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    csv_path = tmp_path / "queries.csv"
    csv_path.write_text(
        "project_path,target_name,target_file,query,typo_type\n"
        f"{project},reader,main.py,find reader,none\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(evaluate_variants, "index_folder", lambda path: ([], None))
    with pytest.raises(ValueError, match="No code chunks"):
        evaluate_variants.evaluate(csv_path, tmp_path / "out")
