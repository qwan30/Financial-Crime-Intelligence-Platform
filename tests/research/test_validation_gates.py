from __future__ import annotations

import json
from pathlib import Path

import pytest

from fincrime.cli import main
from fincrime.validation_gates import assess_independent_validation_gate


def _write(path: Path, payload: dict[str, object]) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_shared_archive_evidence_is_blocked(tmp_path: Path) -> None:
    overlap = _write(
        tmp_path / "overlap.json",
        {
            "status": "COMPLETE",
            "independent_holdout": False,
            "pairs": [{"shared_raw_ids": 10, "identical_transaction_tuples": 2}],
        },
    )
    eligibility = _write(
        tmp_path / "eligibility.json",
        {
            "status": "ASSESSED",
            "release_eligible": False,
            "research_verdict": "NO-GO",
            "uses": {
                "unseen_generator_generalisation": {"verdict": "NOT_EVALUABLE"},
            }
        },
    )
    receipt = assess_independent_validation_gate(overlap, eligibility)
    assert receipt.status == "BLOCKED_DATA"
    assert receipt.auto_disposition is False
    assert receipt.typology_holdout is False
    assert any("share raw entity" in reason for reason in receipt.reasons)


def test_missing_receipt_fails_closed(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unable to read"):
        assess_independent_validation_gate(tmp_path / "missing.json", tmp_path / "also-missing.json")


def test_explicit_independent_and_typology_passes(tmp_path: Path) -> None:
    overlap = _write(
        tmp_path / "overlap.json",
        {
            "status": "COMPLETE",
            "independent_holdout": True,
            "pairs": [{"shared_raw_ids": 0, "identical_transaction_tuples": 0}],
            "release_eligible": True,
            "research_verdict": "PASS",
        },
    )
    eligibility = _write(
        tmp_path / "eligibility.json",
        {
            "status": "ASSESSED",
            "release_eligible": True,
            "research_verdict": "PASS",
            "uses": {
                "unseen_generator_generalisation": {"verdict": "PASS"},
                "typology_holdout": {"verdict": "PASS"},
            }
        },
    )
    receipt = assess_independent_validation_gate(overlap, eligibility)
    assert receipt.status == "PASS"
    assert receipt.independent_holdout is True
    assert receipt.typology_holdout is True


def test_contradictory_overlap_cannot_pass(tmp_path: Path) -> None:
    overlap = _write(
        tmp_path / "overlap.json",
        {
            "status": "COMPLETE",
            "independent_holdout": True,
            "pairs": [{"shared_raw_ids": 1, "identical_transaction_tuples": 0}],
        },
    )
    eligibility = _write(
        tmp_path / "eligibility.json",
        {
            "status": "ASSESSED",
            "release_eligible": True,
            "research_verdict": "PASS",
            "uses": {
                "unseen_generator_generalisation": {"verdict": "PASS"},
                "typology_holdout": {"verdict": "PASS"},
            },
        },
    )
    receipt = assess_independent_validation_gate(overlap, eligibility)
    assert receipt.status == "BLOCKED_DATA"


def test_cli_returns_nonzero_for_blocked_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    overlap = _write(
        tmp_path / "overlap.json",
        {"status": "COMPLETE", "independent_holdout": False, "pairs": []},
    )
    eligibility = _write(tmp_path / "eligibility.json", {"uses": {}})
    monkeypatch.setattr(
        "sys.argv",
        [
            "fincrime",
            "validation-gate",
            "--overlap-receipt",
            str(overlap),
            "--eligibility-receipt",
            str(eligibility),
        ],
    )
    assert main() == 1
    assert '"status": "BLOCKED_DATA"' in capsys.readouterr().out
