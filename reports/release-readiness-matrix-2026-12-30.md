# Release readiness matrix

Date: 2026-12-30

This matrix separates repository evidence from production evidence. A missing
external receipt remains `OPEN` even when the local implementation is green.

| DoD axis | Current status | Evidence | Remaining evidence |
| --- | --- | --- | --- |
| Elliptic data provenance | PASS | `data/manifests/elliptic-bitcoin-v1.json`, `reports/elliptic-benchmark-summary-2026-12-30.md` | Live license review before redistribution |
| Temporal benchmark | PASS | `research/reports/elliptic-bitcoin-v1/benchmark-realtime-multiseed.json` | Approved bank temporal protocol |
| Leakage control | PASS | Real-time feature mask, temporal graph-degree proxy and benchmark tests | External feature semantic audit |
| Entity-disjoint validation | PASS as proxy | `research/reports/elliptic-bitcoin-v1/entity-holdout.json` | Regulated-account entity labels |
| Independent generator and typology | BLOCKED_DATA | `reports/independent-validation-gate-2026-12-30.json` | Independent generator receipt and labelled typology holdout |
| Model comparison | PASS exploratory | Rules, calibrated LightGBM and Logistic Regression metrics | Approved recall and false-negative cost thresholds |
| Observability | PASS local | `docs/observability-elliptic.md`, Prometheus metrics and snapshot tests | Production alert routing and SLO ownership |
| API authorization and tenant binding | PASS local | Auth denial tests, immutable organization binding and dedicated database checks | Deployment evidence for cross-database isolation |
| Audit immutability | PASS local | `docs/audit-events.md`, hash-chain and mutation-trigger tests | Off-host immutable export, retention and access review |
| Backup and restore | PASS local rehearsal | `reports/postgres-native-restore-drill-2026-12-30.json`, `docs/backup-restore-drill.md` | Production encryption, ACL, retention and restore ticket |
| Rollback path | PASS as runbook | `docs/rollback-and-retention-runbook.md` | Approved artifact registry and rollback approval receipt |
| Shadow pilot | OPEN | Promotion guard keeps auto-disposition disabled | Approved real or anonymized bank cohort and label audit |
| Production promotion | BLOCKED | `reports/repo-scan-remediation-2026-12-30.md` | All OPEN rows above must have fresh evidence |

## Verification record

- `uv run --locked pytest -q --tb=short` passed with no failures.
- `uv run --locked ruff check src apps research tests migrations` passed.
- `uv run --locked mypy src apps research migrations` passed with 89 files.
- `uv run --locked bandit -r src apps research migrations -ll -q` passed.
- `uv lock --check` passed.
- SQLite and ephemeral PostgreSQL Alembic upgrades reached `20261230_02`.
- The UI production build and high-severity npm audit passed.
- `git status --short --branch` is clean and `origin/main` matches `HEAD`.

## Decision

The repository is ready for an exploratory crypto validation release. It is not
ready for a regulated-bank AML production promotion until the OPEN rows receive
independent, legally approved and operator-owned evidence.
