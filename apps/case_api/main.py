from __future__ import annotations

import os
import threading
import time
from collections import OrderedDict
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, FastAPI, Header, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.routing import Match

from apps.case_api.auth import (
    AuthConfig,
    AuthMode,
    AuthPrincipal,
    CaseApiAuthError,
    SlidingWindowRateLimiter,
    enforce_analyst_match,
)
from apps.case_api.mappers import (
    BaseDTO,
    CaseEnvelope,
    CaseListEnvelope,
    CaseListResult,
    CaseQueueItemResponse,
    CaseResponse,
    CreateCaseRequest,
    ErrorDetail,
    ErrorEnvelope,
    EvidenceResponse,
    ExpandGraphRequest,
    FeedbackEnvelope,
    FeedbackEventResponse,
    FeedbackListEnvelope,
    FeedbackListResult,
    FeedbackRequest,
    GenerateHypothesisRequest,
    GenerateHypothesisResult,
    HypothesisEnvelope,
    HypothesisResponse,
    MaterialClaimResponse,
    PinEvidenceEnvelope,
    PinEvidenceRequest,
    PinEvidenceResult,
    PinnedEvidenceResponse,
    SarReportEnvelope,
    SarReportResponse,
    SuccessEnvelope,
    TraceEdgeResponse,
    TraceEnvelope,
    TraceGraphResponse,
    TraceNodeResponse,
    WorkbenchData,
    WorkbenchEnvelope,
    error_response,
    format_utc_timestamp,
    to_camel,
    to_case_response,
    to_evidence_response,
    to_feedback_event_response,
    to_hypothesis_response,
    to_pinned_evidence_response,
    to_trace_graph_response,
)
from apps.case_api.sar import build_sar_report
from fincrime.agent.settings import DeepSeekSettings
from fincrime.agent.tools import (
    GraphRepository,
    InMemoryGraphRepository,
    ReferentialIntegrityError,
    TraceEdge,
    TraceNode,
)
from fincrime.cases.models import AnalystFeedbackEvent, CaseSnapshot
from fincrime.cases.service import (
    CaseConflict,
    CaseNotFound,
    CaseService,
    FeedbackConflict,
)
from fincrime.evidence.models import compute_sha256_hex
from fincrime.evidence.store import EvidenceNotFound, EvidenceStore
from fincrime.monitoring.metrics import (
    API_REQUEST_LATENCY,
    API_REQUESTS_TOTAL,
    render_prometheus_metrics,
)

__all__ = [
    "BaseDTO",
    "CaseEnvelope",
    "CaseListEnvelope",
    "CaseListResult",
    "CaseQueueItemResponse",
    "CaseResponse",
    "CreateCaseRequest",
    "ErrorDetail",
    "ErrorEnvelope",
    "EvidenceResponse",
    "ExpandGraphRequest",
    "FeedbackEnvelope",
    "FeedbackEventResponse",
    "FeedbackListEnvelope",
    "FeedbackListResult",
    "FeedbackRequest",
    "GenerateHypothesisRequest",
    "GenerateHypothesisResult",
    "HypothesisEnvelope",
    "HypothesisResponse",
    "MaterialClaimResponse",
    "PinEvidenceEnvelope",
    "PinEvidenceRequest",
    "PinEvidenceResult",
    "PinnedEvidenceResponse",
    "SarReportEnvelope",
    "SarReportResponse",
    "SuccessEnvelope",
    "TraceEdgeResponse",
    "TraceEnvelope",
    "TraceGraphResponse",
    "TraceNodeResponse",
    "WorkbenchData",
    "WorkbenchEnvelope",
    "app",
    "create_app",
    "get_case_service",
    "get_evidence_store",
    "get_graph_repo",
    "get_settings",
    "to_camel",
]


@dataclass(slots=True)
class _InFlightLock:
    lock: threading.Lock = field(default_factory=threading.Lock)
    waiters: int = 0


def _cache_get(
    cache: OrderedDict[tuple[str, str], HypothesisResponse],
    key: tuple[str, str],
) -> HypothesisResponse | None:
    if key not in cache:
        return None
    cache.move_to_end(key)
    return cache[key]


def _cache_put(
    cache: OrderedDict[tuple[str, str], HypothesisResponse],
    key: tuple[str, str],
    value: HypothesisResponse,
    max_entries: int,
) -> None:
    case_id = key[0]
    for stale_key in [k for k in cache if k[0] == case_id]:
        del cache[stale_key]
    if max_entries <= 0:
        return
    cache[key] = value
    cache.move_to_end(key)
    while len(cache) > max_entries:
        cache.popitem(last=False)


def _resolve_route_template(request: Request) -> str:
    matched_route = request.scope.get("route")
    route_path = getattr(matched_route, "path", None)
    if isinstance(route_path, str):
        return route_path
    for route in request.app.routes:
        match, _ = route.matches(request.scope)
        if match == Match.FULL:
            candidate = getattr(route, "path", None)
            if isinstance(candidate, str):
                return candidate
    return "UNMATCHED"


def _compute_case_graph_metrics(
    cs: CaseSnapshot,
    graph_repo: GraphRepository,
) -> tuple[float | None, float]:
    edges: tuple[TraceEdge, ...] = ()
    if cs.trace_edge_ids:
        try:
            edges = graph_repo.get_edges(cs.trace_edge_ids)
        except ReferentialIntegrityError:
            hydrated: list[TraceEdge] = []
            for eid in cs.trace_edge_ids:
                try:
                    hydrated.extend(graph_repo.get_edges((eid,)))
                except ReferentialIntegrityError:
                    continue
            edges = tuple(hydrated)

    total_flow_amount = float(sum(e.flow_amount for e in edges))

    candidate_node_ids: set[str] = {cs.seed_entity}
    for edge in edges:
        candidate_node_ids.add(edge.source)
        candidate_node_ids.add(edge.target)

    risk_scores: list[float] = []
    for nid in candidate_node_ids:
        try:
            node = graph_repo.get_node(nid)
        except ReferentialIntegrityError:
            continue
        if node.risk_score is not None:
            risk_scores.append(node.risk_score)

    max_risk_score = max(risk_scores) if risk_scores else None
    return max_risk_score, total_flow_amount


def _load_pin_counts(engine: Any, case_ids: Sequence[str]) -> dict[str, int]:
    if engine is None or not case_ids:
        return {}
    from sqlalchemy import func, select

    from fincrime.storage.postgres import case_evidence

    stmt = (
        select(case_evidence.c.case_id, func.count())
        .where(
            case_evidence.c.case_id.in_(case_ids),
            case_evidence.c.is_pinned.is_(True),
        )
        .group_by(case_evidence.c.case_id)
    )
    with engine.connect() as conn:
        rows = conn.execute(stmt).all()
    return {str(row[0]): int(row[1]) for row in rows}


def _resolve_cached_or_fallback_hypothesis(
    request: Request,
    cs: CaseSnapshot,
    settings_dep: DeepSeekSettings,
) -> tuple[HypothesisResponse, str | None]:
    cache_key = (cs.case_id, cs.snapshot_hash)
    with request.app.state.global_cache_lock:
        cached_hyp = _cache_get(request.app.state.hypothesis_cache, cache_key)

    if cached_hyp is not None:
        return cached_hyp, cs.snapshot_hash

    ai_status = "INSUFFICIENT_EVIDENCE" if not cs.evidence_ids else "AI_UNAVAILABLE"
    ai_summary = (
        "AI provider disabled (LLM_OFF mode)"
        if getattr(request.app.state, "deepseek_provider", None) is None
        or getattr(settings_dep, "api_key", None) is None
        else "Hypothesis not generated for this snapshot"
    )
    return (
        HypothesisResponse(
            hypothesis_id=f"hyp-avail-{cs.case_id}",
            case_id=cs.case_id,
            status=ai_status,
            summary=ai_summary,
            claims=[],
            generated_at=format_utc_timestamp(datetime.now(UTC)),
            model_version=None,
        ),
        None,
    )


def get_case_service(request: Request) -> CaseService:
    return cast(CaseService, request.app.state.case_service)


def get_evidence_store(request: Request) -> EvidenceStore:
    return cast(EvidenceStore, request.app.state.evidence_store)


def get_graph_repo(request: Request) -> GraphRepository:
    return cast(GraphRepository, request.app.state.graph_repo)


def get_settings(request: Request) -> DeepSeekSettings:
    return cast(DeepSeekSettings, request.app.state.settings)


def require_case_auth(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> AuthPrincipal:
    if getattr(request.app.state, "auth_explicit", False):
        cfg: AuthConfig = request.app.state.auth_config
    else:
        cfg = AuthConfig.from_sources()
    return cfg.authenticate(authorization)


CaseServiceDep = Annotated[CaseService, Depends(get_case_service)]
EvidenceStoreDep = Annotated[EvidenceStore, Depends(get_evidence_store)]
GraphRepoDep = Annotated[GraphRepository, Depends(get_graph_repo)]
SettingsDep = Annotated[DeepSeekSettings, Depends(get_settings)]
AuthPrincipalDep = Annotated[AuthPrincipal, Depends(require_case_auth)]


def create_app(
    case_service: CaseService | None = None,
    evidence_store: EvidenceStore | None = None,
    graph_repo: GraphRepository | None = None,
    settings: DeepSeekSettings | None = None,
    deepseek_provider: Any = None,
    *,
    database_url: str | None = None,
    auth_token: str | None = None,
    auth_tokens: str | None = None,
    auth_mode: AuthMode | None = None,
    hypothesis_rpm: int | None = None,
    hypothesis_cache_max_entries: int = 256,
) -> FastAPI:
    if hypothesis_cache_max_entries <= 0:
        raise ValueError(
            f"hypothesis_cache_max_entries must be positive, got {hypothesis_cache_max_entries}"
        )
    initial_auth_config = AuthConfig.from_sources(
        token=auth_token,
        tokens=auth_tokens,
        mode=auth_mode,
    )
    auth_explicit = any(v is not None for v in (auth_token, auth_tokens, auth_mode))
    rate_limiter = SlidingWindowRateLimiter(rpm=hypothesis_rpm)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        resolved_db_url = database_url or os.getenv("DATABASE_URL")
        engine = None
        http_client = None
        if (
            case_service is None and evidence_store is None and graph_repo is None
        ) and resolved_db_url:
            from fincrime.storage.postgres import (
                PostgresCaseRepository,
                PostgresEvidenceRepository,
                PostgresGraphRepository,
                create_storage_engine,
                ensure_storage_schema,
            )

            try:
                engine = create_storage_engine(resolved_db_url)
                ensure_storage_schema(engine)
            except Exception as exc:
                if engine is not None:
                    engine.dispose()
                raise RuntimeError(f"Database connection or schema check failed: {exc}") from exc

            pg_ev_repo = PostgresEvidenceRepository(engine)
            pg_ev_store = EvidenceStore(repository=pg_ev_repo)
            pg_case_repo = PostgresCaseRepository(engine)
            pg_case_service = CaseService(evidence_store=pg_ev_store, repository=pg_case_repo)
            pg_graph_repo = PostgresGraphRepository(engine)

            app.state.engine = engine
            app.state.evidence_store = pg_ev_store
            app.state.case_service = pg_case_service
            app.state.graph_repo = pg_graph_repo
            app.state.pinning_available = True
        else:
            app.state.engine = None
            app.state.pinning_available = False

        if deepseek_provider is not None:
            app.state.deepseek_provider = deepseek_provider
        else:
            api_key_str = os.getenv("DEEPSEEK_API_KEY")
            if api_key_str:
                import httpx
                from pydantic import SecretStr

                from fincrime.agent.deepseek import GuardedDeepSeekProvider
                from fincrime.agent.settings import BudgetController, DeepSeekSettings

                model_name = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
                ds_settings = DeepSeekSettings(
                    api_key=SecretStr(api_key_str),
                    model_name=model_name,
                )
                budget_ctrl = BudgetController(settings=ds_settings)
                http_client = httpx.Client(timeout=ds_settings.timeout_seconds)
                app.state.settings = ds_settings
                app.state.deepseek_provider = GuardedDeepSeekProvider(
                    settings=ds_settings,
                    budget_controller=budget_ctrl,
                    client=http_client,
                )
            else:
                app.state.deepseek_provider = None

        yield

        if http_client is not None:
            http_client.close()
        if engine is not None:
            engine.dispose()

    application = FastAPI(title="Case API", version="0.1.0", lifespan=lifespan)

    ev_store = evidence_store or EvidenceStore()
    application.state.evidence_store = ev_store
    application.state.case_service = case_service or CaseService(evidence_store=ev_store)
    application.state.graph_repo = graph_repo or InMemoryGraphRepository()
    application.state.settings = settings or DeepSeekSettings()
    application.state.deepseek_provider = deepseek_provider
    application.state.pinning_available = False
    application.state.engine = None
    application.state.hypothesis_cache = OrderedDict()
    application.state.hypothesis_cache_max_entries = hypothesis_cache_max_entries
    application.state.in_flight_locks = {}
    application.state.global_cache_lock = threading.Lock()
    application.state.auth_config = initial_auth_config
    application.state.auth_explicit = auth_explicit
    application.state.hypothesis_rate_limiter = rate_limiter

    @application.middleware("http")
    async def prometheus_metrics_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        start = time.perf_counter()
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            elapsed = max(0.0, time.perf_counter() - start)
            route_label = _resolve_route_template(request)
            method_label = request.method.upper()
            API_REQUESTS_TOTAL.labels(
                method=method_label,
                route=route_label,
                status=str(status_code),
            ).inc()
            API_REQUEST_LATENCY.labels(
                method=method_label,
                route=route_label,
            ).observe(elapsed)

    @application.exception_handler(CaseApiAuthError)
    async def auth_exception_handler(request: Request, exc: CaseApiAuthError) -> JSONResponse:
        headers = (
            {"WWW-Authenticate": "Bearer"}
            if exc.status_code == status.HTTP_401_UNAUTHORIZED
            else None
        )
        return error_response(exc.status_code, exc.code, exc.message, headers=headers)

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return error_response(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "VALIDATION_ERROR",
            str(exc),
        )

    @application.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/metrics")
    def metrics_endpoint() -> Response:
        payload, content_type = render_prometheus_metrics()
        return Response(content=payload, media_type=content_type)

    cases_router = APIRouter(dependencies=[Depends(require_case_auth)])

    @cases_router.get("/cases", response_model=CaseListEnvelope)
    def list_cases(
        request: Request,
        service: CaseServiceDep,
        graph_repo_dep: GraphRepoDep,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
        disposition: str | None = None,
        q: str | None = None,
    ) -> Any:
        q_norm = q.strip().lower() if q and q.strip() else None
        disp_raw = disposition.strip() if disposition and disposition.strip() else None
        disp_norm = None if disp_raw == "ALL" else disp_raw

        first_batch, total_unfiltered = service.list_cases(limit=200, offset=0)
        if total_unfiltered > len(first_batch):
            all_cases, _ = service.list_cases(limit=total_unfiltered, offset=0)
        else:
            all_cases = first_batch

        if q_norm is not None:
            q_matched = [
                cs
                for cs in all_cases
                if q_norm in cs.case_id.lower() or q_norm in cs.seed_entity.lower()
            ]
        else:
            q_matched = all_cases

        fb_by_case: dict[str, list[AnalystFeedbackEvent]] = {}
        if disp_norm is not None:
            filtered_cases: list[CaseSnapshot] = []
            for cs in q_matched:
                fb_events = service.list_feedback(cs.case_id)
                fb_by_case[cs.case_id] = fb_events
                latest_disp = fb_events[0].disposition.value if fb_events else None
                if disp_norm == "UNREVIEWED":
                    if latest_disp is None:
                        filtered_cases.append(cs)
                elif latest_disp == disp_norm:
                    filtered_cases.append(cs)
        else:
            filtered_cases = q_matched

        total_matched = len(filtered_cases)
        page_cases = filtered_cases[offset : offset + limit]

        for cs in page_cases:
            if cs.case_id not in fb_by_case:
                fb_by_case[cs.case_id] = service.list_feedback(cs.case_id)

        pinning_available = getattr(request.app.state, "pinning_available", False)
        engine = getattr(request.app.state, "engine", None) if pinning_available else None
        pin_counts = _load_pin_counts(engine, [cs.case_id for cs in page_cases])

        items: list[CaseQueueItemResponse] = []
        for cs in page_cases:
            max_risk_score, total_flow_amount = _compute_case_graph_metrics(cs, graph_repo_dep)
            fb_events = fb_by_case[cs.case_id]
            latest_fb = fb_events[0] if fb_events else None
            items.append(
                CaseQueueItemResponse(
                    case_id=cs.case_id,
                    seed_entity=cs.seed_entity,
                    created_at=format_utc_timestamp(cs.created_at),
                    snapshot_hash=cs.snapshot_hash,
                    evidence_count=len(cs.evidence_ids),
                    trace_edge_count=len(cs.trace_edge_ids),
                    max_risk_score=max_risk_score,
                    total_flow_amount=total_flow_amount,
                    pin_count=pin_counts.get(cs.case_id, 0),
                    feedback_count=len(fb_events),
                    latest_disposition=latest_fb.disposition.value if latest_fb else None,
                    latest_adjudication_status=(
                        latest_fb.adjudication_status.value if latest_fb else None
                    ),
                )
            )

        return SuccessEnvelope[CaseListResult](
            data=CaseListResult(items=items, total=total_matched)
        )

    @cases_router.get("/cases/{case_id}", response_model=CaseEnvelope)
    def get_case(
        case_id: str,
        service: CaseServiceDep,
    ) -> Any:
        try:
            cs = service.get(case_id)
            return SuccessEnvelope[CaseResponse](data=to_case_response(cs))
        except CaseNotFound:
            return error_response(
                status.HTTP_404_NOT_FOUND,
                "CASE_NOT_FOUND",
                f"Case not found: {case_id}",
            )

    @cases_router.post("/cases", response_model=CaseEnvelope, status_code=status.HTTP_200_OK)
    def create_case(
        req: CreateCaseRequest,
        service: CaseServiceDep,
        ev_store_dep: EvidenceStoreDep,
    ) -> Any:
        dt = req.created_at or datetime.now(UTC)
        sorted_ev = tuple(sorted(set(req.evidence_ids)))
        sorted_edges = tuple(sorted(set(req.trace_edge_ids)))
        expected_hash = compute_sha256_hex(
            {
                "case_id": req.case_id,
                "seed_entity": req.seed_entity,
                "evidence_ids": sorted_ev,
                "trace_edge_ids": sorted_edges,
                "created_at": dt,
            }
        )
        if req.snapshot_hash != expected_hash:
            return error_response(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "VALIDATION_ERROR",
                f"Snapshot hash mismatch: expected {expected_hash}, got {req.snapshot_hash}",
            )

        try:
            snapshot = CaseSnapshot(
                case_id=req.case_id,
                seed_entity=req.seed_entity,
                evidence_ids=sorted_ev,
                trace_edge_ids=sorted_edges,
                created_at=dt,
                snapshot_hash=req.snapshot_hash,
            )
            created = service.create(snapshot, evidence_store=ev_store_dep)
            return SuccessEnvelope[CaseResponse](data=to_case_response(created))
        except CaseConflict as exc:
            return error_response(status.HTTP_409_CONFLICT, "CASE_CONFLICT", str(exc))
        except EvidenceNotFound as exc:
            return error_response(status.HTTP_404_NOT_FOUND, "EVIDENCE_NOT_FOUND", str(exc))
        except (ValueError, ValidationError) as exc:
            return error_response(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "VALIDATION_ERROR", str(exc)
            )

    @cases_router.get("/cases/{case_id}/feedback", response_model=FeedbackListEnvelope)
    def get_feedback_history(
        case_id: str,
        service: CaseServiceDep,
    ) -> Any:
        try:
            events = service.list_feedback(case_id)
        except CaseNotFound:
            return error_response(
                status.HTTP_404_NOT_FOUND,
                "CASE_NOT_FOUND",
                f"Case not found: {case_id}",
            )
        return SuccessEnvelope[FeedbackListResult](
            data=FeedbackListResult(
                case_id=case_id,
                items=[to_feedback_event_response(ev) for ev in events],
            )
        )

    @cases_router.post("/cases/{case_id}/feedback", response_model=FeedbackEnvelope)
    def submit_feedback(
        case_id: str,
        req: FeedbackRequest,
        service: CaseServiceDep,
        principal: AuthPrincipalDep,
    ) -> Any:
        enforce_analyst_match(principal, req.analyst_id)
        try:
            cs = service.get(case_id)
            if req.snapshot_hash is not None and req.snapshot_hash != cs.snapshot_hash:
                return error_response(
                    status.HTTP_409_CONFLICT,
                    "SNAPSHOT_CONFLICT",
                    f"Snapshot hash conflict: expected {cs.snapshot_hash}, got {req.snapshot_hash}",
                )
            event_id = req.event_id or f"fb-{case_id}-{req.analyst_id}"
            fb_dt = req.created_at or datetime.now(UTC)
            event = AnalystFeedbackEvent(
                event_id=event_id,
                analyst_id=req.analyst_id,
                case_id=case_id,
                disposition=req.disposition,
                reason=req.reason,
                created_at=fb_dt,
                snapshot_hash=req.snapshot_hash or cs.snapshot_hash,
                model_version=req.model_version,
                adjudication_status=req.adjudication_status,
            )
            service.append_feedback(event)
            return SuccessEnvelope[dict[str, str]](
                data={"status": "accepted", "eventId": event.event_id, "caseId": event.case_id}
            )
        except CaseNotFound:
            return error_response(
                status.HTTP_404_NOT_FOUND,
                "CASE_NOT_FOUND",
                f"Case not found: {case_id}",
            )
        except FeedbackConflict as exc:
            return error_response(status.HTTP_409_CONFLICT, "FEEDBACK_CONFLICT", str(exc))
        except (ValueError, ValidationError) as exc:
            return error_response(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "VALIDATION_ERROR", str(exc)
            )

    @cases_router.get("/cases/{case_id}/sar", response_model=SarReportEnvelope)
    def get_sar_report(
        case_id: str,
        request: Request,
        service: CaseServiceDep,
        ev_store_dep: EvidenceStoreDep,
        graph_repo_dep: GraphRepoDep,
        settings_dep: SettingsDep,
    ) -> Any:
        pinning_available = getattr(request.app.state, "pinning_available", False)
        engine = getattr(request.app.state, "engine", None)

        try:
            if pinning_available and engine is not None:
                from fincrime.cases.pinning import PinningService

                pinned_case = PinningService(engine).read(case_id)
                cs = pinned_case.case
                ev_items = list(pinned_case.evidence)
                pins = list(pinned_case.pins)
            else:
                cs = service.get(case_id)
                ev_items = [ev_store_dep.get(eid) for eid in cs.evidence_ids]
                pins = []

            feedback_events = service.list_feedback(case_id)
        except CaseNotFound:
            return error_response(
                status.HTTP_404_NOT_FOUND,
                "CASE_NOT_FOUND",
                f"Case not found: {case_id}",
            )
        except EvidenceNotFound as exc:
            return error_response(status.HTTP_404_NOT_FOUND, "EVIDENCE_NOT_FOUND", str(exc))

        seed_node: TraceNode | None = None
        try:
            seed_node = graph_repo_dep.get_node(cs.seed_entity)
        except ReferentialIntegrityError:
            seed_node = None

        hyp_resp, _ = _resolve_cached_or_fallback_hypothesis(request, cs, settings_dep)
        sar_resp = build_sar_report(
            case=cs,
            evidence_items=ev_items,
            pins=pins,
            feedback_events=feedback_events,
            hypothesis=hyp_resp,
            seed_node=seed_node,
        )
        return SuccessEnvelope[SarReportResponse](data=sar_resp)

    @cases_router.post("/cases/{case_id}/evidence/pin", response_model=PinEvidenceEnvelope)
    def pin_evidence(
        case_id: str,
        command: PinEvidenceRequest,
        request: Request,
        principal: AuthPrincipalDep,
        if_match: Annotated[str | None, Header()] = None,
    ) -> Any:
        enforce_analyst_match(principal, command.analyst_id)
        if not if_match:
            return error_response(
                status.HTTP_428_PRECONDITION_REQUIRED,
                "SNAPSHOT_REQUIRED",
                "If-Match header is required",
            )
        expected_hash = if_match.strip().strip('"')

        if (
            not getattr(request.app.state, "pinning_available", False)
            or getattr(request.app.state, "engine", None) is None
        ):
            return error_response(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "PERSISTENCE_UNAVAILABLE",
                "Relational storage is not configured",
            )

        from fincrime.cases.canvas import SnapshotConflict
        from fincrime.cases.pinning import EdgeNotInCase, PinCommand, PinningService

        pin_service = PinningService(request.app.state.engine)
        cmd = PinCommand(
            edge_id=command.edge_id,
            analyst_id=command.analyst_id,
            is_pinned=command.is_pinned,
            typology_tag=command.typology_tag,
        )
        try:
            pinned_case = pin_service.set_pin(case_id, cmd, expected_hash)
        except CaseNotFound:
            return error_response(
                status.HTTP_404_NOT_FOUND,
                "CASE_NOT_FOUND",
                f"Case not found: {case_id}",
            )
        except EdgeNotInCase:
            return error_response(
                status.HTTP_404_NOT_FOUND,
                "EDGE_NOT_IN_CASE",
                f"Edge not in case: {command.edge_id}",
            )
        except SnapshotConflict as exc:
            return error_response(status.HTTP_409_CONFLICT, "SNAPSHOT_CONFLICT", str(exc))
        except ReferentialIntegrityError as exc:
            return error_response(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "TRACE_INTEGRITY_ERROR", str(exc)
            )

        cs = pinned_case.case
        with request.app.state.global_cache_lock:
            cache: OrderedDict[tuple[str, str], HypothesisResponse] = (
                request.app.state.hypothesis_cache
            )
            for stale_key in [k for k in cache if k[0] == case_id]:
                del cache[stale_key]

        return SuccessEnvelope[PinEvidenceResult](
            data=PinEvidenceResult(
                new_snapshot_hash=cs.snapshot_hash,
                case=to_case_response(cs),
                evidence=[to_evidence_response(it) for it in pinned_case.evidence],
                pins=[to_pinned_evidence_response(p) for p in pinned_case.pins],
            )
        )

    @cases_router.post("/cases/{case_id}/graph/expand", response_model=TraceEnvelope)
    def expand_graph(
        case_id: str,
        req: ExpandGraphRequest,
        service: CaseServiceDep,
        graph_repo_dep: GraphRepoDep,
    ) -> Any:
        from fincrime.cases.canvas import CanvasService, InvalidExpansion, SnapshotConflict

        canvas_svc = CanvasService(cases=service, graph=graph_repo_dep)
        try:
            trace_res = canvas_svc.expand(
                case_id=case_id,
                node_id=req.node_id,
                known_edge_ids=tuple(req.known_edge_ids),
                snapshot_hash=req.snapshot_hash,
            )
        except CaseNotFound:
            return error_response(
                status.HTTP_404_NOT_FOUND,
                "CASE_NOT_FOUND",
                f"Case not found: {case_id}",
            )
        except SnapshotConflict as exc:
            return error_response(status.HTTP_409_CONFLICT, "SNAPSHOT_CONFLICT", str(exc))
        except InvalidExpansion as exc:
            return error_response(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "INVALID_EXPANSION", str(exc)
            )
        except ReferentialIntegrityError as exc:
            return error_response(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "TRACE_INTEGRITY_ERROR", str(exc)
            )

        return SuccessEnvelope[TraceGraphResponse](data=to_trace_graph_response(trace_res))

    @cases_router.post("/cases/{case_id}/hypothesis", response_model=HypothesisEnvelope)
    def generate_hypothesis(
        case_id: str,
        body: GenerateHypothesisRequest,
        request: Request,
        service: CaseServiceDep,
        ev_store_dep: EvidenceStoreDep,
        graph_repo_dep: GraphRepoDep,
        settings_dep: SettingsDep,
    ) -> Any:
        limiter: SlidingWindowRateLimiter = request.app.state.hypothesis_rate_limiter
        if not limiter.allow():
            return error_response(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "RATE_LIMITED",
                "Hypothesis generation rate limit exceeded",
            )

        pinning_available = getattr(request.app.state, "pinning_available", False)
        engine = getattr(request.app.state, "engine", None)

        try:
            if pinning_available and engine is not None:
                from fincrime.cases.pinning import PinningService

                pinned_case = PinningService(engine).read(case_id)
                cs = pinned_case.case
                pinned_ids = tuple(p.evidence_id for p in pinned_case.pins)
            else:
                cs = service.get(case_id)
                pinned_ids = ()
        except CaseNotFound:
            return error_response(
                status.HTTP_404_NOT_FOUND,
                "CASE_NOT_FOUND",
                f"Case not found: {case_id}",
            )

        if body.snapshot_hash != cs.snapshot_hash:
            return error_response(
                status.HTTP_409_CONFLICT,
                "SNAPSHOT_CONFLICT",
                f"Snapshot hash conflict: expected {cs.snapshot_hash}, got {body.snapshot_hash}",
            )

        cache_key = (case_id, cs.snapshot_hash)
        global_lock: threading.Lock = request.app.state.global_cache_lock
        cache: OrderedDict[tuple[str, str], HypothesisResponse] = request.app.state.hypothesis_cache
        locks: dict[tuple[str, str], _InFlightLock] = request.app.state.in_flight_locks
        max_entries: int = request.app.state.hypothesis_cache_max_entries

        with global_lock:
            cached_hyp = _cache_get(cache, cache_key)
            if cached_hyp is not None:
                return SuccessEnvelope(
                    data=GenerateHypothesisResult(
                        snapshot_hash=cs.snapshot_hash,
                        hypothesis=cached_hyp,
                    )
                )
            entry = locks.get(cache_key)
            if entry is None:
                entry = _InFlightLock()
                locks[cache_key] = entry
            entry.waiters += 1

        try:
            with entry.lock:
                with global_lock:
                    cached_hyp = _cache_get(cache, cache_key)
                    if cached_hyp is not None:
                        return SuccessEnvelope(
                            data=GenerateHypothesisResult(
                                snapshot_hash=cs.snapshot_hash,
                                hypothesis=cached_hyp,
                            )
                        )

                from fincrime.agent.workflow import investigate_case_workflow

                provider = getattr(request.app.state, "deepseek_provider", None)
                res = investigate_case_workflow(
                    case_id=case_id,
                    case_service=service,
                    evidence_store=ev_store_dep,
                    graph_repo=graph_repo_dep,
                    settings=settings_dep,
                    deepseek_provider=provider,
                    case_snapshot=cs,
                    pinned_evidence_ids=pinned_ids,
                )

                if pinning_available and engine is not None:
                    from fincrime.cases.pinning import PinningService

                    rechecked = PinningService(engine).read(case_id)
                    if rechecked.case.snapshot_hash != cs.snapshot_hash:
                        return error_response(
                            status.HTTP_409_CONFLICT,
                            "SNAPSHOT_CONFLICT",
                            "Case snapshot hash changed during hypothesis generation",
                        )

                hyp_resp = to_hypothesis_response(res)
                with global_lock:
                    _cache_put(cache, cache_key, hyp_resp, max_entries)

                return SuccessEnvelope(
                    data=GenerateHypothesisResult(
                        snapshot_hash=cs.snapshot_hash,
                        hypothesis=hyp_resp,
                    )
                )
        finally:
            with global_lock:
                entry.waiters -= 1
                if entry.waiters == 0 and locks.get(cache_key) is entry:
                    del locks[cache_key]

    @cases_router.get("/cases/{case_id}/workbench", response_model=WorkbenchEnvelope)
    def get_workbench(
        case_id: str,
        request: Request,
        service: CaseServiceDep,
        ev_store_dep: EvidenceStoreDep,
        graph_repo_dep: GraphRepoDep,
        settings_dep: SettingsDep,
    ) -> Any:
        try:
            pinning_available = getattr(request.app.state, "pinning_available", False)
            if pinning_available and getattr(request.app.state, "engine", None) is not None:
                from fincrime.cases.pinning import PinningService

                pinned_case = PinningService(request.app.state.engine).read(case_id)
                cs = pinned_case.case
                ev_items = list(pinned_case.evidence)
                pins_resp = [to_pinned_evidence_response(p) for p in pinned_case.pins]
            else:
                cs = service.get(case_id)
                ev_items = [ev_store_dep.get(eid) for eid in cs.evidence_ids]
                pins_resp = []

            from fincrime.cases.canvas import CanvasService

            canvas_svc = CanvasService(cases=service, graph=graph_repo_dep)
            trace_res = canvas_svc.initial(case_id, case_snapshot=cs)

            hyp_resp, hyp_hash = _resolve_cached_or_fallback_hypothesis(request, cs, settings_dep)

            return SuccessEnvelope[WorkbenchData](
                data=WorkbenchData(
                    case=to_case_response(cs),
                    evidence=[to_evidence_response(item) for item in ev_items],
                    trace=to_trace_graph_response(trace_res),
                    hypothesis=hyp_resp,
                    pins=pins_resp,
                    pinning_available=pinning_available,
                    hypothesis_snapshot_hash=hyp_hash,
                )
            )
        except CaseNotFound:
            return error_response(
                status.HTTP_404_NOT_FOUND,
                "CASE_NOT_FOUND",
                f"Case not found: {case_id}",
            )
        except ReferentialIntegrityError as exc:
            return error_response(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "TRACE_INTEGRITY_ERROR", str(exc)
            )

    application.include_router(cases_router)
    return application


app = create_app()
