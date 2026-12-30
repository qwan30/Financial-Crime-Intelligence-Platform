"""Exploratory ranking replay. Run with python -m research.ranking_eval."""

from __future__ import annotations

import csv
import io
import json
import tarfile
from collections.abc import Iterable
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np
from numpy.typing import NDArray
from sklearn.metrics import average_precision_score  # type: ignore[import-untyped]

from fincrime.cases.alert_bridge import _compute_heuristic_risk_scores
from fincrime.evaluation.detection import fit_score_calibrator
from fincrime.features.point_in_time import AccountFeatures
from fincrime.training.baselines import fit_lightgbm, fit_logistic, predict_scores
from research.train_baseline import (
    FEATURE_COLUMNS,
    create_deterministic_splits,
    load_dataset_features,
)

Array = NDArray[Any]
K = 100
ROOT = Path(__file__).resolve().parents[1]
FEATURES = ROOT / "artifacts/review-20261227/features.json"
ARCHIVE = ROOT / "data/raw/amlsim/sample/20K_fanin200.tgz"
REFERENCE = ROOT / "reports/2026-12-28-amlsim-context.csv"


def digest(value: Any) -> str:
    return sha256(json.dumps(value, separators=(",", ":")).encode()).hexdigest()


def matrix(ids: list[str], events: Iterable[tuple[str, str, float, int]], cutoff: int) -> Array:
    index = {key: i for i, key in enumerate(ids)}
    incoming: list[set[int]] = [set() for _ in ids]
    outgoing: list[set[int]] = [set() for _ in ids]
    x = np.zeros((len(ids), 12))
    for sender, receiver, value, tick in events:
        if tick > cutoff:
            continue
        i, j = index[sender], index[receiver]
        incoming[j].add(i)
        outgoing[i].add(j)
        x[j, 0] += 1
        x[i, 1] += 1
        x[j, 2] += value
        x[i, 3] += value
    for i in range(len(ids)):
        x[i, 4] = min(1, x[i, 3] / x[i, 2]) if x[i, 2] else 0
        x[i, 11] = len(incoming[i] | outgoing[i])
        x[i, 5:7] = len(incoming[i]), len(outgoing[i])
        for offset, peers, links in [(7, incoming[i], outgoing), (9, outgoing[i], incoming)]:
            counts = [len(links[p]) for p in peers] or [0]
            x[i, offset : offset + 2] = sum(counts) / len(counts), max(counts)
    return x


def replay() -> tuple[list[str], Array, Array]:
    rows_digest = sha256(
        json.dumps(
            json.loads(FEATURES.read_bytes())["data"], sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()
    if rows_digest != "8c812c128e2e6e1456fb823072fb9b1b8bafd1952ab06ffb1ae6c022db91c6f2":
        raise ValueError("Unexpected account features or labels")
    base, y, ids = load_dataset_features(FEATURES)
    if (
        sha256(ARCHIVE.read_bytes()).hexdigest()
        != "e2479ab7a1ecfcd369a7738c855364825561bf9d888d2ad53174e0ed10fd1f1b"
    ):
        raise ValueError("Unexpected AMLSim archive")
    with tarfile.open(ARCHIVE) as archive:
        raw = archive.extractfile("20K_fanin200/transactions.csv")
        assert raw is not None
        rows = csv.reader(io.TextIOWrapper(raw, encoding="utf8"))
        next(rows)
        x = matrix(
            [s.split(":")[1] for s in ids], ((a, b, float(v), int(t)) for a, b, v, t in rows), 149
        )
    np.testing.assert_allclose(x[:, :5], base, rtol=0, atol=1e-8)
    x[:, :5] = base
    return ids, x, y


def cohort(seed: int, start: int, n: int) -> tuple[list[str], Array, Array, Array, Array]:
    rng = np.random.default_rng(seed)
    ids = [f"group-{seed}-{i}" for i in range(n)]
    positive = rng.random(n) < 0.08
    material = positive & (rng.random(n) < 0.35)
    mandatory = rng.random(n) < 0.015
    events = []
    for i, target in enumerate(ids):
        fan = rng.poisson(7 if positive[i] else 2)
        repeats = rng.integers(1, 4)
        for source in rng.choice(n, size=fan, replace=False):
            if source != i:
                for _ in range(repeats):
                    events.append(
                        (
                            ids[source],
                            target,
                            float(rng.integers(1, 200)),
                            start + int(rng.integers(30)),
                        )
                    )
    x = matrix(ids, events, start + 29)
    return ids, x, positive.astype(int), mandatory, material


def metrics(
    scores: Array, y: Array, mandatory: Array, material: Array | None, baseline: Array, k: int = K
) -> dict[str, Any]:
    if not 0 < k <= len(y) or mandatory.sum() > k:
        raise ValueError("Invalid capacity for mandatory alerts")
    order = np.lexsort((-scores, ~mandatory))
    selected = np.zeros(len(y), dtype=bool)
    selected[order[:k]] = True
    boundary = order[k - 1]
    tied = (scores == scores[boundary]) & (mandatory == mandatory[boundary])
    positive = y == 1
    known = y != -1
    demoted = baseline & ~selected
    hits = int(positive[selected].sum())
    return {
        "hits": hits,
        "precision": hits / k,
        "recall": hits / int(positive.sum()) if positive.any() else None,
        "ap": float(average_precision_score(y[known], scores[known])) if positive.any() else None,
        "uniform_tie_hits": float(
            positive[selected & ~tied].sum() + positive[tied].mean() * selected[tied].sum()
        ),
        "benign": int((y[selected] == 0).sum()),
        "unknown_fraction": float((~known[selected]).mean()),
        "mandatory": int(mandatory[selected].sum()),
        "missed_material": int(material[~selected & known].sum()) if material is not None else None,
        "demoted": int(demoted.sum()),
        "demoted_positive": int(positive[demoted].sum()),
        "demoted_material": int(material[demoted & known].sum()) if material is not None else None,
        "demoted_unknown": int((~known[demoted]).sum()),
    }


def evaluate(
    name: str,
    ids: list[str],
    x: Array,
    y: Array,
    parts: tuple[Array, ...],
    mandatory: Array,
    material: Array | None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    tr, _, cal, test = parts
    provenance = {
        role: digest([ids[i] for i in idx])
        for role, idx in zip(("train", "validation", "calibration", "test"), parts, strict=True)
    }
    provenance["matrix"] = sha256(x.tobytes()).hexdigest()
    provenance["labels"] = digest(
        [y.tolist(), mandatory.tolist(), None if material is None else material.tolist()]
    )
    provenance["n_test"] = str(len(test))
    provenance["positive_test"] = str(int((y[test] == 1).sum()))
    provenance["unknown_test"] = str(int((y[test] == -1).sum()))
    rows = []
    start = perf_counter()
    features = {
        ids[i]: AccountFeatures.model_validate(
            dict(account_id=ids[i], **dict(zip(FEATURE_COLUMNS, x[i, :5], strict=True)))
        )
        for i in test
    }
    current = np.array(list(_compute_heuristic_risk_scores(features).values()))
    forced = mandatory[test]
    baseline = np.zeros(len(test), dtype=bool)
    baseline[np.lexsort((-current, ~forced))[:K]] = True

    def record(method: str, scores: Array, since: float, fit_ms: float = 0) -> None:
        elapsed = (perf_counter() - since) * 1000
        rows.append(
            dict(
                run=name,
                method=method,
                score_ms=round(elapsed, 3),
                fit_ms=round(fit_ms, 3),
                **metrics(
                    scores, y[test], forced, None if material is None else material[test], baseline
                ),
            )
        )

    record("current", current, start)
    for method, col in [("incoming", 0), ("senders", 5), ("receivers", 6), ("partners", 11)]:
        start = perf_counter()
        record(method, x[test, col], start)
    for method, width, fit in [
        ("logistic", 5, fit_logistic),
        ("logistic7", 7, fit_logistic),
        ("f5", 5, fit_lightgbm),
        ("f7", 7, fit_lightgbm),
        ("f11", 11, fit_lightgbm),
    ]:
        start = perf_counter()
        model = fit(x[tr, :width], y[tr], 11)
        calibrator = fit_score_calibrator(predict_scores(model, x[cal, :width]), y[cal])
        fitted = perf_counter()
        record(
            method,
            calibrator.transform(predict_scores(model, x[test, :width])),
            fitted,
            (fitted - start) * 1000,
        )
    return rows, provenance


def main() -> None:
    start = perf_counter()
    ids, x, y = replay()
    manifest: dict[str, Any] = {
        "replay_ms": (perf_counter() - start) * 1000,
        "config_sha256": digest(
            {
                "k": K,
                "seeds": list(range(42, 62)),
                "model": 11,
                "groups": [101, 202, 303],
                "source": sha256(Path(__file__).read_bytes()).hexdigest(),
            }
        ),
        "versions": {p: version(p) for p in ("numpy", "scikit-learn", "lightgbm")},
        "sha256": {
            str(p.as_posix()): sha256(p.read_bytes()).hexdigest()
            for p in [
                ARCHIVE,
                FEATURES,
                REFERENCE,
                Path("research/ranking_eval.py"),
                Path("research/train_baseline.py"),
                Path("src/fincrime/training/baselines.py"),
                Path("src/fincrime/evaluation/detection.py"),
                Path("src/fincrime/cases/alert_bridge.py"),
                Path("uv.lock"),
            ]
        },
    }
    rows = []
    with REFERENCE.open() as f:
        for seed, ref in zip(range(42, 62), csv.DictReader(f), strict=True):
            name = f"amlsim-{seed}"
            results, manifest[name] = evaluate(
                name,
                ids,
                x,
                y,
                create_deterministic_splits(y, seed),
                np.zeros(len(y), dtype=bool),
                None,
            )
            assert int(ref["split_seed"]) == seed
            for row in results[-3:]:
                for field, digits in [("hits", 0), ("ap", 6), ("uniform_tie_hits", 4)]:
                    key = row["method"] + "_" + field
                    if round(row[field], digits) != float(ref[key]):
                        raise ValueError((seed, key, row[field], ref[key]))
            rows.extend(results)
            print(name, "matched", flush=True)
    start = perf_counter()
    groups = [cohort(101, 0, 4000), cohort(202, 40, 1500), cohort(303, 80, 2000)]
    manifest["generate_ms"] = (perf_counter() - start) * 1000
    ids = [key for g in groups for key in g[0]]
    x, y, forced, material = [np.concatenate([g[i] for g in groups]) for i in range(1, 5)]
    y[5500::9] = -1
    results, manifest["forward"] = evaluate(
        "forward",
        ids,
        x,
        y,
        (np.arange(4000), np.arange(0), np.arange(4000, 5500), np.arange(5500, 7500)),
        forced,
        material,
    )
    rows.extend(results)
    with (ROOT / "reports/ranking-results.csv").open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (ROOT / "reports/ranking-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
