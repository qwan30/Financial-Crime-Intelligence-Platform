"""Deterministic local backup, restore and reconciliation evidence."""

from __future__ import annotations

import shutil
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


def _sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class BackupReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    source_name: str = Field(min_length=1)
    backup_name: str = Field(min_length=1)
    restore_name: str = Field(min_length=1)
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    backup_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    restored_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_bytes: int = Field(ge=0)
    backup_bytes: int = Field(ge=0)
    restored_bytes: int = Field(ge=0)
    reconciled: bool
    verified_at: datetime


def _copy_new(source: Path, destination: Path) -> None:
    if not source.is_file():
        raise FileNotFoundError(source)
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)


def run_backup_restore_drill(
    source: Path,
    backup: Path,
    restore: Path,
) -> BackupReceipt:
    """Copy a fixture through backup and restore paths and verify byte hashes.

    The function never overwrites an existing path. It is intended for a local
    fixture or an export produced by an approved backup tool, not a live volume.
    """
    source_hash = _sha256(source)
    source_bytes = source.stat().st_size
    _copy_new(source, backup)
    backup_hash = _sha256(backup)
    _copy_new(backup, restore)
    restored_hash = _sha256(restore)
    return BackupReceipt(
        source_name=source.name,
        backup_name=backup.name,
        restore_name=restore.name,
        source_sha256=source_hash,
        backup_sha256=backup_hash,
        restored_sha256=restored_hash,
        source_bytes=source_bytes,
        backup_bytes=backup.stat().st_size,
        restored_bytes=restore.stat().st_size,
        reconciled=(
            source_hash == backup_hash == restored_hash
            and source_bytes == backup.stat().st_size == restore.stat().st_size
        ),
        verified_at=datetime.now(UTC),
    )


def assert_reconciled(receipt: BackupReceipt) -> None:
    """Fail closed when a backup/restore receipt does not reconcile."""
    if not receipt.reconciled:
        raise ValueError("backup, source and restored artifacts do not reconcile")
