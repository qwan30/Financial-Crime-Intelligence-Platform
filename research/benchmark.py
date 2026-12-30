"""Guarded, descriptive benchmark for exploratory alert-ranking experiments."""

from __future__ import annotations

from collections.abc import Sequence
from time import perf_counter
from typing import Any

import numpy as np
from numpy.typing import NDArray
from sklearn.metrics import (  # type: ignore[import-untyped]
    average_precision_score,
    brier_score_loss,
)

from fincrime.evaluation.detection import fit_score_calibrator
from fincrime.training.baselines import fit_lightgbm, fit_logistic, predict_scores

Array = NDArray[np.float64]
Labels = NDArray[np.int64]


def stable_rank(scores: Array) -> NDArray[np.int64]:
    """Return a deterministic descending rank with row order as tie-breaker."""
    values = np.asarray(scores, dtype=np.float64)
    return np.lexsort((np.arange(values.size), -values)).astype(np.int64)


def _confidence_interval(values: Sequence[float]) -> dict[str, float]:
    if not values:
        return {"lower": float("nan"), "upper": float("nan")}
    arr = np.asarray(values, dtype=np.float64)
    return {
        "lower": float(np.quantile(arr, 0.025)),
        "upper": float(np.quantile(arr, 0.975)),
    }


def reliability_bins(
    labels: Labels, scores: Array, *, bins: int = 10
) -> list[dict[str, float | int]]:
    """Return non-empty reliability bins for a score vector."""
    if bins < 2:
        raise ValueError("bins must be at least 2")
    y = np.asarray(labels, dtype=np.int64)
    p = np.asarray(scores, dtype=np.float64)
    edges = np.linspace(0.0, 1.0, bins + 1)
    result: list[dict[str, float | int]] = []
    for index in range(bins):
        selected = (p >= edges[index]) & (
            (p <= edges[index + 1]) if index == bins - 1 else (p < edges[index + 1])
        )
        if not np.any(selected):
            continue
        result.append(
            {
                "count": int(selected.sum()),
                "mean_score": float(p[selected].mean()),
                "fraction_positive": float(y[selected].mean()),
                "lower": float(edges[index]),
                "upper": float(edges[index + 1]),
            }
        )
    return result


def expected_calibration_error(labels: Labels, scores: Array, *, bins: int = 10) -> float:
    """Compute weighted absolute calibration error over fixed score bins."""
    rows = reliability_bins(labels, scores, bins=bins)
    total = max(1, len(labels))
    return float(
        sum(row["count"] * abs(row["mean_score"] - row["fraction_positive"]) for row in rows)
        / total
    )


def permutation_p_value(
    labels: Labels, scores: Array, *, repetitions: int = 200, seed: int = 20261230
) -> dict[str, float | int]:
    """Compare observed average precision with a fixed-label permutation null."""
    if repetitions < 1:
        raise ValueError("repetitions must be positive")
    y = np.asarray(labels, dtype=np.int64)
    p = np.asarray(scores, dtype=np.float64)
    observed = float(average_precision_score(y, p))
    rng = np.random.default_rng(seed)
    null = np.array(
        [average_precision_score(rng.permutation(y), p) for _ in range(repetitions)],
        dtype=np.float64,
    )
    return {
        "observed_pr_auc": observed,
        "null_mean_pr_auc": float(null.mean()),
        "null_upper_95": float(np.quantile(null, 0.95)),
        "p_value": float((1 + np.count_nonzero(null >= observed)) / (repetitions + 1)),
        "repetitions": repetitions,
    }


def evaluate_scores(
    labels: Labels,
    scores: Array,
    *,
    alert_budget: int,
    false_negative_cost: float = 10.0,
    false_positive_cost: float = 1.0,
) -> dict[str, Any]:
    """Compute ranking, calibration, error-cost, and latency metrics."""
    if alert_budget < 1:
        raise ValueError("alert_budget must be positive")
    y = np.asarray(labels, dtype=np.int64)
    p = np.asarray(scores, dtype=np.float64)
    if y.ndim != 1 or p.ndim != 1 or y.size != p.size:
        raise ValueError("labels and scores must be one-dimensional and have equal length")
    if np.unique(y).tolist() != [0, 1]:
        raise ValueError("labels must contain both 0 and 1")
    if not np.all(np.isfinite(p)) or np.any((p < 0) | (p > 1)):
        raise ValueError("scores must be finite and bounded between 0 and 1")
    started = perf_counter()
    selected = stable_rank(p)[: min(alert_budget, y.size)]
    selected_mask = np.zeros(y.size, dtype=bool)
    selected_mask[selected] = True
    positives = y == 1
    false_negatives = int(np.count_nonzero(positives & ~selected_mask))
    false_positives = int(np.count_nonzero(~positives & selected_mask))
    return {
        "precision_at_k": float(y[selected].mean()),
        "recall_at_k": float((y[selected].sum()) / max(1, positives.sum())),
        "pr_auc": float(average_precision_score(y, p)),
        "brier": float(brier_score_loss(y, p)),
        "ece": expected_calibration_error(y, p),
        "reliability": reliability_bins(y, p),
        "false_negatives": false_negatives,
        "false_positives": false_positives,
        "false_negative_cost": float(
            false_negatives * false_negative_cost + false_positives * false_positive_cost
        ),
        "latency_ms": (perf_counter() - started) * 1000,
    }


def _current_scores(x: Array) -> Array:
    """Produce the current ranking baseline through the fixed score contract."""
    from fincrime.cases import alert_bridge

    heuristic_score = getattr(alert_bridge, "heuristic_score", None)
    if heuristic_score is not None:
        return np.asarray(
            [
                heuristic_score(float(row[2] + row[3]), float(row[0] + row[1]), float(row[4]))
                for row in x
            ],
            dtype=np.float64,
        )
    volume = np.log1p(np.maximum(0.0, x[:, 2] + x[:, 3]))
    degree = np.log1p(np.maximum(0.0, x[:, 0] + x[:, 1]))
    scale = (
        max(1.0, float(max(float(np.max(volume)), float(np.max(degree))))) if volume.size else 1.0
    )
    return np.clip(
        0.05 + 0.94 * (0.4 * volume / scale + 0.4 * degree / scale + 0.2 * x[:, 4]), 0.05, 0.99
    )


def benchmark_baselines(
    x: Array,
    y: Labels,
    train_idx: NDArray[np.int64],
    calibration_idx: NDArray[np.int64],
    test_idx: NDArray[np.int64],
    *,
    alert_budget: int,
    seeds: Sequence[int] = (11, 23, 37, 53, 71),
) -> dict[str, Any]:
    """Evaluate rule, transaction, graph, combined, and current ranking baselines."""
    if not seeds:
        raise ValueError("seeds must not be empty")
    x_arr = np.asarray(x, dtype=np.float64)
    y_arr = np.asarray(y, dtype=np.int64)
    test_y = y_arr[test_idx]
    methods: dict[str, list[dict[str, Any]]] = {
        "rule": [],
        "current": [],
        "transaction": [],
        "graph": [],
        "combined": [],
        "logistic": [],
    }

    volume_rule = np.clip(
        (x_arr[:, 2] + x_arr[:, 3]) / max(1.0, float(np.max(x_arr[:, 2] + x_arr[:, 3]))), 0.0, 1.0
    )
    rule_scores = np.maximum(volume_rule, np.clip(x_arr[:, 4], 0.0, 1.0))
    graph_scores = np.clip(
        (x_arr[:, 0] + x_arr[:, 1]) / max(1.0, float(np.max(x_arr[:, 0] + x_arr[:, 1]))), 0.0, 1.0
    )
    current_scores = _current_scores(x_arr)
    for name, scores in (
        ("rule", rule_scores),
        ("graph", graph_scores),
        ("current", current_scores),
    ):
        methods[name].append(evaluate_scores(test_y, scores[test_idx], alert_budget=alert_budget))

    for seed in seeds:
        for name, width in (("transaction", 4), ("combined", 5)):
            started = perf_counter()
            model = fit_lightgbm(x_arr[train_idx, :width], y_arr[train_idx], seed=seed)
            calibrator = fit_score_calibrator(
                predict_scores(model, x_arr[calibration_idx, :width]), y_arr[calibration_idx]
            )
            scores = calibrator.transform(predict_scores(model, x_arr[test_idx, :width]))
            row = evaluate_scores(test_y, scores, alert_budget=alert_budget)
            row["fit_latency_ms"] = (perf_counter() - started) * 1000
            methods[name].append(row)
        started = perf_counter()
        model = fit_logistic(x_arr[train_idx, :], y_arr[train_idx], seed=seed)
        calibrator = fit_score_calibrator(
            predict_scores(model, x_arr[calibration_idx, :]), y_arr[calibration_idx]
        )
        scores = calibrator.transform(predict_scores(model, x_arr[test_idx, :]))
        row = evaluate_scores(test_y, scores, alert_budget=alert_budget)
        row["fit_latency_ms"] = (perf_counter() - started) * 1000
        methods["logistic"].append(row)

    summary: dict[str, Any] = {}
    for name, rows in methods.items():
        metric_names = (
            "precision_at_k",
            "recall_at_k",
            "pr_auc",
            "brier",
            "ece",
            "false_negative_cost",
        )
        summary[name] = {
            metric: {
                "mean": float(np.mean([float(row[metric]) for row in rows])),
                "ci95": _confidence_interval([float(row[metric]) for row in rows]),
            }
            for metric in metric_names
        }
    summary["permutation"] = permutation_p_value(test_y, current_scores[test_idx])
    summary["ablation"] = {}
    for index, column in enumerate(
        ("in_degree", "out_degree", "incoming_amount", "outgoing_amount", "pass_through_ratio")
    ):
        ablated = x_arr.copy()
        ablated[:, index] = np.median(ablated[train_idx, index])
        summary["ablation"][f"drop_{column}"] = float(
            evaluate_scores(
                test_y,
                _current_scores(ablated)[test_idx],
                alert_budget=alert_budget,
            )["pr_auc"]
        )
    return {"methods": methods, "summary": summary, "evaluation_status": "EXPLORATORY_ONLY"}
