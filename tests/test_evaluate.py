"""Tests for the core retrieval evaluation metrics."""

from pathlib import Path

from jct.evaluate import (
    get_ground_truth_files,
    ndcg_at_k,
    precision_at_k,
    success_rate_at_1,
)


def test_precision_at_k_counts_relevant_files_in_top_k():
    results = [
        {"file": "relevant_a.py"},
        {"file": "unrelated.py"},
        {"file": "relevant_b.py"},
    ]

    assert precision_at_k(results, {"relevant_a.py", "relevant_b.py"}, 3) == 2 / 3


def test_precision_at_k_returns_zero_without_ground_truth():
    assert precision_at_k([{"file": "a.py"}], set(), 1) == 0.0


def test_ndcg_at_k_rewards_relevant_results_near_the_top():
    relevant = {"a.py", "b.py"}
    best = [{"file": "a.py"}, {"file": "b.py"}, {"file": "other.py"}]
    worst = [{"file": "other.py"}, {"file": "a.py"}, {"file": "b.py"}]

    assert ndcg_at_k(best, relevant, 3) == 1.0
    assert 0.0 < ndcg_at_k(worst, relevant, 3) < 1.0


def test_ndcg_at_k_returns_zero_without_ground_truth():
    assert ndcg_at_k([{"file": "a.py"}], set(), 1) == 0.0


def test_success_rate_at_one_checks_first_result():
    assert success_rate_at_1([{"file": "target.py"}], {"target.py"}) == 1.0
    assert success_rate_at_1([{"file": "other.py"}], {"target.py"}) == 0.0


def test_success_rate_at_one_handles_empty_inputs():
    assert success_rate_at_1([], {"target.py"}) == 0.0
    assert success_rate_at_1([{"file": "target.py"}], set()) == 0.0


def test_ground_truth_discovery_selects_100_level_generated_files(tmp_path: Path):
    (tmp_path / "file_handling_100_0.py").write_text("pass\n", encoding="utf-8")
    (tmp_path / "file_handling_50_0.py").write_text("pass\n", encoding="utf-8")
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "file_handling_100_1.py").write_text("pass\n", encoding="utf-8")

    assert set(get_ground_truth_files(tmp_path)) == {
        "file_handling_100_0.py",
        "file_handling_100_1.py",
    }
