from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime, and_, cast, func, or_, select
from sqlalchemy.engine import Engine

from fincrime.agent.tools import TraceEdge
from fincrime.cases.models import AnalystFeedbackEvent, CaseSnapshot
from fincrime.storage.postgres import (
    case_evidence,
    case_feedback,
    cases,
    graph_nodes,
    read_graph_edges,
    validate_jsonb_payload,
)


@dataclass(frozen=True)
class QueueEntry:
    case: CaseSnapshot
    seed_risk: float | None
    feedback_count: int
    latest: AnalystFeedbackEvent | None
    edges: tuple[TraceEdge, ...]
    pin_count: int = 0


def _utc_key(value: str) -> str:
    return datetime.fromisoformat(value).astimezone(UTC).isoformat(timespec="microseconds")


def queue_page(
    engine: Engine,
    query: str | None,
    disposition: str | None,
    offset: int,
    limit: int,
    *,
    allowed_case: str | None = None,
) -> tuple[list[QueueEntry], int]:
    def instant(payload: Any) -> Any:
        value = payload["created_at"].as_string()
        if engine.dialect.name == "sqlite":
            return func.utc_key(value)
        return cast(value, DateTime(timezone=True))

    fb = case_feedback.c
    current = and_(
        fb.case_id == cases.c.case_id,
        fb.payload["snapshot_hash"].as_string() == cases.c.payload["snapshot_hash"].as_string(),
    )
    if allowed_case is not None:
        current = and_(current, fb.case_id == allowed_case)
    history = (
        select(
            fb.case_id,
            fb.payload,
            func.count().over(partition_by=fb.case_id).label("n"),
            func.row_number()
            .over(partition_by=fb.case_id, order_by=(instant(fb.payload).desc(), fb.event_id))
            .label("pos"),
        )
        .select_from(case_feedback.join(cases, current))
        .subquery()
    )
    seed = cases.c.payload["seed_entity"].as_string()
    risk = graph_nodes.c.payload["risk_score"].as_float()
    matches = select(cases.c.payload, risk, history.c.n, history.c.payload).select_from(
        cases.outerjoin(graph_nodes, graph_nodes.c.node_id == seed).outerjoin(
            history, and_(history.c.case_id == cases.c.case_id, history.c.pos == 1)
        )
    )
    if allowed_case is not None:
        matches = matches.where(cases.c.case_id == allowed_case)
    if query:
        matches = matches.where(
            or_(
                func.lower(cases.c.case_id).contains(query, autoescape=True),
                func.lower(seed).contains(query, autoescape=True),
            )
        )
    if disposition == "UNREVIEWED":
        matches = matches.where(history.c.case_id.is_(None))
    elif disposition:
        matches = matches.where(history.c.payload["disposition"].as_string() == disposition)
    page = (
        matches.order_by(
            instant(cases.c.payload).desc(), risk.desc().nulls_last(), seed, cases.c.case_id
        )
        .offset(offset)
        .limit(limit)
    )
    with engine.connect() as conn:
        if conn.dialect.name == "sqlite":
            driver = conn.connection.driver_connection
            if driver is None:
                raise RuntimeError("SQLite connection unavailable")
            driver.create_function("utc_key", 1, _utc_key, deterministic=True)
            conn.exec_driver_sql("BEGIN")
        else:
            conn = conn.execution_options(isolation_level="REPEATABLE READ")
        total = conn.scalar(select(func.count()).select_from(matches.subquery())) or 0
        rows = [
            (
                validate_jsonb_payload(CaseSnapshot, case),
                score,
                n or 0,
                validate_jsonb_payload(AnalystFeedbackEvent, feedback) if feedback else None,
            )
            for case, score, n, feedback in conn.execute(page)
        ]
        edge_ids = {eid for case, *_ in rows for eid in case.trace_edge_ids}
        by_id = read_graph_edges(conn, sorted(edge_ids))
        pins = case_evidence.c
        counts = dict(
            conn.execute(
                select(pins.case_id, func.count())
                .where(pins.case_id.in_([row[0].case_id for row in rows]), pins.is_pinned.is_(True))
                .group_by(pins.case_id)
            )
            .tuples()
            .all()
        )
        return [
            QueueEntry(
                case,
                score,
                n,
                feedback,
                tuple(by_id[eid] for eid in case.trace_edge_ids if eid in by_id),
                counts.get(case.case_id, 0),
            )
            for case, score, n, feedback in rows
        ], total
