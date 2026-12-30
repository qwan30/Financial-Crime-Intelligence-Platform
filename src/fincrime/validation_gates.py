"""Fail-closed validation gates for research promotion evidence.

The gate consumes receipts produced by the dataset audit. It never infers
independence from archive names or from a clean temporal split.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

GateStatus = Literal["PASS", "BLOCKED_DATA", "NOT_EVALUABLE"]


class ValidationGateReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    gate: Literal["independent_generator_and_typology"]
    status: GateStatus
    auto_disposition: bool = False
    independent_holdout: bool
    typology_holdout: bool
    reasons: tuple[str, ...] = Field(min_length=1)
    evidence_paths: tuple[str, ...] = Field(min_length=1)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"unable to read validation receipt: {path}") from exc
    if not isinstance(payload, dict):
        raise TypeError(f"validation receipt must contain a JSON object: {path}")
    return payload


def assess_independent_validation_gate(
    overlap_receipt: Path,
    eligibility_receipt: Path,
) -> ValidationGateReceipt:
    """Assess independent-generator and typology evidence without guessing.

    A receipt passes only when the source audit proves independent archives,
    the eligibility audit marks unseen-generator generalisation as evaluated,
    and an explicit independently labelled typology holdout is present.
    """
    overlap = _read_json(overlap_receipt)
    eligibility = _read_json(eligibility_receipt)
    reasons: list[str] = []

    overlap_complete = overlap.get("status") == "COMPLETE"
    if not overlap_complete:
        reasons.append("source overlap receipt is not COMPLETE")
    independent_holdout = overlap.get("independent_holdout") is True
    if not independent_holdout:
        reasons.append("source overlap receipt does not prove independent archives")
    pairs = overlap.get("pairs")
    pairwise_overlap_clear = False
    if isinstance(pairs, list) and pairs:
        pairwise_overlap_clear = True
        shared_ids: list[object] = []
        shared_tuples: list[object] = []
        for pair in pairs:
            if not isinstance(pair, dict):
                pairwise_overlap_clear = False
                continue
            shared_ids.append(pair.get("shared_raw_ids"))
            shared_tuples.append(pair.get("identical_transaction_tuples"))
        if any(
            not isinstance(value, int) or isinstance(value, bool) or value < 0
            for value in (*shared_ids, *shared_tuples)
        ):
            pairwise_overlap_clear = False
        if any(isinstance(value, int) and value > 0 for value in shared_ids):
            reasons.append("source archives share raw entity identifiers")
            pairwise_overlap_clear = False
        if any(isinstance(value, int) and value > 0 for value in shared_tuples):
            reasons.append("source archives share transaction tuples")
            pairwise_overlap_clear = False
    else:
        reasons.append("source overlap receipt has no pairwise overlap evidence")
    if not pairwise_overlap_clear and not reasons:
        reasons.append("source overlap receipt is malformed")

    uses = eligibility.get("uses")
    unseen_verdict: object = None
    typology_verdict: object = None
    if isinstance(uses, dict):
        unseen = uses.get("unseen_generator_generalisation")
        if isinstance(unseen, dict):
            unseen_verdict = unseen.get("verdict")
        typology = uses.get("typology_holdout")
        if isinstance(typology, dict):
            typology_verdict = typology.get("verdict")
    if unseen_verdict != "PASS":
        reasons.append(
            f"unseen-generator generalisation is {unseen_verdict or 'missing'}, not PASS"
        )
    typology_holdout = typology_verdict == "PASS"
    if not typology_holdout:
        reasons.append("independent typology holdout with labels is missing or not PASS")

    eligibility_approved = (
        eligibility.get("status") in {"ASSESSED", "COMPLETE"}
        and eligibility.get("release_eligible") is True
        and eligibility.get("research_verdict") in {"GO", "PASS"}
    )
    if not eligibility_approved:
        reasons.append("eligibility receipt is not approved for release")

    status: GateStatus
    if (
        overlap_complete
        and independent_holdout
        and pairwise_overlap_clear
        and unseen_verdict == "PASS"
        and typology_holdout
        and eligibility_approved
    ):
        status = "PASS"
        reasons = ["independent generator and typology evidence passed"]
    elif overlap.get("status") in {"COMPLETE", "ASSESSED"}:
        status = "BLOCKED_DATA"
    else:
        status = "NOT_EVALUABLE"

    return ValidationGateReceipt(
        gate="independent_generator_and_typology",
        status=status,
        independent_holdout=independent_holdout,
        typology_holdout=typology_holdout,
        reasons=tuple(dict.fromkeys(reasons)),
        evidence_paths=(str(overlap_receipt), str(eligibility_receipt)),
    )
