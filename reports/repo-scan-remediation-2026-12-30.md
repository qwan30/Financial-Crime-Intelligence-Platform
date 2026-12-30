# Remediation outcome

Date: 2026-12-30

## Delivered

The requirement-by-requirement release matrix is tracked at
`reports/release-readiness-matrix-2026-12-30.md`.

- Production Case API startup now fails closed without required, identity-bound auth, organization, analyst allowlist, and database configuration.
- Tenant databases are immutably bound to one organization and analyst allowlist. Legacy data without an ownership record is rejected in production. Cross-organization rebinding is rejected.
- Split audits now detect pairwise entity, edge, generator-seed, and case-ID overlap.
- Evaluation labels are validated before integer conversion in research loading, model fitting, and detection metrics. Fractional, boolean, non-finite, and out-of-domain labels fail.
- Heuristic risk scores use fixed reference scales so adding a cohort member cannot rescale an existing score.
- Research benchmark artifacts report rule, transaction, graph proxy, combined, current ranking, and Logistic Regression comparisons with PR-AUC, Precision@K, recall, Brier, ECE, reliability bins, false-negative cost, latency, confidence intervals, permutation null, and feature ablations. Results remain `EXPLORATORY_ONLY` and `NO-GO`.
- Docker bases and GitHub Actions are pinned. Bandit coverage includes `src`, `apps`, `research`, and `migrations`. Compose services use an internal backplane and localhost-only published ports.
- Elliptic v1 temporal and graph-snapshot benchmarks include calibrated LightGBM,
  Logistic Regression, rules and a connected-component holdout proxy.
- Tenant-bound immutable audit events cover access, export, auth, config and
  adjudication routes with a hash chain and fail-closed append behavior.
- The backup/restore drill verifies SHA-256 and byte reconciliation and refuses
  to overwrite existing destinations.
- The independent-validation promotion guard consumes the existing AMLSim
  overlap and eligibility receipts. It returns `BLOCKED_DATA` when archives
  share raw identifiers or transaction tuples, when unseen-generator evidence
  is `NOT_EVALUABLE`, or when an independently labelled typology holdout is
  absent. Its receipt is stored at
  `reports/independent-validation-gate-2026-12-30.json`.
- A rollback and retention runbook now defines artifact approval, audit evidence,
  isolated restore and off-host retention steps. Production execution evidence
  remains external to the repository.
- A local ephemeral PostgreSQL 17 native dump and restore rehearsal passed with
  matching organization and audit row counts. The receipt records the scope and
  remaining production controls.

## Measured verification

- `uv run --locked pytest -q --tb=short` passed to 100% with no failures.
- `uv run --locked ruff check src apps research tests migrations` passed.
- `uv run --locked mypy src apps research migrations` passed with 89 source files checked.
- `uv lock --check` passed.
- `docker compose -f infra/docker-compose.yml --profile app config --quiet` passed with required environment variables set.
- Targeted auth, split, detection, training, research, alert-bridge, and compose tests passed.
- `fincrime validation-gate` returned `BLOCKED_DATA` on the measured AMLSim
  receipts and emitted the tracked gate summary artifact.

## Remaining release blockers

- Model external validity is still unproven for regulated bank AML. Elliptic adds
  an independent anonymized crypto cohort, but it is not bank data and its
  feature semantics remain partly opaque.
- Independent-generator and typology holdouts remain release gates for
  production promotion. The connected-component holdout is only an Elliptic
  entity proxy because regulated account labels are unavailable.
- Off-host audit retention, production-native backup encryption/ACL and restore
  rehearsal, shadow pilot and canonical-workbench parity require fresh
  operational evidence before a production release.

## Update after Elliptic remediation

- Bandit has no medium or high findings at the CI `-ll` threshold after
  replacing stdlib XML parsing with `defusedxml`. Low-severity advisory findings
  remain outside that gate.
- Elliptic v1 was downloaded and hashed in the dataset manifest. Unknown labels
  are excluded from supervised metrics.
- The benchmark uses explicit temporal train/calibration/test boundaries and
  excludes documented future-derived feature ranges.
- Graph-degree features now use a temporal snapshot cutoff. The benchmark
  artifact reports `temporal_snapshot_degree_proxy` rather than a full-graph
  feature.
- Drift, label-delay, ranking-stability and conservative action recommendation
  metrics are implemented and exported to Prometheus.
- Audit events and the local backup/restore/reconciliation drill are implemented
  with focused tests. SQLite Alembic upgrade now completes through the audit
  migration.

## Release decision

`BLOCKED` for production promotion. The code and local regression gates are green, but the remaining validity and operational evidence do not support a production AML claim.
