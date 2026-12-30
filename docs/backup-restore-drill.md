# Backup and restore drill

The repository includes a safe local drill for proving byte-level backup,
restore and reconciliation. It never overwrites an existing path and does not
operate on a production volume.

Run it against an approved local fixture or an exported backup file.

```powershell
fincrime backup-restore-drill `
  --source .\tmp\fixture.dump `
  --backup .\tmp\drill\backup.dump `
  --restore .\tmp\drill\restore.dump
```

The JSON receipt contains the source, backup and restored SHA-256 values, byte
counts and a `reconciled` boolean. A mismatch exits with an error. The operator
must retain the receipt with the backup ticket and separately verify the
database-native dump format, encryption, retention, access controls and restore
target before using this as a production backup exercise.

The automated test uses a temporary fixture and confirms that existing backup
or restore paths are never overwritten.

On 2026-12-30, a local ephemeral PostgreSQL 17 container also passed a native
`pg_dump` custom-format and `pg_restore` rehearsal through migrations
`20260909_01`, `20261230_01` and `20261230_02`. Source and restored counts were
one organization row and one audit row. The receipt is tracked at
`reports/postgres-native-restore-drill-2026-12-30.json`. This remains local
evidence and does not establish production encryption, retention, ACL or
off-host restore controls.
