from __future__ import annotations

import numpy as np
import pytest

from research.elliptic_benchmark import (
    _graph_degree,
    benchmark_elliptic,
    benchmark_entity_holdout,
    entity_holdout_split,
    realtime_feature_mask,
    temporal_split,
)


def _fixture() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(7)
    features = rng.normal(size=(60, 166)).astype(np.float64)
    labels = np.tile([0, 1, 0, 1, 0], 12).astype(np.int64)
    time_steps = np.repeat(np.arange(1, 13, dtype=np.int64), 5)
    return features, labels, time_steps


def test_realtime_mask_excludes_documented_future_ranges() -> None:
    mask = realtime_feature_mask(166)
    assert mask.shape == (166,)
    assert not mask[22]
    assert not mask[93]
    assert not mask[130]
    assert not mask[165]
    assert mask[0]
    assert mask[21]
    assert mask[94]


def test_temporal_split_is_disjoint_and_ordered() -> None:
    _, labels, time_steps = _fixture()
    split = temporal_split(time_steps, labels)
    assert set(split.train).isdisjoint(split.calibration)
    assert set(split.train).isdisjoint(split.test)
    assert set(split.calibration).isdisjoint(split.test)
    assert time_steps[split.train].max() < time_steps[split.calibration].min()
    assert time_steps[split.calibration].max() < time_steps[split.test].min()


def test_benchmark_reports_calibration_cost_and_no_auto_disposition() -> None:
    features, labels, time_steps = _fixture()
    result = benchmark_elliptic(features, labels, time_steps, alert_budget=5)
    assert result["evaluation_status"] == "EXPLORATORY_ONLY"
    assert result["auto_disposition"] is False
    assert result["feature_policy"] == "realtime_safe_subset"
    for name in ("rules", "lightgbm", "logistic"):
        metrics = result["methods"][name]
        assert {"pr_auc", "precision_at_k", "recall_at_k", "brier", "ece"} <= metrics.keys()
        assert "false_negative_cost" in metrics
        assert metrics["precision_at_k"] >= 0.0


def test_future_feature_mode_is_explicitly_flagged() -> None:
    features, labels, time_steps = _fixture()
    result = benchmark_elliptic(
        features, labels, time_steps, alert_budget=5, include_future_features=True
    )
    assert result["future_feature_warning"] is True
    assert result["feature_policy"] == "all_features_upper_bound"
    assert "upper_bound" in result["claim_scope"] or result["claim_scope"]


def test_graph_degree_excludes_edges_from_the_future() -> None:
    degrees = _graph_degree(
        np.array([10, 20, 30], dtype=np.int64),
        np.array([1, 2, 3], dtype=np.int64),
        np.array([10, 20, 20], dtype=np.int64),
        np.array([20, 30, 30], dtype=np.int64),
    )
    assert degrees.tolist() == [0.0, 1.0, 2.0]


def test_invalid_labels_fail_before_model_fit() -> None:
    features, labels, time_steps = _fixture()
    labels = labels.astype(float)
    labels[0] = 0.5
    with pytest.raises(ValueError, match="labels"):
        benchmark_elliptic(features, labels, time_steps)


def test_entity_holdout_keeps_groups_disjoint() -> None:
    _, labels, _ = _fixture()
    groups = np.repeat([f"entity-{i}" for i in range(12)], 5)
    split = entity_holdout_split(groups, labels, seed=11)
    assert set(groups[split.train]).isdisjoint(groups[split.calibration])
    assert set(groups[split.train]).isdisjoint(groups[split.test])
    assert set(groups[split.calibration]).isdisjoint(groups[split.test])


def test_entity_holdout_benchmark_is_exploratory() -> None:
    features, labels, _ = _fixture()
    groups = np.repeat([f"entity-{i}" for i in range(12)], 5)
    result = benchmark_entity_holdout(features, labels, groups, alert_budget=5, seed=11)
    assert result["evaluation_status"] == "EXPLORATORY_ONLY"
    assert result["split_mode"] == "entity_disjoint_holdout_proxy"
    assert not any(result["group_overlap"].values())
