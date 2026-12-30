"""Offline observability contracts for the Elliptic validation cohort."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field

from fincrime.monitoring.drift import calculate_psi, fit_psi_bins

Action = Literal["CONTINUE", "RETRAIN", "ROLLBACK", "QUARANTINE"]


class DataQualityReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    row_count: int = Field(ge=0)
    feature_count: int = Field(ge=0)
    duplicate_id_count: int = Field(ge=0)
    non_finite_value_count: int = Field(ge=0)
    unknown_label_count: int = Field(ge=0)
    valid_row_count: int = Field(ge=0)
    passed: bool


class FeatureDriftReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    feature_names: tuple[str, ...]
    psi_by_feature: tuple[tuple[str, float], ...]
    threshold: float = Field(gt=0.0)
    max_psi: float = Field(ge=0.0)
    drifted_features: tuple[str, ...]


class LabelDelayReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    row_count: int = Field(ge=0)
    labelled_count: int = Field(ge=0)
    invalid_order_count: int = Field(ge=0)
    median_delay: float | None = Field(default=None, ge=0.0)
    p95_delay: float | None = Field(default=None, ge=0.0)
    delayed_fraction: float = Field(ge=0.0, le=1.0)


class RankingStabilityReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    compared_count: int = Field(ge=0)
    top_k: int = Field(ge=1)
    top_k_overlap: float = Field(ge=0.0, le=1.0)
    score_correlation: float | None = Field(default=None, ge=-1.0, le=1.0)


class ActionRecommendation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    action: Action
    reasons: tuple[str, ...]
    rollback_required: bool
    retraining_required: bool


class ObservabilitySnapshot(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    quality: DataQualityReport
    feature_drift: FeatureDriftReport
    label_delay: LabelDelayReport
    ranking_stability: RankingStabilityReport
    recommendation: ActionRecommendation


def assess_data_quality(
    record_ids: Sequence[str],
    features: NDArray[np.float64],
    labels: NDArray[np.int64],
) -> DataQualityReport:
    """Assess row identity, finite feature values and known/unknown labels."""
    feature_array = np.asarray(features)
    label_array = np.asarray(labels)
    row_count = len(record_ids)
    if feature_array.ndim != 2 or label_array.ndim != 1:
        raise ValueError("features must be 2D and labels must be 1D")
    if feature_array.shape[0] != row_count or label_array.shape[0] != row_count:
        raise ValueError("record_ids, features and labels must have matching row counts")
    duplicate_count = row_count - len(set(record_ids))
    non_finite_count = int(np.count_nonzero(~np.isfinite(feature_array)))
    unknown_count = int(np.count_nonzero(~np.isin(label_array, (0, 1))))
    counts: dict[str, int] = {}
    for record_id in record_ids:
        counts[record_id] = counts.get(record_id, 0) + 1
    unique_flags = [counts[record_id] == 1 for record_id in record_ids]
    unique_rows = np.asarray(unique_flags, dtype=bool)
    valid_rows = int(
        np.count_nonzero(
            unique_rows
            & np.all(np.isfinite(feature_array), axis=1)
            & np.isin(label_array, (0, 1))
        )
    )
    passed = duplicate_count == 0 and non_finite_count == 0 and unknown_count == 0
    return DataQualityReport(
        row_count=row_count,
        feature_count=feature_array.shape[1],
        duplicate_id_count=duplicate_count,
        non_finite_value_count=non_finite_count,
        unknown_label_count=unknown_count,
        valid_row_count=valid_rows,
        passed=passed,
    )


def feature_drift_report(
    baseline: NDArray[np.float64],
    current: NDArray[np.float64],
    feature_names: Sequence[str],
    *,
    threshold: float = 0.1,
) -> FeatureDriftReport:
    """Calculate PSI per feature against a frozen baseline distribution."""
    base = np.asarray(baseline, dtype=np.float64)
    now = np.asarray(current, dtype=np.float64)
    names = tuple(feature_names)
    if base.ndim != 2 or now.ndim != 2 or base.shape[1] != now.shape[1]:
        raise ValueError("baseline and current must be 2D arrays with matching columns")
    if base.shape[1] != len(names):
        raise ValueError("feature_names must match the number of columns")
    values: list[tuple[str, float]] = []
    for index, name in enumerate(names):
        fitted = fit_psi_bins(base[:, index])
        result = calculate_psi(fitted, now[:, index], threshold=threshold)
        values.append((name, result.psi))
    drifted = tuple(name for name, psi in values if psi >= threshold)
    return FeatureDriftReport(
        feature_names=names,
        psi_by_feature=tuple(values),
        threshold=threshold,
        max_psi=max((psi for _, psi in values), default=0.0),
        drifted_features=drifted,
    )


def label_delay_report(
    event_times: NDArray[np.float64],
    label_times: NDArray[np.float64],
) -> LabelDelayReport:
    """Summarize label arrival delay in the same time unit as the inputs."""
    events = np.asarray(event_times, dtype=np.float64)
    labels = np.asarray(label_times, dtype=np.float64)
    if events.ndim != 1 or labels.ndim != 1 or events.shape != labels.shape:
        raise ValueError("event_times and label_times must be matching 1D arrays")
    finite = np.isfinite(events) & np.isfinite(labels)
    invalid_order = int(np.count_nonzero(finite & (labels < events)))
    labelled = finite & (labels >= events)
    delays = labels[labelled] - events[labelled]
    return LabelDelayReport(
        row_count=len(events),
        labelled_count=int(np.count_nonzero(labelled)),
        invalid_order_count=invalid_order,
        median_delay=float(np.median(delays)) if delays.size else None,
        p95_delay=float(np.quantile(delays, 0.95)) if delays.size else None,
        delayed_fraction=float(np.count_nonzero(delays > 0) / max(1, len(events))),
    )


def ranking_stability_report(
    record_ids: Sequence[str],
    reference_scores: NDArray[np.float64],
    current_scores: NDArray[np.float64],
    *,
    top_k: int = 100,
) -> RankingStabilityReport:
    """Compare ranking overlap and score correlation for stable record IDs."""
    reference = np.asarray(reference_scores, dtype=np.float64)
    current = np.asarray(current_scores, dtype=np.float64)
    if reference.ndim != 1 or current.ndim != 1 or reference.shape != current.shape:
        raise ValueError("score arrays must be matching 1D arrays")
    if len(record_ids) != len(reference) or top_k < 1:
        raise ValueError("record_ids and scores must match and top_k must be positive")
    if not np.all(np.isfinite(reference)) or not np.all(np.isfinite(current)):
        raise ValueError("scores must be finite")
    k = min(top_k, len(record_ids))
    ref_order = np.argsort(-reference, kind="stable")[:k]
    cur_order = np.argsort(-current, kind="stable")[:k]
    overlap = len(set(ref_order.tolist()) & set(cur_order.tolist())) / max(1, k)
    correlation = None if len(reference) < 2 else float(np.corrcoef(reference, current)[0, 1])
    if correlation is not None and not np.isfinite(correlation):
        correlation = None
    return RankingStabilityReport(
        compared_count=len(record_ids),
        top_k=k,
        top_k_overlap=float(overlap),
        score_correlation=correlation,
    )


def recommend_action(
    quality: DataQualityReport,
    drift: FeatureDriftReport,
    delay: LabelDelayReport,
    stability: RankingStabilityReport,
    *,
    rollback_psi: float = 0.25,
    minimum_top_k_overlap: float = 0.70,
) -> ActionRecommendation:
    """Map observability evidence to a conservative operational action."""
    reasons: list[str] = []
    if not quality.passed:
        return ActionRecommendation(
            action="QUARANTINE",
            reasons=("data quality contract failed",),
            rollback_required=False,
            retraining_required=False,
        )
    if drift.max_psi >= rollback_psi:
        reasons.append(f"max PSI {drift.max_psi:.4f} >= rollback threshold {rollback_psi:.4f}")
        return ActionRecommendation(
            action="ROLLBACK",
            reasons=tuple(reasons),
            rollback_required=True,
            retraining_required=False,
        )
    if drift.drifted_features:
        reasons.append(f"drifted features: {', '.join(drift.drifted_features)}")
    if stability.top_k_overlap < minimum_top_k_overlap:
        reasons.append(f"top-k overlap {stability.top_k_overlap:.4f} below stability threshold")
    if delay.invalid_order_count:
        reasons.append("label timestamp precedes event timestamp")
    if reasons:
        return ActionRecommendation(
            action="RETRAIN",
            reasons=tuple(reasons),
            rollback_required=False,
            retraining_required=True,
        )
    return ActionRecommendation(
        action="CONTINUE",
        reasons=("quality, drift, delay and ranking stability gates passed",),
        rollback_required=False,
        retraining_required=False,
    )


def build_snapshot(
    quality: DataQualityReport,
    drift: FeatureDriftReport,
    delay: LabelDelayReport,
    stability: RankingStabilityReport,
) -> ObservabilitySnapshot:
    return ObservabilitySnapshot(
        quality=quality,
        feature_drift=drift,
        label_delay=delay,
        ranking_stability=stability,
        recommendation=recommend_action(quality, drift, delay, stability),
    )
