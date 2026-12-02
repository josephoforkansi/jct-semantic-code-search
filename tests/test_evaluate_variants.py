"""Tests for evaluation helpers used by the query-variant benchmark."""

import csv
from pathlib import Path

import pytest

from jct.evaluate_variants import (
    find_target_rank,
    matches_target,
    normalize_path,
    precision_at_k,
    reciprocal_rank,
    read_queries,
    success_at_k,
)


def test_normalize_path_handles_windows_separators_and_case():
    assert normalize_path(r"SRC\Helpers\FILE.py") == "src/helpers/file.py"


def test_matches_target_uses_name_and_relative_file_path():
    result = {"name": "Read_File", "file": "project/src/readers.py"}

    assert matches_target(result, "read_file", "src/readers.py")
    assert not matches_target(result, "different_name", "src/readers.py")
    assert not matches_target(result, "read_file", "src/other.py")


def test_find_target_rank_returns_one_based_position_or_none():
    results = [
        {"name": "other", "file": "src/a.py"},
        {"name": "target", "file": "src/b.py"},
    ]

    assert find_target_rank(results, "target", "src/b.py") == 2
    assert find_target_rank(results, "missing", "src/b.py") is None


def test_single_target_metrics_respect_cutoffs():
    assert precision_at_k(2, 5) == 0.2
    assert precision_at_k(None, 5) == 0.0
    assert success_at_k(5, 5) == 1.0
    assert success_at_k(6, 5) == 0.0
    assert reciprocal_rank(2, 5) == 0.5
    assert reciprocal_rank(6, 5) == 0.0


def test_read_queries_validates_and_returns_rows(tmp_path: Path):
    project = tmp_path / "project"
    project.mkdir()
    csv_path = tmp_path / "queries.csv"

    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["project_path", "target_name", "target_file", "query", "typo_type"],
        )
        writer.writeheader()
        writer.writerow({
            "project_path": str(project),
            "target_name": "target",
            "target_file": "src/target.py",
            "query": "find the target behavior",
            "typo_type": "none",
        })

    rows = read_queries(csv_path)

    assert len(rows) == 1
    assert rows[0]["target_name"] == "target"


def test_read_queries_rejects_missing_file_and_invalid_headers(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        read_queries(tmp_path / "missing.csv")

    invalid = tmp_path / "invalid.csv"
    invalid.write_text("query,target_name\nfind code,target\n", encoding="utf-8")

    with pytest.raises(ValueError, match="Missing CSV columns"):
        read_queries(invalid)
