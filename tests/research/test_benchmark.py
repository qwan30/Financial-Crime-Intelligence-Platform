from __future__ import annotations

import numpy as np
import pytest

from research.benchmark import (
    evaluate_scores,
    expected_calibration_error,
    permutation_p_value,
    reliability_bins,
    stable_rank,
)


def test_stable_rank_uses_input_order_for_ties() -> None:
    assert stable_rank(np.array([0.5, 0.9, 0.9, 0.1])).tolist() == [1, 2, 0, 3]


def test_reliability_and_ece_are_bounded() -> None:
    labels = np.array([0, 1, 0, 1], dtype=np.int64)
    scores = np.array([0.1, 0.9, 0.2, 0.8], dtype=np.float64)
    bins = reliability_bins(labels, scores)
    assert sum(int(row["count"]) for row in bins) == 4
    assert 0.0 <= expected_calibration_error(labels, scores) <= 1.0


def test_evaluate_scores_reports_cost_and_reliability() -> None:
    labels = np.array([1, 0, 1, 0], dtype=np.int64)
    scores = np.array([0.9, 0.8, 0.2, 0.1], dtype=np.float64)
    result = evaluate_scores(labels, scores, alert_budget=2, false_negative_cost=10.0)
    assert result["precision_at_k"] == pytest.approx(0.5)
    assert result["recall_at_k"] == pytest.approx(0.5)
    assert result["false_negative_cost"] == pytest.approx(11.0)
    assert result["reliability"]


def test_permutation_p_value_is_reproducible() -> None:
    labels = np.array([0, 1, 0, 1, 1], dtype=np.int64)
    scores = np.array([0.1, 0.8, 0.2, 0.7, 0.6], dtype=np.float64)
    first = permutation_p_value(labels, scores, repetitions=25, seed=7)
    second = permutation_p_value(labels, scores, repetitions=25, seed=7)
    assert first == second
    assert 0.0 <= first["p_value"] <= 1.0
