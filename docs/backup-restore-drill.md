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
