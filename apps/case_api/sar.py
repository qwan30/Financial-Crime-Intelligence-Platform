from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from apps.case_api.mappers import (
    HypothesisResponse,
    SarReportResponse,
    flow_totals,
    format_utc_timestamp,
)
from fincrime.agent.tools import TraceNode
from fincrime.cases.investigation import PREFIX, findings
from fincrime.cases.models import AnalystFeedbackEvent, CaseSnapshot
from fincrime.evidence.models import EvidenceItem, EvidencePolarity

if TYPE_CHECKING:
    from fincrime.cases.pinning import PinnedTransaction


def _format_amount(amount: float, currency: str | None = None) -> str:
    unit = f" {currency}" if currency else ""
    if amount.is_integer():
        return f"{int(amount):,}{unit}"
    return f"{amount:,.2f}{unit}"


def _render_evidence_section(items: Sequence[EvidenceItem], empty_note: str) -> list[str]:
    if not items:
        return [empty_note]
    lines: list[str] = []
    for item in items:
        conf_str = f"{item.confidence:.2f}" if item.confidence is not None else "N/A"
        lines.append(
            f"- **`{item.evidence_id}`** (`{item.category.value}` | `{item.polarity.value}` | "
            f"Source: `{item.source_reference}` | Confidence: `{conf_str}`)"
        )
        lines.append(f"  - Snapshot UTC: `{format_utc_timestamp(item.snapshot_time)}`")
        lines.append(f"  - Integrity SHA-256: `{item.integrity_hash}`")
        lines.append(f"  - Summary: {item.payload_summary}")
    return lines


def build_sar_report(
    *,
    case: CaseSnapshot,
    evidence_items: Sequence[EvidenceItem],
    pins: Sequence[PinnedTransaction],
    feedback_events: Sequence[AnalystFeedbackEvent],
    hypothesis: HypothesisResponse,
    seed_node: TraceNode | None = None,
    generated_at: datetime | None = None,
) -> SarReportResponse:
    gen_dt = generated_at or datetime.now(UTC)
    gen_iso = format_utc_timestamp(gen_dt)

    supporting = sorted(
        (it for it in evidence_items if it.polarity == EvidencePolarity.SUPPORTING),
        key=lambda x: x.evidence_id,
    )
    mitigating = sorted(
        (it for it in evidence_items if it.polarity == EvidencePolarity.MITIGATING),
        key=lambda x: x.evidence_id,
    )
    investigations = findings(tuple(evidence_items))
    auxiliary = sorted(
        (
            it
            for it in evidence_items
            if it.polarity not in (EvidencePolarity.SUPPORTING, EvidencePolarity.MITIGATING)
            and not it.evidence_id.startswith(PREFIX)
        ),
        key=lambda x: x.evidence_id,
    )

    pin_count = len(pins)
    total_pinned_amount, by_currency = flow_totals(p.transaction for p in pins)
    flow_label = (
        ", ".join(_format_amount(amount, unit) for unit, amount in by_currency.items()) or "0"
    )
    latest = next(
        (fb for fb in feedback_events if fb.snapshot_hash == case.snapshot_hash),
        None,
    )
    latest_disposition = latest.disposition.value if latest else None
    review_status = latest.adjudication_status.value if latest else None
    disposition_label = latest_disposition or "UNREVIEWED"

    subject_parts = [f"`{case.seed_entity}`"]
    if seed_node is not None:
        if seed_node.account_holder_name:
            subject_parts.append(seed_node.account_holder_name)
        if seed_node.bank_short_name:
            subject_parts.append(f"({seed_node.bank_short_name})")
        if seed_node.risk_score is not None:
            subject_parts.append(f"[Risk: {seed_node.risk_score:.2f}]")
    subject_line = " ".join(subject_parts)

    lines: list[str] = [
        f"# DRAFT · Human review required · SAR / STR Forensic Dossier: `{case.case_id}`",
        "",
        "## Executive Metadata",
        "",
        "| Field | Value |",
        "| :--- | :--- |",
        f"| **Case ID** | `{case.case_id}` |",
        f"| **Subject / Seed Entity** | {subject_line} |",
        f"| **Case Created (UTC)** | `{format_utc_timestamp(case.created_at)}` |",
        f"| **Dossier Generated (UTC)** | `{gen_iso}` |",
        f"| **Snapshot SHA-256** | `{case.snapshot_hash}` |",
        f"| **Latest Analyst Disposition** | `{disposition_label}` |",
        f"| **Review of current snapshot** | `{review_status or 'UNREVIEWED'}` |",
        f"| **Pinned Edges** | `{pin_count}` |",
        f"| **Total Pinned Flow** | `{flow_label}` |",
        f"| **Evidence Count (Supporting / Mitigating)** | `{len(supporting)}` / `{len(mitigating)}` |",
        "",
        "## 1. Pinned Transactions",
        "",
    ]

    if pins:
        lines.extend(
            [
                "| Edge ID | Flow Route | Amount | Timestamp (UTC) | Typology | Analyst | Evidence ID |",
                "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for p in pins:
            tx = p.transaction
            ts_label = format_utc_timestamp(tx.timestamp) if tx.timestamp else "UNKNOWN"
            tag_label = p.typology_tag or "UNCLASSIFIED"
            lines.append(
                f"| `{p.edge_id}` | `{tx.source}` -> `{tx.target}` | "
                f"`{_format_amount(tx.flow_amount, tx.currency)}` | `{ts_label}` | "
                f"`{tag_label}` | `{p.analyst_id}` | `{p.evidence_id}` |"
            )
    else:
        lines.append("_No transaction edges have been pinned for this case snapshot._")

    lines.extend(
        [
            "",
            "## 2. Supporting Forensic Evidence",
            "",
            *_render_evidence_section(
                supporting, "_No supporting evidence items recorded on this snapshot._"
            ),
            "",
            "## 3. Mitigating & Countervailing Evidence",
            "",
            *_render_evidence_section(
                mitigating, "_No mitigating evidence items recorded on this snapshot._"
            ),
        ]
    )

    if investigations:
        lines.extend(["", "### Conditional attribution at the alerted account"])
        for item, finding in reversed(investigations):
            bound = finding.attribution
            state = "Current" if item == investigations[-1][0] else "Historical"
            interval = (
                f"[{bound.lower_vnd:,}, {bound.upper_vnd:,}] VND"
                if bound.lower_vnd is not None and bound.upper_vnd is not None
                else "Unknown"
            )
            lines.extend(
                [
                    f"- {state} revision {finding.revision} · {bound.status} · {interval}",
                    f"  - {item.evidence_id} · {item.source_reference} · {format_utc_timestamp(item.snapshot_time)} · {item.generation_method_version}",
                    f"  - Previous snapshot {finding.previous_snapshot} · analyst {finding.analyst}",
                    (
                        f"  - {finding.candidate.account_id} → {finding.candidate.entity_id} ({finding.selection.assessment}), "
                        f"reasons {', '.join(finding.candidate.reasons)}, sources {', '.join(finding.candidate.sources)}, "
                        f"conflicts {', '.join(finding.candidate.conflicts) or 'none recorded'}. No automatic merge."
                    ),
                    (
                        f"  - Opening funds {finding.balance_vnd if finding.balance_vnd is not None else 'unknown'} VND. "
                        f"Postings {', '.join(p.id for p in finding.postings)}. Debits in scope {', '.join(b.posting_id for b in bound.branches)}."
                    ),
                    f"  - {bound.reason} {'. '.join(bound.assumptions)}.",
                    f"  - Next evidence · {bound.next_evidence}",
                    *(
                        f"  - {p.id} · {p.source} → {p.target} · {p.amount_vnd:,} VND · "
                        f"{p.status} · available {format_utc_timestamp(p.available_at)}"
                        for p in finding.postings
                    ),
                ]
            )
    if auxiliary:
        lines.extend(
            [
                "",
                "### Auxiliary & Analyst Action Records",
                "",
                *_render_evidence_section(auxiliary, ""),
            ]
        )

    model_label = hypothesis.model_version or "LLM_OFF"
    lines.extend(
        [
            "",
            "## 4. AI Copilot Hypothesis Assessment",
            "",
            f"- **Status**: `{hypothesis.status}`",
            f"- **Model**: `{model_label}`",
            f"- **Summary**: {hypothesis.summary}",
        ]
    )
    if hypothesis.claims:
        lines.append("- **Material Grounded Claims**:")
        for idx, claim in enumerate(hypothesis.claims, start=1):
            cited = ", ".join(f"`{cid}`" for cid in claim.cited_evidence_ids)
            lines.append(f"  {idx}. {claim.claim_text} (Citations: {cited})")

    lines.extend(
        [
            "",
            "## 5. Analyst Adjudication & Audit Log",
            "",
        ]
    )
    if feedback_events:
        for fb in feedback_events:
            lines.append(
                f"- **`{fb.event_id}`** | `{format_utc_timestamp(fb.created_at)}` | "
                f"Analyst: `{fb.analyst_id}` | Disposition: `{fb.disposition.value}` | "
                f"Status: `{fb.adjudication_status.value}`"
            )
            lines.append(f"  - Bound Snapshot SHA-256: `{fb.snapshot_hash}`")
            lines.append(f"  - Rationale: {fb.reason}")
    else:
        lines.append("_No analyst adjudication decisions submitted yet._")

    lines.extend(
        [
            "",
            "---",
            f"_Cryptographic Snapshot Attestation: `{case.snapshot_hash}`_",
        ]
    )

    return SarReportResponse(
        case_id=case.case_id,
        generated_at=gen_iso,
        seed_entity=case.seed_entity,
        snapshot_hash=case.snapshot_hash,
        pin_count=pin_count,
        total_pinned_amount=total_pinned_amount,
        pinned_by_currency=by_currency,
        supporting_evidence_count=len(supporting),
        mitigating_evidence_count=len(mitigating),
        latest_disposition=latest_disposition,
        latest_adjudication_status=review_status,
        hypothesis_status=hypothesis.status,
        hypothesis_summary=hypothesis.summary,
        markdown_report="\n".join(lines),
    )
