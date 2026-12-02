"""Tests for the package's default configuration constants."""

from jct import config


def test_default_model_and_search_parameters_are_stable():
    assert config.MODEL_NAME == "all-MiniLM-L6-v2"
    assert config.TOP_K == 5
    assert config.MIN_SCORE == 0.5
