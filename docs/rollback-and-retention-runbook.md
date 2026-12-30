# Rollback and retention runbook

This runbook defines the evidence required before a model or database can be
treated as production recoverable. The local observability module recommends
`ROLLBACK` when PSI reaches the rollback threshold. It does not change an
active model or database by itself.

## Model rollback

1. Freeze new scoring and record the triggering snapshot JSON, model artifact
   hash, Git SHA and approver identity.
2. Select the last approved artifact from the registry. Verify its SHA-256 and
   training manifest before activation.
3. Restore the artifact through the deployment mechanism used by the target
   environment. Keep the previous artifact available for forensic comparison.
4. Emit an audit event with `event_type=config`, the artifact IDs, reason and
   approval reference.
5. Replay the smoke and parity checks, then attach their receipts to the
   incident ticket before unfreezing scoring.

## Database restore and retention

1. Create a new isolated restore target. Never overwrite the source database or
   an existing restore target.
2. Use the approved encrypted `pg_dump` and `pg_restore` commands for the
   deployed PostgreSQL version. Record dump checksum, encryption key reference,
   source instance, target instance and operator.
3. Verify the audit hash chain, tenant ownership rows and row counts after
   restore. Run the API authorization denial suite against the isolated target.
4. Retain the dump and receipt according to the approved retention policy in an
   immutable off-host location. Record access review and deletion evidence.
5. Destroy the isolated target only after the restore receipt and approval have
   been attached to the ticket.

## Current evidence status

- Local backup and restore reconciliation is implemented and tested in
  `fincrime backup-restore-drill`.
- A local ephemeral PostgreSQL 17 `pg_dump` and `pg_restore` rehearsal passed.
  Its receipt is `reports/postgres-native-restore-drill-2026-12-30.json`.
- Local audit immutability and hash-chain tests pass.
- Off-host retention, encryption, ACL, registry activation and a production
  PostgreSQL restore remain operator evidence gates.
