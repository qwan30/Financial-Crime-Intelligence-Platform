from __future__ import annotations

from datetime import UTC
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select

from fincrime.agent.tools import ReferentialIntegrityError, TraceEdge, TraceNode
from fincrime.cases.alert_bridge import (
    _make_evidence_item,
    _prepare_storage_engine,
    build_event_snapshot,
)
from fincrime.cases.models import CaseSnapshot
from fincrime.cases.service import CaseConflict
from fincrime.evidence.models import (
    EvidenceCategory,
    EvidencePolarity,
    canonical_json_bytes,
    compute_sha256_hex,
)
from fincrime.graph.events import TransactionEvent
from fincrime.storage.postgres import (
    case_snapshots,
    cases,
    evidence_items,
    put_case,
    put_evidence,
    put_graph_edge,
    put_graph_node,
    read_graph_edges,
    validate_jsonb_payload,
)
from fincrime.tracing.candidates import generate_candidates
from fincrime.tracing.models import AccountSeed, TraceExport, TraceRequest, format_iso_datetime

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")]


class SourceTransfer(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    id: Identifier
    source: Identifier
    target: Identifier
    amount_vnd: int = Field(strict=True, gt=0, le=2**53 - 1)
    event_time: AwareDatetime
    available_at: AwareDatetime

    @model_validator(mode="after")
    def check_times(self) -> Self:
        if self.available_at < self.event_time:
            raise ValueError("Transfer cannot be available before it occurred")
        return self


class SourceAlert(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    dataset: Literal["synthetic-vnd"]
    organization: Identifier
    alert_id: Identifier
    version: int = Field(strict=True, ge=1, le=999999)
    account: Identifier
    rule: Identifier
    detected_at: AwareDatetime
    cutoff: AwareDatetime
    due_at: AwareDatetime
    missing_sources: tuple[Identifier, ...] = Field(max_length=32)
    transactions: tuple[SourceTransfer, ...] = Field(min_length=1, max_length=15000)

    @model_validator(mode="after")
    def validate_alert(self) -> Self:
        if self.detected_at > self.cutoff or self.due_at < self.detected_at:
            raise ValueError("Invalid detection, cutoff or due time")
        if len({t.id for t in self.transactions}) != len(self.transactions):
            raise ValueError("Duplicate transaction ID")
        if (
            sum(t.amount_vnd for t in self.transactions if t.available_at <= self.cutoff)
            > 2**53 - 1
        ):
            raise ValueError("Eligible VND total exceeds exact graph range")
        return self

    def case_id(self, version: int) -> str:
        return f"source:{self.organization}:{self.alert_id}:v{version}"


class IntakeReceipt(BaseModel):
    case_id: str
    previous_case_id: str | None
    snapshot_hash: str
    edge_count: int
    excluded_late: int
    trace_status: str
    stop_reasons: tuple[str, ...]


def import_alert(alert: SourceAlert, database_url: str) -> IntakeReceipt:
    case_id = alert.case_id(alert.version)
    previous = alert.case_id(alert.version - 1) if alert.version > 1 else None
    ordered = sorted(alert.transactions, key=lambda t: t.id)
    eligible = [
        TransactionEvent(
            edge_id=tx.id,
            source_id=tx.source,
            target_id=tx.target,
            amount=float(tx.amount_vnd),
            event_time=tx.event_time.astimezone(UTC),
        )
        for tx in ordered
        if tx.available_at <= alert.cutoff
    ]
    if not eligible or not any(alert.account in (tx.source_id, tx.target_id) for tx in eligible):
        raise ValueError("No eligible transaction for the requested account")
    snapshot = build_event_snapshot(eligible, case_id, alert.cutoff.astimezone(UTC))
    request = TraceRequest(
        seed=AccountSeed(account_id=alert.account),
        direction="both",
        window_start=min(tx.event_time for tx in eligible),
        window_end=snapshot.cutoff,
        max_hops=3,
        max_edges=40,
    )
    result = generate_candidates(snapshot, request)
    export = TraceExport.create(snapshot.descriptor, request, result)
    batch = alert.model_dump(mode="json", exclude={"transactions", "missing_sources"})
    batch["transactions"] = [tx.model_dump(mode="json") for tx in ordered]
    batch["missing_sources"] = sorted(alert.missing_sources)
    digest = compute_sha256_hex({"input": batch, "trace": export.result_sha256})
    late = len(ordered) - len(eligible)
    uncertain = any(
        "SAME_TIMESTAMP_ORDER_UNKNOWN" in s.reason_codes for p in result.paths for s in p.steps
    )
    evidence = _make_evidence_item(
        evidence_id=f"ev:source:{digest}",
        category=EvidenceCategory.TRACE,
        source_reference=case_id,
        polarity=EvidencePolarity.UNKNOWN,
        confidence=None,
        snapshot_time=snapshot.cutoff,
        generation_method_version="synthetic-intake-v1",
        payload_summary=(
            f"synthetic-vnd alert {case_id}, account={alert.account}, rule={alert.rule}, "
            f"detected={format_iso_datetime(alert.detected_at)}, cutoff={format_iso_datetime(snapshot.cutoff)}, "
            f"due={format_iso_datetime(alert.due_at)}, previous={previous or 'NONE'}, "
            f"initial_review=PENDING, missing={','.join(sorted(alert.missing_sources)) or 'NONE_REPORTED'}, "
            f"eligible={len(eligible)}, excluded_late={late}, trace={result.status}, "
            f"stop_reasons={','.join(result.stop_reasons) or 'NONE'}, "
            f"same_timestamp_order_unknown={uncertain}, trace_sha256={export.result_sha256}. "
            "Candidate paths do not establish attribution of funds."
        ),
    )
    edges = [
        TraceEdge(
            edge_id=f"{case_id}:{tx.edge_id}",
            source=f"{case_id}:{tx.source_id}",
            target=f"{case_id}:{tx.target_id}",
            flow_amount=tx.amount,
            currency="VND",
            relationship_type="SYNTHETIC_TRANSFER",
            identity_confidence=None,
            timestamp=tx.event_time,
        )
        for tx in result.transactions
    ]
    case = CaseSnapshot.create_new(
        case_id=case_id,
        seed_entity=f"{case_id}:{alert.account}",
        evidence_ids=(evidence.evidence_id,),
        trace_edge_ids=tuple(e.edge_id for e in edges),
        created_at=snapshot.cutoff,
    )
    receipt = IntakeReceipt(
        case_id=case_id,
        previous_case_id=previous,
        snapshot_hash=case.snapshot_hash,
        edge_count=len(edges),
        excluded_late=late,
        trace_status=result.status,
        stop_reasons=result.stop_reasons,
    )
    engine = _prepare_storage_engine(database_url)
    try:
        with engine.begin() as conn:
            if conn.dialect.name == "sqlite":
                conn.exec_driver_sql("BEGIN IMMEDIATE")
            else:
                conn.execute(
                    select(func.pg_advisory_xact_lock(func.hashtext("source-alert-scope")))
                )
            prefix = f"source:{alert.organization}:"
            other = (
                select(cases.c.case_id)
                .where(
                    cases.c.case_id.startswith("source:"),
                    func.substr(cases.c.case_id, 1, len(prefix)) != prefix,
                )
                .limit(1)
            )
            if conn.scalar(other) is not None:
                raise CaseConflict("Use a separate database for each source organization")
            if previous:
                prior = conn.scalar(select(cases.c.payload).where(cases.c.case_id == previous))
                if not prior or not any(
                    e.startswith("ev:source:")
                    for e in validate_jsonb_payload(CaseSnapshot, prior).evidence_ids
                ):
                    raise CaseConflict("Previous source alert version missing")
            if conn.scalar(select(cases.c.case_id).where(cases.c.case_id == case_id)):
                original = conn.scalar(
                    select(case_snapshots.c.payload).where(
                        case_snapshots.c.case_id == case_id,
                        case_snapshots.c.snapshot_hash == case.snapshot_hash,
                    )
                )
                if original and validate_jsonb_payload(CaseSnapshot, original) == case:
                    stored = read_graph_edges(conn, case.trace_edge_ids)
                    saved = conn.execute(
                        select(evidence_items).where(
                            evidence_items.c.evidence_id == evidence.evidence_id
                        )
                    ).first()
                    if (
                        stored != {edge.edge_id: edge for edge in edges}
                        or saved is None
                        or saved.payload != evidence.model_dump(mode="json")
                        or saved.canonical_bytes != canonical_json_bytes(evidence.model_dump())
                    ):
                        raise ReferentialIntegrityError(
                            "Source alert records no longer match the original import"
                        )
                    return receipt
                raise CaseConflict("Alert version already used with different content")
            for node in sorted({n for edge in edges for n in (edge.source, edge.target)}):
                put_graph_node(
                    conn,
                    TraceNode(
                        node_id=node, entity_type="ACCOUNT", is_seed=node == case.seed_entity
                    ),
                )
            for edge in edges:
                put_graph_edge(conn, edge)
            put_evidence(conn, evidence)
            put_case(conn, case)
        return receipt
    finally:
        engine.dispose()
