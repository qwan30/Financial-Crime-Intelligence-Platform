from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

EVENTS_PROCESSED = Counter(
    "fincrime_events_processed",
    "Total validated transaction events processed",
)

EVENTS_QUARANTINED = Counter(
    "fincrime_events_quarantined",
    "Total invalid transaction events quarantined",
)

SCORING_LATENCY = Histogram(
    "fincrime_scoring_latency_seconds",
    "Latency of incremental transaction scoring in seconds",
)

API_REQUESTS_TOTAL = Counter(
    "fincrime_api_requests_total",
    "Total Case API HTTP requests processed",
    ["method", "route", "status"],
)

API_REQUEST_LATENCY = Histogram(
    "fincrime_api_request_latency_seconds",
    "Latency of Case API HTTP requests in seconds",
    ["method", "route"],
)

ELLIPTIC_MAX_PSI = Gauge(
    "fincrime_elliptic_max_psi",
    "Maximum PSI observed for the Elliptic validation cohort",
)

ELLIPTIC_TOP_K_OVERLAP = Gauge(
    "fincrime_elliptic_top_k_overlap",
    "Top-K ranking overlap for the Elliptic validation cohort",
)

ELLIPTIC_ACTION_TOTAL = Counter(
    "fincrime_elliptic_action_total",
    "Recommended observability actions for the Elliptic validation cohort",
    ["action"],
)


def record_elliptic_snapshot(snapshot: object) -> None:
    """Publish an offline Elliptic observability snapshot to Prometheus."""
    feature_drift = getattr(snapshot, "feature_drift", None)
    ranking_stability = getattr(snapshot, "ranking_stability", None)
    recommendation = getattr(snapshot, "recommendation", None)
    if feature_drift is None or ranking_stability is None or recommendation is None:
        raise ValueError("snapshot does not contain Elliptic observability sections")
    ELLIPTIC_MAX_PSI.set(float(feature_drift.max_psi))
    ELLIPTIC_TOP_K_OVERLAP.set(float(ranking_stability.top_k_overlap))
    ELLIPTIC_ACTION_TOTAL.labels(action=str(recommendation.action)).inc()


def render_prometheus_metrics() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
