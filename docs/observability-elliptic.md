# Elliptic observability contract

The Elliptic cohort is an external crypto-AML validation cohort. The
observability module is offline and deterministic. It produces a snapshot that
can be stored with an evaluation artifact or emitted by a scheduled job.

## Gates

- Data quality fails closed on duplicate IDs, non-finite features and labels
  outside the supervised set `{0, 1}`.
- Feature drift uses PSI against a frozen baseline. PSI at or above `0.10`
  marks a feature as drifted. PSI at or above `0.25` recommends rollback.
- Label delay records event-to-label ordering, median delay and p95 delay.
  A label timestamp before the event timestamp is an integrity failure.
- Ranking stability compares top-K overlap and score correlation using stable
  record IDs.

## Actions

| Condition | Action | Meaning |
| --- | --- | --- |
| Data quality failed | `QUARANTINE` | Do not score or publish the cohort |
| Max PSI >= 0.25 | `ROLLBACK` | Return to the last approved model/artifact |
| Drift, label-order issue or low top-K overlap | `RETRAIN` | Investigate and retrain after review |
| All gates pass | `CONTINUE` | Keep the current shadow evaluation running |

These actions are recommendations. They do not auto-dispose cases and do not
replace investigator approval. Follow
`docs/rollback-and-retention-runbook.md` before changing an active artifact or
restoring a production database.
