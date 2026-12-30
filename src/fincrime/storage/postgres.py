from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from itertools import batched
from pathlib import Path
from typing import Any
from uuid import uuid4

from pydantic import BaseModel
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    MetaData,
    PrimaryKeyConstraint,
    String,
    Table,
    Text,
    create_engine,
    func,
    insert,
    select,
    text,
)
from sqlalchemy import (
    event as sa_event,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Connection, Dialect, Engine, make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool
from sqlalchemy.types import TypeDecorator

from fincrime.agent.tools import (
    ReferentialIntegrityError,
    TraceEdge,
    TraceGraphResult,
    TraceNode,
    bounded_trace,
)
from fincrime.cases.models import AnalystFeedbackEvent, CaseSnapshot
from fincrime.cases.service import CaseConflict, CaseNotFound, FeedbackConflict, prepare_feedback
from fincrime.evidence.models import (
    EvidenceItem,
    canonical_json_bytes,
)
from fincrime.evidence.store import EvidenceConflict, EvidenceNotFound


class TZDateTime(TypeDecorator[datetime]):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("TZDateTime requires a timezone-aware datetime")
        utc_val = value.astimezone(UTC)
        if dialect.name == "sqlite":
            return utc_val.replace(tzinfo=None)
        return utc_val

    def process_result_value(
        self, value: datetime | str | None, dialect: Dialect
    ) -> datetime | None:
        if value is None:
            return None
        if isinstance(value, str):
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                return parsed.replace(tzinfo=UTC)
            return parsed.astimezone(UTC)
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


def validate_jsonb_payload[M: BaseModel](model_cls: type[M], payload: Any) -> M:
    if isinstance(payload, (str, bytes, bytearray)):
        return model_cls.model_validate_json(payload)
    return model_cls.model_validate(payload, strict=False)


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def create_storage_engine(database_url: str) -> Engine:
    url = make_url(database_url)
    if url.get_backend_name() == "sqlite":
        if url.database in (None, "", ":memory:"):
            engine = create_engine(
                database_url,
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
        else:
            if "mode" not in url.query and url.database:
                Path(url.database).parent.mkdir(parents=True, exist_ok=True)
            engine = create_engine(
                database_url,
                connect_args={"check_same_thread": False},
            )
        sa_event.listen(engine, "connect", _enable_sqlite_foreign_keys)
        return engine
    return create_engine(database_url)


def ensure_storage_schema(engine: Engine) -> None:
    if engine.dialect.name == "sqlite":
        if not sa_event.contains(engine, "connect", _enable_sqlite_foreign_keys):
            sa_event.listen(engine, "connect", _enable_sqlite_foreign_keys)
        metadata.create_all(engine)
        with engine.connect() as conn:
            conn.execute(text("PRAGMA foreign_keys=ON"))
            conn.exec_driver_sql(
                """
                CREATE TRIGGER IF NOT EXISTS audit_events_no_update
                BEFORE UPDATE ON audit_events
                BEGIN SELECT RAISE(ABORT, 'audit_events are immutable'); END;
                """
            )
            conn.exec_driver_sql(
                """
                CREATE TRIGGER IF NOT EXISTS audit_events_no_delete
                BEFORE DELETE ON audit_events
                BEGIN SELECT RAISE(ABORT, 'audit_events are immutable'); END;
                """
            )
        return
    with engine.connect() as conn:
        conn.execute(text("SELECT 1 FROM cases LIMIT 1"))


metadata = MetaData()

case_api_organization = Table(
    "case_api_organization",
    metadata,
    Column("singleton_id", String(1), primary_key=True),
    Column("organization_id", Text, nullable=False, unique=True),
    Column("analyst_allowlist", JSON().with_variant(JSONB(), "postgresql"), nullable=False),
    Column("provisioned_at", TZDateTime(), nullable=False),
    CheckConstraint("singleton_id = '1'", name="case_api_organization_singleton_check"),
)

evidence_items = Table(
    "evidence_items",
    metadata,
    Column("evidence_id", Text, primary_key=True),
    Column("payload", JSON().with_variant(JSONB(), "postgresql"), nullable=False),
    Column("canonical_bytes", LargeBinary, nullable=False),
)

graph_nodes = Table(
    "graph_nodes",
    metadata,
    Column("node_id", Text, primary_key=True),
    Column("payload", JSON().with_variant(JSONB(), "postgresql"), nullable=False),
    Column("canonical_bytes", LargeBinary, nullable=False),
)

graph_edges = Table(
    "graph_edges",
    metadata,
    Column("edge_id", Text, primary_key=True),
    Column("source", Text, ForeignKey("graph_nodes.node_id"), nullable=False),
    Column("target", Text, ForeignKey("graph_nodes.node_id"), nullable=False),
    Column("payload", JSON().with_variant(JSONB(), "postgresql"), nullable=False),
    Column("canonical_bytes", LargeBinary, nullable=False),
    Index("graph_edges_source_idx", "source"),
    Index("graph_edges_target_idx", "target"),
)

cases = Table(
    "cases",
    metadata,
    Column("case_id", Text, primary_key=True),
    Column("payload", JSON().with_variant(JSONB(), "postgresql"), nullable=False),
    Column("canonical_bytes", LargeBinary, nullable=False),
)

case_snapshots = Table(
    "case_snapshots",
    metadata,
    Column("case_id", Text, ForeignKey("cases.case_id"), nullable=False),
    Column("snapshot_hash", String(64), nullable=False),
    Column("payload", JSON().with_variant(JSONB(), "postgresql"), nullable=False),
    Column("canonical_bytes", LargeBinary, nullable=False),
    PrimaryKeyConstraint("case_id", "snapshot_hash"),
)

case_evidence = Table(
    "case_evidence",
    metadata,
    Column("case_id", Text, ForeignKey("cases.case_id"), nullable=False),
    Column("edge_id", Text, ForeignKey("graph_edges.edge_id"), nullable=False),
    Column("evidence_id", Text, ForeignKey("evidence_items.evidence_id"), nullable=False),
    Column("is_pinned", Boolean, nullable=False),
    Column("typology_tag", Text, nullable=True),
    Column("analyst_id", Text, nullable=False),
    Column("updated_at", TZDateTime(), nullable=False),
    PrimaryKeyConstraint("case_id", "edge_id"),
    CheckConstraint("length(trim(analyst_id)) > 0", name="case_evidence_analyst_id_check"),
    CheckConstraint(
        "typology_tag IS NULL OR typology_tag IN ('SEED_HUB', 'SMURFING', 'SHELL_CORP', 'LAYERING', 'CASHOUT', 'CRYPTO_OTC', 'BENIGN')",
        name="case_evidence_typology_tag_check",
    ),
)

case_feedback = Table(
    "case_feedback",
    metadata,
    Column("event_id", Text, primary_key=True),
    Column("case_id", Text, ForeignKey("cases.case_id"), nullable=False),
    Column("payload", JSON().with_variant(JSONB(), "postgresql"), nullable=False),
    Column("canonical_bytes", LargeBinary, nullable=False),
)

audit_events = Table(
    "audit_events",
    metadata,
    Column("event_id", Text, primary_key=True),
    Column("organization_id", Text, nullable=False),
    Column("event_type", Text, nullable=False),
    Column("actor_id", Text, nullable=True),
    Column("route", Text, nullable=False),
    Column("method", String(16), nullable=False),
    Column("resource_type", Text, nullable=True),
    Column("resource_id", Text, nullable=True),
    Column("outcome", String(16), nullable=False),
    Column("payload", JSON().with_variant(JSONB(), "postgresql"), nullable=False),
    Column("previous_hash", String(64), nullable=True),
    Column("event_hash", String(64), nullable=False, unique=True),
    Column("created_at", TZDateTime(), nullable=False),
    CheckConstraint(
        "event_type IN ('access', 'export', 'auth', 'config', 'adjudication')",
        name="audit_events_event_type_check",
    ),
    CheckConstraint(
        "outcome IN ('success', 'failure', 'denied')",
        name="audit_events_outcome_check",
    ),
    Index("audit_events_org_created_idx", "organization_id", "created_at"),
)


def record_audit_event(
    conn: Connection,
    *,
    organization_id: str,
    event_type: str,
    actor_id: str | None,
    route: str,
    method: str,
    resource_type: str | None,
    resource_id: str | None,
    outcome: str,
    payload: dict[str, Any] | None = None,
    created_at: datetime | None = None,
) -> str:
    """Append a tenant-bound, hash-chained audit event."""
    if not organization_id.strip():
        raise ValueError("organization_id is required for audit events")
    if event_type not in {"access", "export", "auth", "config", "adjudication"}:
        raise ValueError("unsupported audit event type")
    if outcome not in {"success", "failure", "denied"}:
        raise ValueError("unsupported audit outcome")
    timestamp = created_at or datetime.now(UTC)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("created_at must be timezone-aware")
    event_id = f"audit-{uuid4().hex}"
    owner_stmt = select(case_api_organization.c.organization_id).where(
        case_api_organization.c.organization_id == organization_id
    )
    if conn.dialect.name != "sqlite":
        owner_stmt = owner_stmt.with_for_update()
    if conn.execute(owner_stmt).scalar_one_or_none() != organization_id:
        raise ValueError("organization_id is not provisioned for this audit store")
    previous_row = conn.execute(
        select(audit_events.c.event_hash, audit_events.c.created_at)
        .where(audit_events.c.organization_id == organization_id)
        .order_by(audit_events.c.created_at.desc(), audit_events.c.event_id.desc())
        .limit(1)
    ).one_or_none()
    previous_hash = previous_row.event_hash if previous_row is not None else None
    if previous_row is not None and timestamp <= previous_row.created_at:
        timestamp = previous_row.created_at + timedelta(microseconds=1)
    event_payload = {
        "actor_id": actor_id,
        "method": method.upper(),
        "outcome": outcome,
        "payload": payload or {},
        "resource_id": resource_id,
        "resource_type": resource_type,
        "route": route,
    }
    canonical = canonical_json_bytes(
        {
            "event_id": event_id,
            "event_type": event_type,
            "organization_id": organization_id,
            "previous_hash": previous_hash,
            "created_at": timestamp,
            **event_payload,
        }
    )
    event_hash = sha256(canonical).hexdigest()
    conn.execute(
        insert(audit_events).values(
            event_id=event_id,
            organization_id=organization_id,
            event_type=event_type,
            actor_id=actor_id,
            route=route,
            method=method.upper(),
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            payload=payload or {},
            previous_hash=previous_hash,
            event_hash=event_hash,
            created_at=timestamp,
        )
    )
    return event_id


def ensure_organization(
    engine: Engine,
    *,
    organization_id: str,
    analysts: frozenset[str],
) -> frozenset[str]:
    """Bind a dedicated database to one immutable organization and analyst set."""
    org = organization_id.strip()
    normalized = frozenset(value.strip() for value in analysts if value.strip())
    if not org or not normalized:
        raise ValueError("organization_id and analysts are required to provision tenant storage")
    with engine.begin() as conn:
        row = conn.execute(
            select(case_api_organization).where(case_api_organization.c.singleton_id == "1")
        ).first()
        if row is not None:
            stored_analysts = frozenset(str(value) for value in row.analyst_allowlist)
            if row.organization_id != org:
                raise RuntimeError(
                    "Database is provisioned for a different organization and cannot be rebound"
                )
            if stored_analysts != normalized:
                raise RuntimeError(
                    "Database analyst allowlist differs from the provisioned organization record"
                )
            return stored_analysts

        legacy_count = conn.execute(select(func.count()).select_from(cases)).scalar_one()
        if legacy_count:
            raise RuntimeError(
                "Database contains unowned legacy data. Provision organization ownership "
                "explicitly before serving requests"
            )
        conn.execute(
            insert(case_api_organization).values(
                singleton_id="1",
                organization_id=org,
                analyst_allowlist=sorted(normalized),
                provisioned_at=datetime.now(UTC),
            )
        )
    return normalized


def put_evidence(conn: Connection, item: EvidenceItem) -> EvidenceItem:
    item_bytes = canonical_json_bytes(item.model_dump(mode="python", by_alias=False))
    stmt = select(evidence_items).where(evidence_items.c.evidence_id == item.evidence_id)
    existing = conn.execute(stmt).first()
    if existing is not None:
        if bytes(existing.canonical_bytes) == item_bytes:
            return item
        raise EvidenceConflict(
            f"EvidenceItem '{item.evidence_id}' already exists with differing canonical bytes."
        )
    conn.execute(
        insert(evidence_items).values(
            evidence_id=item.evidence_id,
            payload=item.model_dump(mode="json"),
            canonical_bytes=item_bytes,
        )
    )
    return item


def put_graph_node(conn: Connection, node: TraceNode) -> TraceNode:
    node_bytes = canonical_json_bytes(node.model_dump(mode="json"))
    stmt = select(graph_nodes).where(graph_nodes.c.node_id == node.node_id)
    existing = conn.execute(stmt).first()
    if existing is not None:
        if bytes(existing.canonical_bytes) == node_bytes:
            return node
        raise ReferentialIntegrityError(
            f"Node '{node.node_id}' already exists with differing canonical bytes."
        )
    conn.execute(
        insert(graph_nodes).values(
            node_id=node.node_id,
            payload=node.model_dump(mode="json"),
            canonical_bytes=node_bytes,
        )
    )
    return node


def read_graph_edges(conn: Connection, edge_ids: Sequence[str]) -> dict[str, TraceEdge]:
    edges: dict[str, TraceEdge] = {}
    for chunk in batched(edge_ids, 900):
        for row in conn.execute(select(graph_edges).where(graph_edges.c.edge_id.in_(chunk))):
            try:
                edge = validate_jsonb_payload(TraceEdge, row.payload)
            except ValueError as exc:
                raise ReferentialIntegrityError("Invalid stored transaction") from exc
            if (edge.edge_id, edge.source, edge.target) != (
                row.edge_id,
                row.source,
                row.target,
            ) or canonical_json_bytes(edge.model_dump(mode="json")) != row.canonical_bytes:
                raise ReferentialIntegrityError("Stored transaction does not match its record")
            edges[row.edge_id] = edge
    return edges


def put_graph_edge(conn: Connection, edge: TraceEdge) -> TraceEdge:
    edge_bytes = canonical_json_bytes(edge.model_dump(mode="json"))
    s_stmt = select(graph_nodes.c.node_id).where(graph_nodes.c.node_id == edge.source)
    t_stmt = select(graph_nodes.c.node_id).where(graph_nodes.c.node_id == edge.target)
    if (
        conn.execute(s_stmt).scalar_one_or_none() is None
        or conn.execute(t_stmt).scalar_one_or_none() is None
    ):
        raise ReferentialIntegrityError(f"Edge {edge.edge_id} references missing endpoint node")

    stmt = select(graph_edges).where(graph_edges.c.edge_id == edge.edge_id)
    existing = conn.execute(stmt).first()
    if existing is not None:
        if bytes(existing.canonical_bytes) == edge_bytes:
            return edge
        raise ReferentialIntegrityError(
            f"Edge '{edge.edge_id}' already exists with differing canonical bytes."
        )
    conn.execute(
        insert(graph_edges).values(
            edge_id=edge.edge_id,
            source=edge.source,
            target=edge.target,
            payload=edge.model_dump(mode="json"),
            canonical_bytes=edge_bytes,
        )
    )
    return edge


def put_case(conn: Connection, case: CaseSnapshot) -> CaseSnapshot:
    case_bytes = canonical_json_bytes(case.model_dump(mode="python", by_alias=False))
    stmt = select(cases).where(cases.c.case_id == case.case_id)
    existing = conn.execute(stmt).first()
    if existing is not None:
        if bytes(existing.canonical_bytes) == case_bytes:
            return case
        raise CaseConflict(f"Case '{case.case_id}' already exists with differing canonical bytes.")

    conn.execute(
        insert(cases).values(
            case_id=case.case_id,
            payload=case.model_dump(mode="json"),
            canonical_bytes=case_bytes,
        )
    )
    conn.execute(
        insert(case_snapshots).values(
            case_id=case.case_id,
            snapshot_hash=case.snapshot_hash,
            payload=case.model_dump(mode="json"),
            canonical_bytes=case_bytes,
        )
    )
    return case


def advance_snapshot(conn: Connection, case: CaseSnapshot) -> None:
    """Persist the next snapshot while the caller holds the case write lock."""
    values = {
        "payload": case.model_dump(mode="json"),
        "canonical_bytes": canonical_json_bytes(case.model_dump()),
    }
    conn.execute(
        insert(case_snapshots).values(
            case_id=case.case_id, snapshot_hash=case.snapshot_hash, **values
        )
    )
    conn.execute(cases.update().where(cases.c.case_id == case.case_id).values(**values))


def put_feedback(
    conn: Connection,
    event: AnalystFeedbackEvent,
    *,
    require_review: bool = False,
    server_timestamp: bool = False,
) -> AnalystFeedbackEvent:
    case_stmt = select(cases.c.payload).where(cases.c.case_id == event.case_id).with_for_update()
    case_row = conn.execute(case_stmt).first()
    if case_row is None:
        raise CaseNotFound(f"Case '{event.case_id}' not found.")
    stmt = select(case_feedback).where(case_feedback.c.event_id == event.event_id)
    row = conn.execute(stmt).first()
    existing = validate_jsonb_payload(AnalystFeedbackEvent, row.payload) if row else None
    history = select(case_feedback.c.payload).where(case_feedback.c.case_id == event.case_id)
    result = prepare_feedback(
        event,
        validate_jsonb_payload(CaseSnapshot, case_row.payload),
        existing,
        (validate_jsonb_payload(AnalystFeedbackEvent, r.payload) for r in conn.execute(history))
        if require_review and event.adjudication_status.value != "PENDING"
        else (),
        require_review=require_review,
        server_timestamp=server_timestamp,
    )
    if existing is not None:
        return result
    try:
        with conn.begin_nested():
            conn.execute(
                insert(case_feedback).values(
                    event_id=result.event_id,
                    case_id=result.case_id,
                    payload=result.model_dump(mode="json"),
                    canonical_bytes=canonical_json_bytes(result.model_dump()),
                )
            )
    except IntegrityError as exc:
        if conn.execute(stmt).first() is None:
            raise
        raise FeedbackConflict("Feedback event ID already exists on another case.") from exc
    return result


class PostgresEvidenceRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def put(self, item: EvidenceItem) -> EvidenceItem:
        with self._engine.begin() as conn:
            return put_evidence(conn, item)

    def get(self, evidence_id: str) -> EvidenceItem:
        with self._engine.connect() as conn:
            stmt = select(evidence_items).where(evidence_items.c.evidence_id == evidence_id)
            row = conn.execute(stmt).first()
            if row is None:
                raise EvidenceNotFound(f"EvidenceItem '{evidence_id}' not found.")
            return validate_jsonb_payload(EvidenceItem, row.payload)

    def get_many(self, evidence_ids: Sequence[str]) -> list[EvidenceItem]:
        if not evidence_ids:
            return []
        with self._engine.connect() as conn:
            stmt = select(evidence_items).where(evidence_items.c.evidence_id.in_(evidence_ids))
            rows = conn.execute(stmt).all()
            items_by_id = {
                row.evidence_id: validate_jsonb_payload(EvidenceItem, row.payload) for row in rows
            }
            results: list[EvidenceItem] = []
            for eid in evidence_ids:
                if eid not in items_by_id:
                    raise EvidenceNotFound(f"EvidenceItem '{eid}' not found.")
                results.append(items_by_id[eid])
            return results


class PostgresGraphRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add_node(self, node: TraceNode) -> None:
        with self._engine.begin() as conn:
            put_graph_node(conn, node)

    def add_edge(self, edge: TraceEdge) -> None:
        with self._engine.begin() as conn:
            put_graph_edge(conn, edge)

    def get_node(self, node_id: str) -> TraceNode:
        with self._engine.connect() as conn:
            stmt = select(graph_nodes).where(graph_nodes.c.node_id == node_id)
            row = conn.execute(stmt).first()
            if row is None:
                raise ReferentialIntegrityError(f"Node not found: {node_id}")
            return validate_jsonb_payload(TraceNode, row.payload)

    def get_nodes(self, node_ids: set[str]) -> dict[str, TraceNode]:
        nodes: dict[str, TraceNode] = {}
        with self._engine.connect() as conn:
            for chunk in batched(node_ids, 900):
                stmt = select(graph_nodes.c.payload).where(graph_nodes.c.node_id.in_(chunk))
                for payload in conn.scalars(stmt):
                    node = validate_jsonb_payload(TraceNode, payload)
                    nodes[node.node_id] = node
        return nodes

    def get_edges(self, edge_ids: tuple[str, ...]) -> tuple[TraceEdge, ...]:
        if not edge_ids:
            return ()
        with self._engine.connect() as conn:
            edges_by_id = read_graph_edges(conn, edge_ids)
            missing = [eid for eid in edge_ids if eid not in edges_by_id]
            if missing:
                raise ReferentialIntegrityError(f"Requested edges not found: {missing}")
            return tuple(edges_by_id[eid] for eid in edge_ids)

    def get_subgraph_by_edge_ids(
        self,
        edge_ids: tuple[str, ...],
        seed_entity: str,
        max_hops: int = 4,
        max_edges: int = 100,
    ) -> TraceGraphResult:
        if not (1 <= max_hops <= 4):
            raise ValueError(f"max_hops must be in 1..4, got {max_hops}")
        if not (1 <= max_edges <= 100):
            raise ValueError(f"max_edges must be in 1..100, got {max_edges}")

        with self._engine.connect() as conn:
            seed_row = conn.execute(
                select(graph_nodes).where(graph_nodes.c.node_id == seed_entity)
            ).first()
            if seed_row is None:
                raise ReferentialIntegrityError(
                    f"Seed entity not found in graph nodes: {seed_entity}"
                )

            requested_edges = self.get_edges(edge_ids)

            needed_node_ids = {seed_entity}
            for e in requested_edges:
                needed_node_ids.add(e.source)
                needed_node_ids.add(e.target)

            node_rows = conn.execute(
                select(graph_nodes).where(graph_nodes.c.node_id.in_(needed_node_ids))
            ).all()
            nodes_by_id = {
                r.node_id: validate_jsonb_payload(TraceNode, r.payload) for r in node_rows
            }
            for nid in needed_node_ids:
                if nid not in nodes_by_id:
                    raise ReferentialIntegrityError(f"Missing endpoint node: {nid}")

            return bounded_trace(
                nodes=nodes_by_id,
                edges=requested_edges,
                seed_entity=seed_entity,
                max_hops=max_hops,
                max_edges=max_edges,
            )


class PostgresCaseRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def create(self, case: CaseSnapshot) -> CaseSnapshot:
        with self._engine.begin() as conn:
            return put_case(conn, case)

    def get(self, case_id: str) -> CaseSnapshot:
        with self._engine.connect() as conn:
            stmt = select(cases).where(cases.c.case_id == case_id)
            row = conn.execute(stmt).first()
            if row is None:
                raise CaseNotFound(f"Case '{case_id}' not found.")
            return validate_jsonb_payload(CaseSnapshot, row.payload)

    def append_feedback(
        self,
        event: AnalystFeedbackEvent,
        *,
        require_review: bool = False,
        server_timestamp: bool = False,
    ) -> AnalystFeedbackEvent:
        with self._engine.begin() as conn:
            if conn.dialect.name == "sqlite":
                conn.exec_driver_sql("BEGIN IMMEDIATE")
            return put_feedback(
                conn, event, require_review=require_review, server_timestamp=server_timestamp
            )

    def list_cases(self, *, limit: int = 100, offset: int = 0) -> tuple[list[CaseSnapshot], int]:
        if limit < 1:
            raise ValueError(f"limit must be >= 1, got {limit}")
        if offset < 0:
            raise ValueError(f"offset must be >= 0, got {offset}")
        with self._engine.connect() as conn:
            rows = conn.execute(select(cases)).all()
        ordered = [validate_jsonb_payload(CaseSnapshot, r.payload) for r in rows]
        ordered.sort(key=lambda c: c.case_id)
        ordered.sort(key=lambda c: c.created_at, reverse=True)
        return ordered[offset : offset + limit], len(ordered)

    def list_feedback(self, case_id: str) -> list[AnalystFeedbackEvent]:
        with self._engine.connect() as conn:
            case_row = conn.execute(
                select(cases.c.case_id).where(cases.c.case_id == case_id)
            ).first()
            if case_row is None:
                raise CaseNotFound(f"Case '{case_id}' not found.")
            rows = conn.execute(
                select(case_feedback).where(case_feedback.c.case_id == case_id)
            ).all()
        events = [validate_jsonb_payload(AnalystFeedbackEvent, r.payload) for r in rows]
        events.sort(key=lambda e: e.event_id)
        events.sort(key=lambda e: e.created_at, reverse=True)
        return events
