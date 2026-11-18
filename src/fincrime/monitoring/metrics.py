from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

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


def render_prometheus_metrics() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
