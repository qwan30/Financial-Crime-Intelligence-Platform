from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from math import fsum
from typing import TYPE_CHECKING, Annotated, Literal

from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

from fincrime.agent.tools import TraceEdge, TypologyTag
from fincrime.cases.models import (
    AdjudicationStatus,
    AnalystFeedbackEvent,
    CaseSnapshot,
    Disposition,
)
from fincrime.evidence.models import EvidenceItem

if TYPE_CHECKING:
    from fincrime.agent.workflow import InvestigationHypothesis
    from fincrime.cases.canvas import CanvasTrace
    from fincrime.cases.pinning import PinnedTransaction


def to_camel(snake: str) -> str:
    components = snake.split("_")
    return components[0] + "".join(x.title() for x in components[1:])


class BaseDTO(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        alias_generator=to_camel,
        populate_by_name=True,
    )


class ErrorDetail(BaseDTO):
    code: str
    message: str


class SuccessEnvelope[T](BaseDTO):
    success: Literal[True] = True
    data: T
    error: None = None


class ErrorEnvelope(BaseDTO):
    success: Literal[False] = False
    data: None = None
    error: ErrorDetail


class CaseResponse(BaseDTO):
    case_id: str
    seed_entity: str
    evidence_ids: list[str]
    trace_edge_ids: list[str]
    created_at: str
    snapshot_hash: str


def flow_totals(edges: Iterable[TraceEdge]) -> tuple[float | None, dict[str, float]]:
    grouped: dict[str, list[float]] = {}
    for edge in edges:
        grouped.setdefault(edge.currency or "UNKNOWN", []).append(edge.flow_amount)
    totals = {unit: fsum(values) for unit, values in sorted(grouped.items())}
    return (next(iter(totals.values()), 0.0) if len(totals) <= 1 else None), totals


class CaseQueueItemResponse(BaseDTO):
    case_id: str
    seed_entity: str
    created_at: str
    snapshot_hash: str
    evidence_count: int
    trace_edge_count: int
    seed_risk_score: float | None = None
    missing_edge_count: int = 0
    max_risk_score: float | None = None
    total_flow_amount: float | None = 0.0
    flow_by_currency: dict[str, float] = Field(default_factory=dict)
    pin_count: int = 0
    feedback_count: int = 0
    latest_disposition: str | None = None
    latest_adjudication_status: str | None = None


class CaseListResult(BaseDTO):
    items: list[CaseQueueItemResponse]
    total: int


class FeedbackEventResponse(BaseDTO):
    event_id: str
    analyst_id: str
    case_id: str
    disposition: str
    reason: str
    created_at: str
    snapshot_hash: str
    model_version: str | None = None
    adjudication_status: str


class FeedbackListResult(BaseDTO):
    case_id: str
    items: list[FeedbackEventResponse]


class SarReportResponse(BaseDTO):
    case_id: str
    generated_at: str
    seed_entity: str
    snapshot_hash: str
    pin_count: int
    total_pinned_amount: float | None
    pinned_by_currency: dict[str, float]
    supporting_evidence_count: int
    mitigating_evidence_count: int
    latest_disposition: str | None = None
    latest_adjudication_status: str | None = None
    hypothesis_status: str
    hypothesis_summary: str
    markdown_report: str


class EvidenceResponse(BaseDTO):
    evidence_id: str
    category: str
    source_reference: str
    polarity: str
    snapshot_time: str
    generation_method_version: str
    payload_summary: str
    integrity_hash: str
    confidence: float | None = None


class TraceNodeResponse(BaseDTO):
    node_id: str
    entity_type: str
    risk_score: float | None = None
    is_seed: bool = False
    is_context: bool = False
    account_holder_name: str | None = None
    bank_short_name: str | None = None
    account_last4: str | None = None
    badge: TypologyTag | None = None


class TraceEdgeResponse(BaseDTO):
    edge_id: str
    source: str
    target: str
    flow_amount: float
    relationship_type: str
    identity_confidence: float | None
    currency: str | None = None
    timestamp: str | None = None


class TraceGraphResponse(BaseDTO):
    nodes: list[TraceNodeResponse]
    edges: list[TraceEdgeResponse]
    is_truncated: bool
    total_hops: int
    hop_by_node_id: dict[str, int] = Field(default_factory=dict)
    time_min: str | None = None
    time_max: str | None = None
    unknown_time_edge_count: int = 0


class MaterialClaimResponse(BaseDTO):
    claim_text: str
    cited_evidence_ids: list[str]


class HypothesisResponse(BaseDTO):
    hypothesis_id: str
    case_id: str
    status: str
    summary: str
    claims: list[MaterialClaimResponse]
    generated_at: str
    model_version: str | None = None


class PinnedEvidenceResponse(BaseDTO):
    edge_id: str
    evidence_id: str
    analyst_id: str
    typology_tag: TypologyTag | None = None
    updated_at: str
    transaction: TraceEdgeResponse


class PinEvidenceResult(BaseDTO):
    new_snapshot_hash: str = Field(serialization_alias="new_snapshot_hash")
    case: CaseResponse
    evidence: list[EvidenceResponse]
    pins: list[PinnedEvidenceResponse]


class PinEvidenceRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    edge_id: str = Field(min_length=1, max_length=128)
    analyst_id: str = Field(min_length=1, max_length=128)
    is_pinned: bool = Field(strict=True)
    typology_tag: TypologyTag | None = None

    @field_validator("edge_id", "analyst_id")
    @classmethod
    def _validate_non_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field must be non-blank after trimming")
        return stripped


class ExpandGraphRequest(BaseDTO):
    node_id: str
    known_edge_ids: list[str]
    snapshot_hash: str


class WorkbenchData(BaseDTO):
    case: CaseResponse
    evidence: list[EvidenceResponse]
    trace: TraceGraphResponse
    hypothesis: HypothesisResponse
    pins: list[PinnedEvidenceResponse] = Field(default_factory=list)
    pinning_available: bool = False
    hypothesis_snapshot_hash: str | None = None


class GenerateHypothesisRequest(BaseDTO):
    snapshot_hash: str


class GenerateHypothesisResult(BaseDTO):
    snapshot_hash: str
    hypothesis: HypothesisResponse


HypothesisEnvelope = Annotated[
    SuccessEnvelope[GenerateHypothesisResult] | ErrorEnvelope, Field(discriminator="success")
]
CaseEnvelope = Annotated[
    SuccessEnvelope[CaseResponse] | ErrorEnvelope, Field(discriminator="success")
]
CaseListEnvelope = Annotated[
    SuccessEnvelope[CaseListResult] | ErrorEnvelope, Field(discriminator="success")
]
WorkbenchEnvelope = Annotated[
    SuccessEnvelope[WorkbenchData] | ErrorEnvelope, Field(discriminator="success")
]
PinEvidenceEnvelope = Annotated[
    SuccessEnvelope[PinEvidenceResult] | ErrorEnvelope, Field(discriminator="success")
]
TraceEnvelope = Annotated[
    SuccessEnvelope[TraceGraphResponse] | ErrorEnvelope, Field(discriminator="success")
]
FeedbackEnvelope = Annotated[
    SuccessEnvelope[dict[str, str]] | ErrorEnvelope, Field(discriminator="success")
]
FeedbackListEnvelope = Annotated[
    SuccessEnvelope[FeedbackListResult] | ErrorEnvelope, Field(discriminator="success")
]
SarReportEnvelope = Annotated[
    SuccessEnvelope[SarReportResponse] | ErrorEnvelope, Field(discriminator="success")
]


class CreateCaseRequest(BaseDTO):
    case_id: str = Field(min_length=1, max_length=128)
    seed_entity: str = Field(min_length=1, max_length=128)
    evidence_ids: list[str] = Field(default_factory=list, max_length=1000)
    trace_edge_ids: list[str] = Field(default_factory=list, max_length=1000)
    created_at: AwareDatetime | None = None
    snapshot_hash: str = Field(min_length=64, max_length=64)


class FeedbackRequest(BaseDTO):
    analyst_id: str = Field(min_length=1, max_length=128)
    disposition: Disposition
    reason: str = Field(min_length=1, max_length=2000)
    model_version: str | None = Field(default=None, max_length=128)
    event_id: str | None = Field(default=None, max_length=128)
    created_at: AwareDatetime | None = None
    snapshot_hash: str | None = Field(default=None, min_length=64, max_length=64)
    adjudication_status: AdjudicationStatus = AdjudicationStatus.PENDING

    @field_validator("analyst_id", "reason")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Field must be non-blank")
        return value.strip()


def format_utc_timestamp(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def error_response(
    status_code: int,
    code: str,
    message: str,
    *,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        headers=dict(headers) if headers else None,
        content={
            "success": False,
            "data": None,
            "error": {"code": code, "message": message},
        },
    )


def to_case_response(cs: CaseSnapshot) -> CaseResponse:
    return CaseResponse(
        case_id=cs.case_id,
        seed_entity=cs.seed_entity,
        evidence_ids=list(cs.evidence_ids),
        trace_edge_ids=list(cs.trace_edge_ids),
        created_at=format_utc_timestamp(cs.created_at),
        snapshot_hash=cs.snapshot_hash,
    )


def to_feedback_event_response(ev: AnalystFeedbackEvent) -> FeedbackEventResponse:
    return FeedbackEventResponse(
        event_id=ev.event_id,
        analyst_id=ev.analyst_id,
        case_id=ev.case_id,
        disposition=ev.disposition.value,
        reason=ev.reason,
        created_at=format_utc_timestamp(ev.created_at),
        snapshot_hash=ev.snapshot_hash,
        model_version=ev.model_version,
        adjudication_status=ev.adjudication_status.value,
    )


def to_evidence_response(item: EvidenceItem) -> EvidenceResponse:
    return EvidenceResponse(
        evidence_id=item.evidence_id,
        category=item.category.value,
        source_reference=item.source_reference,
        polarity=item.polarity.value,
        snapshot_time=format_utc_timestamp(item.snapshot_time),
        generation_method_version=item.generation_method_version,
        payload_summary=item.payload_summary,
        integrity_hash=item.integrity_hash,
        confidence=item.confidence,
    )


def to_trace_edge_response(edge: TraceEdge) -> TraceEdgeResponse:
    return TraceEdgeResponse(
        edge_id=edge.edge_id,
        source=edge.source,
        target=edge.target,
        flow_amount=edge.flow_amount,
        relationship_type=edge.relationship_type,
        identity_confidence=edge.identity_confidence,
        currency=edge.currency,
        timestamp=edge.timestamp.isoformat() if edge.timestamp else None,
    )


def to_pinned_evidence_response(pin: PinnedTransaction) -> PinnedEvidenceResponse:
    return PinnedEvidenceResponse(
        edge_id=pin.edge_id,
        evidence_id=pin.evidence_id,
        analyst_id=pin.analyst_id,
        typology_tag=pin.typology_tag,
        updated_at=format_utc_timestamp(pin.updated_at),
        transaction=to_trace_edge_response(pin.transaction),
    )


def to_trace_graph_response(trace_res: CanvasTrace) -> TraceGraphResponse:
    return TraceGraphResponse(
        nodes=[
            TraceNodeResponse(
                node_id=n.node_id,
                entity_type=n.entity_type,
                risk_score=n.risk_score,
                is_seed=n.is_seed,
                is_context=n.is_context,
                account_holder_name=n.account_holder_name,
                bank_short_name=n.bank_short_name,
                account_last4=n.account_last4,
                badge=n.badge,
            )
            for n in trace_res.graph.nodes
        ],
        edges=[to_trace_edge_response(e) for e in trace_res.graph.edges],
        is_truncated=trace_res.graph.is_truncated,
        total_hops=trace_res.graph.total_hops,
        hop_by_node_id=trace_res.hop_by_node_id,
        time_min=trace_res.time_min.isoformat() if trace_res.time_min else None,
        time_max=trace_res.time_max.isoformat() if trace_res.time_max else None,
        unknown_time_edge_count=trace_res.unknown_time_edge_count,
    )


def to_hypothesis_response(res: InvestigationHypothesis) -> HypothesisResponse:
    return HypothesisResponse(
        hypothesis_id=res.hypothesis_id,
        case_id=res.case_id,
        status=res.status.value,
        summary=res.summary,
        claims=[
            MaterialClaimResponse(
                claim_text=c.claim_text,
                cited_evidence_ids=list(c.cited_evidence_ids),
            )
            for c in res.claims
        ],
        generated_at=format_utc_timestamp(res.generated_at),
        model_version=res.model_version,
    )
