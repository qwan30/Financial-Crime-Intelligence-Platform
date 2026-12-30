from __future__ import annotations

import numpy as np
import pytest

from fincrime.monitoring.elliptic import (
    assess_data_quality,
    build_snapshot,
    feature_drift_report,
    label_delay_report,
    ranking_stability_report,
)


def test_quality_report_quarantines_duplicates_nonfinite_and_unknown_labels() -> None:
    report = assess_data_quality(
        ["a", "a", "c"],
        np.array([[1.0, 2.0], [np.nan, 3.0], [4.0, 5.0]]),
        np.array([0, 2, 1]),
    )
    assert report.passed is False
    assert report.duplicate_id_count == 1
    assert report.non_finite_value_count == 1
    assert report.unknown_label_count == 1
    assert report.valid_row_count == 1


def test_drift_and_action_recommendation() -> None:
    baseline = np.arange(100, dtype=np.float64).reshape(50, 2)
    current = baseline + 50.0
    drift = feature_drift_report(baseline, current, ("f0", "f1"))
    quality = assess_data_quality([str(i) for i in range(50)], baseline, np.tile([0, 1], 25))
    delay = label_delay_report(np.arange(50, dtype=np.float64), np.arange(50, dtype=np.float64) + 1)
    stability = ranking_stability_report(
        [str(i) for i in range(50)],
        np.arange(50, dtype=np.float64),
        np.arange(50, dtype=np.float64),
        top_k=10,
    )
    snapshot = build_snapshot(quality, drift, delay, stability)
    assert drift.drifted_features
    assert snapshot.recommendation.action in {"RETRAIN", "ROLLBACK"}


def test_label_delay_rejects_invalid_order_and_reports_quantiles() -> None:
    report = label_delay_report(
        np.array([1.0, 2.0, 3.0]),
        np.array([2.0, 1.0, np.nan]),
    )
    assert report.invalid_order_count == 1
    assert report.labelled_count == 1
    assert report.median_delay == 1.0
    assert report.p95_delay == 1.0


def test_stability_requires_finite_matching_scores() -> None:
    with pytest.raises(ValueError, match="finite"):
        ranking_stability_report(
            ["a", "b"], np.array([0.1, np.nan]), np.array([0.1, 0.2]), top_k=1
        )
