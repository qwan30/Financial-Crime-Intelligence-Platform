"""Temporal benchmark for the downloaded Elliptic transaction graph.

The benchmark keeps future-derived feature groups explicit. Results using those
columns are labelled as an upper bound and are never treated as real-time model
evidence.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from time import perf_counter
from typing import Any

import lightgbm as lgb
import numpy as np
from numpy.typing import NDArray

from fincrime.evaluation.detection import fit_score_calibrator
from fincrime.training.baselines import fit_lightgbm, fit_logistic, predict_scores
from research.benchmark import evaluate_scores

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]

# Elliptic's numeric columns are f1..f166. The current Kaggle description
# identifies address history f23..f94 and forward-neighbour f131..f166 as
# containing future activity.
FUTURE_FEATURE_RANGES: tuple[tuple[int, int], ...] = ((22, 94), (130, 166))


@dataclass(frozen=True)
class TemporalSplit:
    train: IntArray
    calibration: IntArray
    test: IntArray


def realtime_feature_mask(feature_count: int) -> NDArray[np.bool_]:
    """Return a mask excluding documented future-derived Elliptic features."""
    if feature_count <= 0:
        raise ValueError("feature_count must be positive")
    mask = np.ones(feature_count, dtype=bool)
    for start, stop in FUTURE_FEATURE_RANGES:
        if start < feature_count:
            mask[start : min(stop, feature_count)] = False
    return mask


def temporal_split(
    time_steps: IntArray,
    labels: IntArray,
    *,
    train_fraction: float = 0.60,
    calibration_fraction: float = 0.20,
    train_last_step: int | None = None,
    calibration_last_step: int | None = None,
) -> TemporalSplit:
    """Create disjoint chronological train, calibration and test indices."""
    times = np.asarray(time_steps, dtype=np.int64)
    y = np.asarray(labels, dtype=np.int64)
    if times.ndim != 1 or y.ndim != 1 or times.size != y.size:
        raise ValueError("time_steps and labels must be one-dimensional and equal length")
    if (train_last_step is None) != (calibration_last_step is None):
        raise ValueError("train_last_step and calibration_last_step must be provided together")
    if train_last_step is not None and calibration_last_step is not None:
        if not 0 < train_last_step < calibration_last_step < int(times.max()):
            raise ValueError("temporal boundaries must be ordered within the observed time range")
        train = np.flatnonzero(times <= train_last_step).astype(np.int64)
        calibration = np.flatnonzero(
            (times > train_last_step) & (times <= calibration_last_step)
        ).astype(np.int64)
        test = np.flatnonzero(times > calibration_last_step).astype(np.int64)
    else:
        if not 0.0 < train_fraction < 1.0 or not 0.0 < calibration_fraction < 1.0:
            raise ValueError("split fractions must be between zero and one")
        if train_fraction + calibration_fraction >= 1.0:
            raise ValueError("train and calibration fractions must leave a test cohort")
        unique_times = np.unique(times)
        if unique_times.size < 3:
            raise ValueError("at least three time steps are required")
        train_end = max(1, int(np.floor(unique_times.size * train_fraction)))
        calibration_end = max(train_end + 1, int(np.floor(unique_times.size * (train_fraction + calibration_fraction))))
        calibration_end = min(calibration_end, unique_times.size - 1)
        train = np.flatnonzero(times <= unique_times[train_end - 1]).astype(np.int64)
        calibration = np.flatnonzero(
            (times > unique_times[train_end - 1]) & (times <= unique_times[calibration_end - 1])
        ).astype(np.int64)
        test = np.flatnonzero(times > unique_times[calibration_end - 1]).astype(np.int64)
    if not train.size or not calibration.size or not test.size:
        raise ValueError("temporal split produced an empty cohort")
    for name, indices in (("train", train), ("calibration", calibration), ("test", test)):
        if np.unique(y[indices]).tolist() != [0, 1]:
            raise ValueError(f"{name} cohort must contain both labelled classes")
    return TemporalSplit(train=train, calibration=calibration, test=test)


def entity_holdout_split(
    group_ids: Sequence[str],
    labels: IntArray,
    *,
    train_fraction: float = 0.60,
    calibration_fraction: float = 0.20,
    seed: int = 20261230,
) -> TemporalSplit:
    """Split disjoint entity groups into train, calibration and test cohorts.

    Group IDs must represent an entity or a leakage-safe proxy such as a graph
    connected component. Rows from one group never cross a cohort boundary.
    """
    groups = np.asarray(group_ids, dtype=str)
    y = np.asarray(labels, dtype=np.int64)
    if groups.ndim != 1 or y.ndim != 1 or groups.size != y.size:
        raise ValueError("group_ids and labels must be one-dimensional and equal length")
    if not 0.0 < train_fraction < 1.0 or not 0.0 < calibration_fraction < 1.0:
        raise ValueError("split fractions must be between zero and one")
    if train_fraction + calibration_fraction >= 1.0:
        raise ValueError("train and calibration fractions must leave a test cohort")
    unique_groups = np.unique(groups)
    if unique_groups.size < 3:
        raise ValueError("at least three entity groups are required")
    rng = np.random.default_rng(seed)
    shuffled = unique_groups[rng.permutation(unique_groups.size)]
    train_end = max(1, int(np.floor(unique_groups.size * train_fraction)))
    calibration_end = max(train_end + 1, int(np.floor(unique_groups.size * (train_fraction + calibration_fraction))))
    calibration_end = min(calibration_end, unique_groups.size - 1)
    cohorts = (
        shuffled[:train_end],
        shuffled[train_end:calibration_end],
        shuffled[calibration_end:],
    )
    indices = tuple(np.flatnonzero(np.isin(groups, cohort)).astype(np.int64) for cohort in cohorts)
    if any(not cohort.size for cohort in indices):
        raise ValueError("entity holdout produced an empty cohort")
    for name, cohort in zip(("train", "calibration", "test"), indices, strict=True):
        if np.unique(y[cohort]).tolist() != [0, 1]:
            raise ValueError(f"{name} cohort must contain both labelled classes")
    return TemporalSplit(train=indices[0], calibration=indices[1], test=indices[2])


def _validate_inputs(
    features: FloatArray, labels: IntArray, time_steps: IntArray
) -> tuple[FloatArray, IntArray, IntArray]:
    x = np.asarray(features, dtype=np.float64)
    y = np.asarray(labels)
    t = np.asarray(time_steps)
    if x.ndim != 2 or y.ndim != 1 or t.ndim != 1 or x.shape[0] != y.size or y.size != t.size:
        raise ValueError("features, labels and time_steps have incompatible shapes")
    if not np.all(np.isfinite(x)):
        raise ValueError("features must contain finite values")
    if np.issubdtype(y.dtype, np.bool_):
        raise ValueError("labels must be binary integers")
    y_float = y.astype(np.float64)
    if not np.all(np.isfinite(y_float)) or np.any((y_float != 0) & (y_float != 1)):
        raise ValueError("labels must contain only 0 and 1")
    y_int = y_float.astype(np.int64)
    t_int = t.astype(np.int64)
    return x, y_int, t_int


def _graph_degree(
    node_ids: NDArray[np.int64],
    node_times: IntArray,
    edge_source: NDArray[np.int64] | None,
    edge_target: NDArray[np.int64] | None,
) -> FloatArray:
    degrees = np.zeros(node_ids.size, dtype=np.float64)
    if edge_source is None or edge_target is None:
        return degrees
    lookup = {int(node_id): index for index, node_id in enumerate(node_ids.tolist())}
    for source, target in zip(edge_source.tolist(), edge_target.tolist(), strict=True):
        source_index = lookup.get(int(source))
        target_index = lookup.get(int(target))
        if source_index is None or target_index is None:
            continue
        edge_visible_at = max(int(node_times[source_index]), int(node_times[target_index]))
        if edge_visible_at <= int(node_times[source_index]):
            degrees[source_index] += 1.0
        if edge_visible_at <= int(node_times[target_index]):
            degrees[target_index] += 1.0
    return degrees


def _p95_latency(model: Any, x: FloatArray, repeats: int = 20) -> float:
    samples: list[float] = []
    for _ in range(repeats):
        started = perf_counter()
        model.predict_proba(x)
        samples.append((perf_counter() - started) * 1000.0)
    return float(np.quantile(samples, 0.95))


def benchmark_elliptic(
    features: FloatArray,
    labels: IntArray,
    time_steps: IntArray,
    *,
    alert_budget: int = 100,
    node_ids: NDArray[np.int64] | None = None,
    edge_source: NDArray[np.int64] | None = None,
    edge_target: NDArray[np.int64] | None = None,
    include_future_features: bool = False,
    run_ranker: bool = False,
    train_last_step: int | None = None,
    calibration_last_step: int | None = None,
    seed: int = 20261230,
) -> dict[str, Any]:
    """Run rules, calibrated LightGBM and Logistic Regression on temporal data."""
    x, y, t = _validate_inputs(features, labels, time_steps)
    split = temporal_split(
        t,
        y,
        train_last_step=train_last_step,
        calibration_last_step=calibration_last_step,
    )
    mask = np.ones(x.shape[1], dtype=bool) if include_future_features else realtime_feature_mask(x.shape[1])
    x_model = x[:, mask]
    if node_ids is None:
        node_ids = np.arange(x.shape[0], dtype=np.int64)
    degree = _graph_degree(node_ids, t, edge_source, edge_target)
    hybrid_x = np.column_stack((x_model, np.log1p(degree)))
    test_y = y[split.test]
    train_x = hybrid_x[split.train]
    calibration_x = hybrid_x[split.calibration]
    test_x = hybrid_x[split.test]
    methods: dict[str, dict[str, Any]] = {}

    rule_train_raw = np.mean(np.abs(train_x[:, : min(8, train_x.shape[1])]), axis=1)
    rule_raw = np.mean(np.abs(test_x[:, : min(8, test_x.shape[1])]), axis=1)
    rule_scores = (rule_raw - rule_train_raw.min()) / max(
        1e-12, rule_train_raw.max() - rule_train_raw.min()
    )
    rule_scores = np.clip(rule_scores, 0.0, 1.0)
    methods["rules"] = evaluate_scores(test_y, rule_scores, alert_budget=alert_budget)

    for name, fit_fn in (("lightgbm", fit_lightgbm), ("logistic", fit_logistic)):
        model = fit_fn(train_x, y[split.train], seed=seed)
        calibration_scores = predict_scores(model, calibration_x)
        calibrator = fit_score_calibrator(calibration_scores, y[split.calibration])
        scores = np.asarray(calibrator.transform(predict_scores(model, test_x)), dtype=np.float64)
        result = evaluate_scores(test_y, scores, alert_budget=alert_budget)
        result["p95_inference_latency_ms"] = _p95_latency(model, test_x)
        result["calibrated"] = True
        methods[name] = result

    if run_ranker:
        ranker = lgb.LGBMRanker(
            objective="lambdarank",
            n_estimators=100,
            learning_rate=0.05,
            random_state=seed,
            verbosity=-1,
        )
        ranker.fit(train_x, y[split.train], group=[len(split.train)])
        rank_scores = np.asarray(ranker.predict(test_x), dtype=np.float64)
        rank_scores -= float(rank_scores.min())
        rank_scores /= max(1e-12, float(rank_scores.max()))
        methods["lightgbm_ranker"] = evaluate_scores(
            test_y, rank_scores, alert_budget=alert_budget
        )
        methods["lightgbm_ranker"]["calibrated"] = False

    return {
        "dataset": "elliptic-bitcoin-v1",
        "evaluation_status": "EXPLORATORY_ONLY",
        "auto_disposition": False,
        "claim_scope": (
            "temporal anonymized crypto transaction ranking only; not bank AML production evidence"
        ),
        "feature_policy": "all_features_upper_bound" if include_future_features else "realtime_safe_subset",
        "future_feature_warning": bool(include_future_features),
        "graph_feature_policy": (
            "temporal_snapshot_degree_proxy" if edge_source is not None else "none"
        ),
        "split": {
            "train_size": int(split.train.size),
            "calibration_size": int(split.calibration.size),
            "test_size": int(split.test.size),
            "train_max_time": int(t[split.train].max()),
            "calibration_max_time": int(t[split.calibration].max()),
            "test_min_time": int(t[split.test].min()),
            "explicit_boundaries": train_last_step is not None,
        },
        "methods": methods,
    }


def benchmark_entity_holdout(
    features: FloatArray,
    labels: IntArray,
    group_ids: Sequence[str],
    *,
    alert_budget: int = 100,
    seed: int = 20261230,
) -> dict[str, Any]:
    """Evaluate calibrated baselines on a group-disjoint exploratory holdout."""
    x, y, _ = _validate_inputs(features, labels, np.arange(len(labels), dtype=np.int64))
    split = entity_holdout_split(group_ids, y, seed=seed)
    model_x = x[:, realtime_feature_mask(x.shape[1])]
    test_y = y[split.test]
    methods: dict[str, dict[str, Any]] = {}
    rule_train = np.mean(np.abs(model_x[split.train, : min(8, model_x.shape[1])]), axis=1)
    rule_test = np.mean(np.abs(model_x[split.test, : min(8, model_x.shape[1])]), axis=1)
    rule_scores = np.clip(
        (rule_test - rule_train.min()) / max(1e-12, rule_train.max() - rule_train.min()), 0.0, 1.0
    )
    methods["rules"] = evaluate_scores(test_y, rule_scores, alert_budget=alert_budget)
    for name, fit_fn in (("lightgbm", fit_lightgbm), ("logistic", fit_logistic)):
        model = fit_fn(model_x[split.train], y[split.train], seed=seed)
        calibrator = fit_score_calibrator(
            predict_scores(model, model_x[split.calibration]), y[split.calibration]
        )
        scores = np.asarray(calibrator.transform(predict_scores(model, model_x[split.test])), dtype=np.float64)
        result = evaluate_scores(test_y, scores, alert_budget=alert_budget)
        result["calibrated"] = True
        methods[name] = result
    groups = np.asarray(group_ids, dtype=str)
    return {
        "dataset": "elliptic-bitcoin-v1",
        "evaluation_status": "EXPLORATORY_ONLY",
        "auto_disposition": False,
        "claim_scope": "group-disjoint crypto transaction holdout; not bank AML production evidence",
        "split_mode": "entity_disjoint_holdout_proxy",
        "group_overlap": {
            "train_calibration": bool(np.intersect1d(groups[split.train], groups[split.calibration]).size),
            "train_test": bool(np.intersect1d(groups[split.train], groups[split.test]).size),
            "calibration_test": bool(np.intersect1d(groups[split.calibration], groups[split.test]).size),
        },
        "split": {
            "train_size": int(split.train.size),
            "calibration_size": int(split.calibration.size),
            "test_size": int(split.test.size),
            "train_groups": int(np.unique(groups[split.train]).size),
            "calibration_groups": int(np.unique(groups[split.calibration]).size),
            "test_groups": int(np.unique(groups[split.test]).size),
        },
        "methods": methods,
    }
