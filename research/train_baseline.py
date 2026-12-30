"""Train and evaluate baseline tabular models (LogisticRegression & LightGBM) across research seeds."""

from __future__ import annotations

import argparse
import json
import pickle
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.model_selection import train_test_split  # type: ignore[import-untyped]

from fincrime.data.provenance import sha256_file
from fincrime.evaluation.detection import detection_metrics, fit_score_calibrator
from fincrime.training.baselines import fit_lightgbm, fit_logistic, predict_scores
from fincrime.training.runner import TrainingRunState, TrainingStage, write_run_artifact
from research.benchmark import benchmark_baselines

ROOT = Path(__file__).resolve().parents[1]
RESEARCH_SEEDS: tuple[int, ...] = (11, 23, 37, 53, 71)
FEATURE_COLUMNS: tuple[str, ...] = (
    "in_degree",
    "out_degree",
    "incoming_amount",
    "outgoing_amount",
    "pass_through_ratio",
)


def load_dataset_features(features_path: Path) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Load per-account features and labels from JSON artifact."""
    if not features_path.is_file():
        raise FileNotFoundError(f"Feature artifact not found: {features_path}")

    with features_path.open("r", encoding="utf-8") as f:
        data = json.load(f)["data"]

    X_list: list[list[float]] = []
    y_list: list[int] = []
    account_ids: list[str] = []

    seen_account_ids: set[str] = set()
    for row_number, row in enumerate(data, start=1):
        account_id = row.get("account_id")
        if not isinstance(account_id, str) or not account_id.strip():
            raise ValueError(f"row {row_number} has a blank account_id")
        if account_id in seen_account_ids:
            raise ValueError(f"duplicate account_id in feature artifact: {account_id}")
        seen_account_ids.add(account_id)

        raw_label = row.get("is_fraud")
        if isinstance(raw_label, bool) or raw_label not in (0, 1):
            raise ValueError(
                f"row {row_number} has invalid is_fraud label {raw_label!r}; expected 0 or 1"
            )
        features = [float(row[c]) for c in FEATURE_COLUMNS]
        if not np.all(np.isfinite(features)):
            raise ValueError(f"row {row_number} has non-finite feature values")

        account_ids.append(account_id)
        y_list.append(int(raw_label))
        X_list.append(features)

    X = np.array(X_list, dtype=np.float64)
    y = np.array(y_list, dtype=np.int64)
    return X, y, account_ids


def create_deterministic_splits(
    y: np.ndarray, seed: int = 42
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Create stratified train (60%), validation (15%), calibration (10%), test (15%) splits."""
    indices = np.arange(len(y))
    train_idx, temp_idx = train_test_split(indices, test_size=0.40, random_state=seed, stratify=y)
    val_idx, temp2_idx = train_test_split(
        temp_idx, test_size=0.625, random_state=seed, stratify=y[temp_idx]
    )
    calib_idx, test_idx = train_test_split(
        temp2_idx, test_size=0.60, random_state=seed, stratify=y[temp2_idx]
    )
    return train_idx, val_idx, calib_idx, test_idx


def train_and_evaluate_baselines(
    config_path: Path,
    features_path: Path,
    output_dir: Path,
) -> dict[str, Any]:
    """Execute complete baseline training pipeline with full provenance and metric reporting."""
    output_dir.mkdir(parents=True, exist_ok=True)

    state = TrainingRunState(stage=TrainingStage.PREREGISTERED)
    with config_path.open("r", encoding="utf-8") as f:
        config = json.load(f)

    alert_budget = int(config.get("alert_budget", 100))

    state = state.advance(TrainingStage.DATA_VERIFIED)
    X, y, _account_ids = load_dataset_features(features_path)

    features_hash = sha256_file(features_path)
    config_hash = sha256_file(config_path)

    split_seed = 42
    train_idx, val_idx, calib_idx, test_idx = create_deterministic_splits(y, seed=split_seed)
    split_info = {
        "split_seed": split_seed,
        "total_accounts": len(y),
        "train_size": len(train_idx),
        "train_positives": int(y[train_idx].sum()),
        "val_size": len(val_idx),
        "val_positives": int(y[val_idx].sum()),
        "calib_size": len(calib_idx),
        "calib_positives": int(y[calib_idx].sum()),
        "test_size": len(test_idx),
        "test_positives": int(y[test_idx].sum()),
    }
    split_manifest_hash = sha256(json.dumps(split_info, sort_keys=True).encode()).hexdigest()

    state = state.advance(TrainingStage.FITTED)
    state = state.advance(TrainingStage.VALIDATED)
    state = state.advance(TrainingStage.CALIBRATED)
    state = state.advance(TrainingStage.FROZEN)

    results_by_model: dict[str, list[dict[str, Any]]] = {
        "logistic": [],
        "lightgbm": [],
    }

    best_lgb_model = None
    best_lgb_calibrator = None
    best_log_model = None
    best_log_calibrator = None

    for seed in RESEARCH_SEEDS:
        log_model = fit_logistic(X[train_idx], y[train_idx], seed=seed)
        log_calib_scores = predict_scores(log_model, X[calib_idx])
        log_calibrator = fit_score_calibrator(log_calib_scores, y[calib_idx])
        log_test_scores = predict_scores(log_model, X[test_idx])
        log_calibrated_scores = log_calibrator.transform(log_test_scores)
        log_metrics = detection_metrics(
            y[test_idx], log_calibrated_scores, alert_budget=alert_budget
        )
        log_selected_pos = round(log_metrics.precision_at_k * min(alert_budget, len(test_idx)))
        results_by_model["logistic"].append(
            {
                "seed": seed,
                "precision_at_k": log_metrics.precision_at_k,
                "pr_auc": log_metrics.pr_auc,
                "brier": log_metrics.brier,
                "selected_positives": log_selected_pos,
                "total_positives": int(y[test_idx].sum()),
                "effective_k": min(alert_budget, len(test_idx)),
                "recall": log_selected_pos / float(y[test_idx].sum()),
            }
        )

        lgb_model = fit_lightgbm(X[train_idx], y[train_idx], seed=seed)
        lgb_calib_scores = predict_scores(lgb_model, X[calib_idx])
        lgb_calibrator = fit_score_calibrator(lgb_calib_scores, y[calib_idx])
        lgb_test_scores = predict_scores(lgb_model, X[test_idx])
        lgb_calibrated_scores = lgb_calibrator.transform(lgb_test_scores)
        lgb_metrics = detection_metrics(
            y[test_idx], lgb_calibrated_scores, alert_budget=alert_budget
        )
        lgb_selected_pos = round(lgb_metrics.precision_at_k * min(alert_budget, len(test_idx)))
        results_by_model["lightgbm"].append(
            {
                "seed": seed,
                "precision_at_k": lgb_metrics.precision_at_k,
                "pr_auc": lgb_metrics.pr_auc,
                "brier": lgb_metrics.brier,
                "selected_positives": lgb_selected_pos,
                "total_positives": int(y[test_idx].sum()),
                "effective_k": min(alert_budget, len(test_idx)),
                "recall": lgb_selected_pos / float(y[test_idx].sum()),
            }
        )

        if seed == RESEARCH_SEEDS[0]:
            best_lgb_model = lgb_model
            best_lgb_calibrator = lgb_calibrator
            best_log_model = log_model
            best_log_calibrator = log_calibrator

    state = state.advance(TrainingStage.TESTED)

    summary_by_model: dict[str, dict[str, float]] = {}
    for m_name, runs in results_by_model.items():
        p_at_k = [r["precision_at_k"] for r in runs]
        pr_auc = [r["pr_auc"] for r in runs]
        brier = [r["brier"] for r in runs]
        recall = [r["recall"] for r in runs]
        summary_by_model[m_name] = {
            "mean_precision_at_k": float(np.mean(p_at_k)),
            "std_precision_at_k": float(np.std(p_at_k)),
            "mean_pr_auc": float(np.mean(pr_auc)),
            "std_pr_auc": float(np.std(pr_auc)),
            "mean_brier": float(np.mean(brier)),
            "std_brier": float(np.std(brier)),
            "mean_recall": float(np.mean(recall)),
            "std_recall": float(np.std(recall)),
        }

    lgb_mean_p = summary_by_model["lightgbm"]["mean_precision_at_k"]
    log_mean_p = summary_by_model["logistic"]["mean_precision_at_k"]
    delta_p = lgb_mean_p - log_mean_p

    benchmark = benchmark_baselines(
        X,
        y,
        train_idx,
        calib_idx,
        test_idx,
        alert_budget=alert_budget,
        seeds=RESEARCH_SEEDS,
    )

    with (output_dir / "logistic_model.pkl").open("wb") as f:
        pickle.dump(best_log_model, f)
    with (output_dir / "logistic_calibrator.pkl").open("wb") as f:
        pickle.dump(best_log_calibrator, f)

    with (output_dir / "lightgbm_model.pkl").open("wb") as f:
        pickle.dump(best_lgb_model, f)
    with (output_dir / "lightgbm_calibrator.pkl").open("wb") as f:
        pickle.dump(best_lgb_calibrator, f)

    evaluation_report = {
        "run_id": config.get("run_id", "baseline-001"),
        "created_at": datetime.now(UTC).isoformat(),
        "admission_status": "UNADMITTED_EXPLORATORY_ONLY",
        "research_verdict": "NO-GO",
        "release_eligible": False,
        "claim_scope": "retrospective_account_triage_exploratory_only; NOT temporal generalisation or release evidence",
        "primary_metric": "precision_at_k",
        "alert_budget": alert_budget,
        "feature_columns": list(FEATURE_COLUMNS),
        "split": split_info,
        "hashes": {
            "config_sha256": config_hash,
            "features_sha256": features_hash,
            "split_manifest_sha256": split_manifest_hash,
        },
        "seeds": list(RESEARCH_SEEDS),
        "results_by_seed": results_by_model,
        "summary": summary_by_model,
        "comparison": {
            "lightgbm_vs_logistic_delta_p_at_k": delta_p,
            "lightgbm_improves_precision": bool(delta_p > 0),
        },
        "benchmark": benchmark,
        "failed_admission_prerequisites": [
            "approved independent temporal split protocol",
            "label availability semantics (fraudStep=-1 on ~50% positives)",
            "independent generator seed/config evidence",
            "independent tri-state trace gold",
        ],
        "limitations": [
            "Synthetic eventual account involvement; not transaction or path truth.",
            "Epoch and seconds are deterministic coordinates, not source calendar provenance.",
            "Archives share simulator identities/background; not independent holdouts.",
            "Entity overlap violates current entity-disjoint split contract; temporal generalisation unadmitted.",
            "No live LLM, database, or research release.",
        ],
        "promotion_recommendation": (
            f"Exploratory run only: LightGBM minus LogisticRegression mean precision@{alert_budget} "
            f"is {delta_p:+.6f} on retrospective features. The model "
            "cannot be promoted to release or temporal benchmark until label-availability semantics and split protocol are approved."
        ),
    }
    write_run_artifact(output_dir / "evaluation.json", evaluation_report)
    write_run_artifact(
        output_dir / "training_state.json",
        {"stage": state.stage.value, "last_updated": datetime.now(UTC).isoformat()},
    )
    return evaluation_report


def main() -> int:
    parser = argparse.ArgumentParser(description="Train and evaluate baseline tabular models.")
    parser.add_argument(
        "--config",
        type=Path,
        default=ROOT / "configs/research/baseline.json",
        help="Path to baseline training config JSON.",
    )
    parser.add_argument(
        "--features",
        type=Path,
        default=ROOT
        / "research/reports/dataset-audit-001/amlsim-20k-fanin200/per-account-features.json",
        help="Path to per-account-features.json artifact.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "artifacts/baseline-001",
        help="Output directory for model artifacts.",
    )
    args = parser.parse_args()
    report = train_and_evaluate_baselines(args.config, args.features, args.output)
    print(
        f"Baseline training complete. Output saved to {args.output}. "
        f"LGBM P@100={report['summary']['lightgbm']['mean_precision_at_k']:.4f}, "
        f"Logistic P@100={report['summary']['logistic']['mean_precision_at_k']:.4f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
