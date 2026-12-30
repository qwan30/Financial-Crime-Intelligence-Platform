from __future__ import annotations

import numpy as np

from fincrime.monitoring.elliptic import (
    assess_data_quality,
    build_snapshot,
    feature_drift_report,
    label_delay_report,
    ranking_stability_report,
)
from fincrime.monitoring.metrics import record_elliptic_snapshot, render_prometheus_metrics


def test_record_elliptic_snapshot_exports_metrics() -> None:
    baseline = np.arange(100, dtype=np.float64).reshape(50, 2)
    quality = assess_data_quality([str(i) for i in range(50)], baseline, np.tile([0, 1], 25))
    snapshot = build_snapshot(
        quality,
        feature_drift_report(baseline, baseline, ("f0", "f1")),
        label_delay_report(np.arange(50, dtype=np.float64), np.arange(50, dtype=np.float64)),
        ranking_stability_report(
            [str(i) for i in range(50)],
            np.arange(50, dtype=np.float64),
            np.arange(50, dtype=np.float64),
        ),
    )
    record_elliptic_snapshot(snapshot)
    payload, _ = render_prometheus_metrics()
    assert b"fincrime_elliptic_max_psi" in payload
    assert b"fincrime_elliptic_top_k_overlap" in payload
