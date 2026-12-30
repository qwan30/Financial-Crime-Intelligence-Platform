# AML validation and observability plan

Status: implemented for exploratory crypto validation, promotion gates remain open
Date: 2026-12-30

## Locked direction

Use **hybrid rules plus calibrated LightGBM** as the primary ranking path. Keep
Logistic Regression as the interpretable baseline and add a ranking comparator
only after temporal group semantics are available. A model score remains a
ranking score until calibration and external validation pass. No model may
auto-disposition a case.

## Multi-axis finish predicate

- Functional. Elliptic raw files load through a typed adapter and produce a
  deterministic temporal split receipt.
- Integration. The adapter, benchmark and observability outputs are consumable
  by the existing training and monitoring packages without changing the
  production API contract.
- Invariants and data. Archive hash, schema, label mapping, unknown-label
  policy, temporal ordering and future-derived feature exclusions are enforced.
- Security. Raw data remains gitignored. License and redistribution status are
  recorded. No secret or external credential is stored in the repository.
- Real surface. CLI or test entry points execute against the downloaded files
  and emit JSON artifacts with provenance and metrics.
- Regression. Existing pytest, ruff, mypy and UI build gates remain green.

## Dataset policy

Elliptic is anonymized public Bitcoin transaction data under CC BY-NC-ND 4.0.
It is an independent crypto-AML cohort, not a regulated bank dataset. The
Kaggle metadata records future-derived feature groups. Real-time claims must
exclude those columns or explicitly label the result as an upper bound.

## Work packages

1. Data adapter and manifest validation.
2. Temporal benchmark with rule, Logistic Regression and calibrated LightGBM.
   Graph-degree features must use a time-bounded edge snapshot for every row.
3. Evaluation receipt with ranking, recall, false-negative cost, calibration,
   latency and stability metrics.
   The benchmark now includes a group-disjoint holdout using graph components
   as an explicitly labelled entity proxy.
4. Observability for feature drift, label delay, queue stability and action
   recommendations.
5. Documentation, release gates and independent verification.

The repository now has a `fincrime validation-gate` command that reads the
dataset-audit overlap and eligibility receipts. It returns a non-zero exit code
and `BLOCKED_DATA` until an independent generator receipt and an independently
labelled typology holdout are present.

## Promotion gate

Promotion remains blocked until temporal and unseen-entity validation pass,
the known future-feature leakage is excluded from real-time claims, security
scan findings are resolved, backup, audit, rollback and drift drills have fresh
evidence, and a shadow pilot is approved for real or anonymized bank data.
