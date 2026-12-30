# Audit events

The Case API records tenant-bound audit events in `audit_events` whenever a
dedicated relational store is active.

Event classes are `access`, `export`, `auth`, `config` and `adjudication`.
Every row includes the organization, actor when identity is available, route,
method, resource, outcome, timestamp and a canonical SHA-256 hash. The
`previous_hash` field links each organization's events into an append-only
chain. When callers provide the same or an older timestamp, the append
operation advances the stored timestamp by one microsecond so the chain has a
stable monotonic order under the organization lock.

The SQLite schema installs update and delete triggers. PostgreSQL deployments
use the migration trigger `reject_audit_events_mutation`. Application writes
fail the request if the audit append cannot be committed, so an operational
path cannot silently continue without its audit record.

The event table is an audit trail primitive. Production readiness still needs
an external retention policy, immutable off-host export, access review and a
restore rehearsal for the database backup.
