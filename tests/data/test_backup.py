from __future__ import annotations

import json
from pathlib import Path

import pytest

from fincrime.cli import main
from fincrime.data.backup import assert_reconciled, run_backup_restore_drill


def test_backup_restore_drill_reconciles_bytes(tmp_path: Path) -> None:
    source = tmp_path / "source.dump"
    backup = tmp_path / "backup.dump"
    restore = tmp_path / "restore.dump"
    source.write_bytes(b"tenant-safe-fixture\x00" * 32)

    receipt = run_backup_restore_drill(source, backup, restore)

    assert receipt.reconciled is True
    assert receipt.source_sha256 == receipt.backup_sha256 == receipt.restored_sha256
    assert source.read_bytes() == restore.read_bytes()
    assert_reconciled(receipt)


def test_backup_restore_drill_never_overwrites(tmp_path: Path) -> None:
    source = tmp_path / "source.dump"
    backup = tmp_path / "backup.dump"
    restore = tmp_path / "restore.dump"
    source.write_bytes(b"first")
    backup.write_bytes(b"existing")

    with pytest.raises(FileExistsError):
        run_backup_restore_drill(source, backup, restore)


def test_cli_backup_restore_drill_emits_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "source.dump"
    source.write_bytes(b"cli-fixture")
    monkeypatch.setattr(
        "sys.argv",
        [
            "fincrime",
            "backup-restore-drill",
            "--source", str(source),
            "--backup", str(tmp_path / "backup.dump"),
            "--restore", str(tmp_path / "restore.dump"),
        ],
    )

    assert main() == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["reconciled"] is True
