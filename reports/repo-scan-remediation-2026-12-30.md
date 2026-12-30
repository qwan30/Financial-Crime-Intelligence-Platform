# Remediation outcome

Date: 2026-12-30

## Delivered

- Production Case API startup now fails closed without required, identity-bound auth, organization, analyst allowlist, and database configuration.
- Tenant databases are immutably bound to one organization and analyst allowlist. Legacy data without an ownership record is rejected in production. Cross-organization rebinding is rejected.
- Split audits now detect pairwise entity, edge, generator-seed, and case-ID overlap.
- Evaluation labels are validated before integer conversion in research loading, model fitting, and detection metrics. Fractional, boolean, non-finite, and out-of-domain labels fail.
- Heuristic risk scores use fixed reference scales so adding a cohort member cannot rescale an existing score.
- Research benchmark artifacts report rule, transaction, graph proxy, combined, current ranking, and Logistic Regression comparisons with PR-AUC, Precision@K, recall, Brier, ECE, reliability bins, false-negative cost, latency, confidence intervals, permutation null, and feature ablations. Results remain `EXPLORATORY_ONLY` and `NO-GO`.
- Docker bases and GitHub Actions are pinned. Bandit coverage includes `src`, `apps`, `research`, and `migrations`. Compose services use an internal backplane and localhost-only published ports.

## Measured verification

- `uv run --locked pytest -q --tb=short` passed to 100% with no failures.
- `uv run --locked ruff check src apps research tests migrations` passed.
- `uv run --locked mypy src apps research migrations` passed with 83 files checked.
- `uv lock --check` passed.
- `docker compose -f infra/docker-compose.yml --profile app config --quiet` passed with required environment variables set.
- Targeted auth, split, detection, training, research, alert-bridge, and compose tests passed.

## Remaining release blockers

- Full Bandit still fails on the existing `B314` finding at `src/fincrime/release/manifest.py:79`. The parser rejects DTD and entity declarations before parsing, but this finding remains unsuppressed and requires a security-owner decision or a dependency-approved parser replacement.
- Model external validity is still unproven. The baseline uses synthetic retrospective data and same-population random splits. Temporal, unseen-entity, independent-generator, typology, and external holdouts are absent.
- The benchmark graph and rule rows are feature-based proxies because the current training entrypoint does not receive an independent transaction-edge artifact.
- Audit log, backup/restore drill, drift action loop, and canonical-workbench parity remain unimplemented.

## Release decision

`BLOCKED` for production promotion. The code and local regression gates are green, but the remaining validity and operational evidence do not support a production AML claim.
