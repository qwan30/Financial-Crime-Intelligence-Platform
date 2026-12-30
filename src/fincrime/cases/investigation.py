"""Case-bound discovery over the independent synthetic pilot ledger."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.engine import Engine

from fincrime.agent.tools import ReferentialIntegrityError, TraceEdge, TraceNode
from fincrime.cases.alert_bridge import _make_evidence_item
from fincrime.cases.attribution import Attribution, attribute
from fincrime.cases.canvas import SnapshotConflict
from fincrime.cases.ledger import Candidate, Identifier, Posting, pilot_ledger, search
from fincrime.cases.models import CaseSnapshot
from fincrime.cases.pinning import PinnedCase, PinningService
from fincrime.cases.service import CaseNotFound
from fincrime.evidence.models import (
    EvidenceCategory,
    EvidenceItem,
    EvidencePolarity,
    canonical_json_bytes,
    compute_sha256_hex,
)
from fincrime.storage.postgres import (
    advance_snapshot,
    case_snapshots,
    cases,
    evidence_items,
    put_evidence,
    put_graph_edge,
    put_graph_node,
    validate_jsonb_payload,
)

PILOT_CASE = "source:demo:fan-in-07:v1"
PILOT_SNAPSHOT = "ee3fabf3b007035c2d259edd83a69153f4b49186e317644142878d8e5d7a5cf4"
PREFIX = "ev:investigation:"


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    query: Identifier
    account_id: Identifier
    entity_id: Identifier
    assessment: Literal["candidate", "disputed"] = "candidate"
    edge_ids: tuple[Identifier, ...] = Field(max_length=40)
    include_opening: bool = Field(default=False, strict=True)


class Discovery(BaseModel):
    snapshot_hash: str
    cutoff: datetime
    candidates: tuple[Candidate, ...]
    transactions: tuple[Posting, ...]


class Finding(BaseModel):
    revision: int
    previous_snapshot: str
    analyst: str
    selection: Selection
    candidate: Candidate
    source_id: str
    source_version: int
    opening_at: datetime | None
    balance_vnd: int | None
    postings: tuple[Posting, ...]
    attribution: Attribution


class InvestigationResult(BaseModel):
    snapshot_hash: str
    evidence_id: str
    attribution: Attribution


def contains_investigation(engine: Engine) -> bool:
    with engine.connect() as conn:
        return (
            conn.scalar(
                select(evidence_items.c.evidence_id)
                .where(evidence_items.c.evidence_id.startswith(PREFIX))
                .limit(1)
            )
            is not None
        )


def _edge(p: Posting) -> TraceEdge:
    return TraceEdge(
        edge_id=f"{PILOT_CASE}:{p.id}",
        source=f"{PILOT_CASE}:{p.source}",
        target=f"{PILOT_CASE}:{p.target}",
        flow_amount=float(p.amount_vnd),
        currency=p.currency,
        relationship_type="SYNTHETIC_TRANSFER",
        identity_confidence=None,
        timestamp=p.event_time,
    )


def verify_pilot(view: PinnedCase) -> None:
    cs = view.case
    original = CaseSnapshot.create_new(
        case_id=cs.case_id,
        seed_entity=cs.seed_entity,
        created_at=cs.created_at,
        evidence_ids=tuple(i for i in cs.evidence_ids if i.startswith("ev:source:")),
        trace_edge_ids=tuple(f"{PILOT_CASE}:{i}" for i in ("t1", "t2", "t3")),
    )
    if original.snapshot_hash != PILOT_SNAPSHOT:
        raise ReferentialIntegrityError("Unexpected pilot source version")
    visible = {
        f"{PILOT_CASE}:{p.id}": _edge(p)
        for p in pilot_ledger().visible(cs.created_at)
        if p.status == "posted"
    }
    if not set(original.trace_edge_ids) <= set(cs.trace_edge_ids) or any(
        visible.get(e.edge_id) != e for e in view.edges
    ):
        raise ReferentialIntegrityError("Imported alert does not match the pilot ledger")


def discover(engine: Engine, query: str) -> Discovery:
    view = PinningService(engine).read(PILOT_CASE)
    verify_pilot(view)
    ledger = pilot_ledger()
    cutoff = view.case.created_at
    candidates = search(ledger, query, cutoff)
    accounts = {candidate.account_id for candidate in candidates}
    visible = [t for t in ledger.transactions if t.available_at <= cutoff]
    selected: dict[str, Posting] = {}
    for _ in range(3):
        adjacent = [
            p
            for p in visible
            if accounts.intersection((p.source, p.target)) or p.id.casefold() == query.casefold()
        ]
        for p in adjacent:
            selected[p.id] = p
        accounts.update(a for p in adjacent if p.status == "posted" for a in (p.source, p.target))
    return Discovery(
        snapshot_hash=view.case.snapshot_hash,
        cutoff=cutoff,
        candidates=candidates[:40],
        transactions=tuple(selected.values())[:40],
    )


def findings(items: tuple[EvidenceItem, ...]) -> list[tuple[EvidenceItem, Finding]]:
    history = []
    for item in items:
        if item.evidence_id.startswith(PREFIX):
            try:
                finding = Finding.model_validate_json(item.payload_summary)
            except ValueError as exc:
                raise ReferentialIntegrityError("Invalid investigation record") from exc
            if item.evidence_id != PREFIX + compute_sha256_hex(finding.model_dump(mode="json")):
                raise ReferentialIntegrityError("Investigation digest mismatch")
            history.append((item, finding))
    return sorted(history, key=lambda x: x[1].revision)


def investigate(
    engine: Engine, selection: Selection, analyst: str, expected: str
) -> InvestigationResult:
    with engine.begin() as conn:
        if conn.dialect.name == "sqlite":
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        row = conn.execute(
            select(cases).where(cases.c.case_id == PILOT_CASE).with_for_update()
        ).first()
        if row is None:
            raise CaseNotFound(PILOT_CASE)
        cs = validate_jsonb_payload(CaseSnapshot, row.payload)
        if cs.case_id != PILOT_CASE or canonical_json_bytes(cs.model_dump()) != row.canonical_bytes:
            raise ReferentialIntegrityError("Invalid case record")
        view = PinningService(engine).load_pinned_case(conn, cs)
        verify_pilot(view)
        prior = findings(view.evidence)
        if prior:
            item, last = prior[-1]
            if last.analyst == analyst and last.selection == selection:
                if expected != cs.snapshot_hash:
                    if expected != last.previous_snapshot:
                        raise SnapshotConflict()
                    prior_payload = conn.scalar(
                        select(case_snapshots.c.payload).where(
                            case_snapshots.c.case_id == cs.case_id,
                            case_snapshots.c.snapshot_hash == expected,
                        )
                    )
                    if not prior_payload:
                        raise ReferentialIntegrityError("Missing prior snapshot")
                    previous = validate_jsonb_payload(CaseSnapshot, prior_payload)
                    if set(cs.evidence_ids) != {*previous.evidence_ids, item.evidence_id}:
                        raise SnapshotConflict()
                return InvestigationResult(
                    snapshot_hash=cs.snapshot_hash,
                    evidence_id=item.evidence_id,
                    attribution=last.attribution,
                )
        if expected != cs.snapshot_hash:
            raise SnapshotConflict()
        ledger = pilot_ledger()
        cutoff = cs.created_at
        matches = [
            m
            for m in search(ledger, selection.query, cutoff)
            if (m.account_id, m.entity_id) == (selection.account_id, selection.entity_id)
        ]
        if len(matches) != 1:
            raise ValueError("Unknown candidate")
        visible = {p.id: p for p in ledger.visible(cutoff) if p.status == "posted"}
        chosen = set(selection.edge_ids)
        if len(chosen) != len(selection.edge_ids) or not chosen <= visible.keys():
            raise ValueError("Invalid edge selection")
        edge_ids = set(cs.trace_edge_ids)
        for key in sorted(chosen):
            edge = _edge(visible[key])
            if edge.edge_id in edge_ids:
                continue
            for node in (edge.source, edge.target):
                put_graph_node(
                    conn,
                    TraceNode(node_id=node, entity_type="ACCOUNT", is_seed=node == cs.seed_entity),
                )
            put_graph_edge(conn, edge)
            edge_ids.add(edge.edge_id)
        if len(edge_ids) > 40:
            raise ValueError("Edge budget exceeded")
        postings = tuple(p for p in visible.values() if _edge(p).edge_id in edge_ids)
        incoming = tuple(p for p in postings if p.target == "hub")
        outgoing = tuple(p for p in postings if p.source == "hub")
        end = max(p.posted_at for p in outgoing if p.posted_at is not None)
        complete = all(
            p in postings
            for p in ledger.transactions
            if "hub" in (p.source, p.target) and p.posted_at is not None and p.posted_at <= end
        )
        opening = ledger.opening_vnd["hub"] if selection.include_opening else None
        result = attribute(
            incoming=incoming,
            outgoing=outgoing,
            balance_vnd=opening,
            cutoff=cutoff,
            ledger_complete=complete,
        )
        finding = Finding(
            revision=len(prior) + 1,
            previous_snapshot=expected,
            analyst=analyst,
            selection=selection,
            candidate=matches[0],
            source_id=ledger.source_id,
            source_version=ledger.version,
            opening_at=ledger.opening_at if selection.include_opening else None,
            balance_vnd=opening,
            postings=postings,
            attribution=result,
        )
        data = finding.model_dump(mode="json")
        eid = PREFIX + compute_sha256_hex(data)
        evidence = _make_evidence_item(
            evidence_id=eid,
            category=EvidenceCategory.DERIVED,
            source_reference=f"{PILOT_CASE}:ledger:v{ledger.version}",
            polarity=EvidencePolarity.UNKNOWN,
            confidence=None,
            snapshot_time=cutoff,
            generation_method_version="conditional-vnd-v1",
            payload_summary=canonical_json_bytes(data).decode(),
        )
        put_evidence(conn, evidence)
        updated = CaseSnapshot.create_new(
            cs.case_id, cs.seed_entity, (*cs.evidence_ids, eid), tuple(edge_ids), cutoff
        )
        advance_snapshot(conn, updated)
        return InvestigationResult(
            snapshot_hash=updated.snapshot_hash, evidence_id=eid, attribution=result
        )
