from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import select, update

from fincrime.storage.postgres import (
    audit_events,
    create_storage_engine,
    ensure_organization,
    ensure_storage_schema,
    record_audit_event,
)


def test_audit_events_are_tenant_bound_and_hash_chained() -> None:
    engine = create_storage_engine("sqlite:///:memory:")
    ensure_storage_schema(engine)
    ensure_organization(engine, organization_id="org-a", analysts=frozenset({"analyst-1"}))
    timestamp = datetime(2026, 12, 30, tzinfo=UTC)
    with engine.begin() as conn:
        first = record_audit_event(
            conn,
            organization_id="org-a",
            event_type="auth",
            actor_id="analyst-1",
            route="/cases",
            method="GET",
            resource_type=None,
            resource_id=None,
            outcome="success",
            created_at=timestamp,
        )
        second = record_audit_event(
            conn,
            organization_id="org-a",
            event_type="adjudication",
            actor_id="analyst-1",
            route="/cases/{case_id}/feedback",
            method="POST",
            resource_type="case",
            resource_id="case-1",
            outcome="success",
            payload={"status_code": 200},
            created_at=timestamp,
        )
        with pytest.raises(ValueError, match="not provisioned"):
            record_audit_event(
                conn,
                organization_id="org-b",
                event_type="access",
                actor_id="analyst-2",
                route="/cases",
                method="GET",
                resource_type=None,
                resource_id=None,
                outcome="denied",
                created_at=timestamp,
            )
        rows = conn.execute(
            select(audit_events).where(audit_events.c.organization_id == "org-a")
        ).all()
    assert [row.event_id for row in rows] == [first, second]
    assert rows[0].previous_hash is None
    assert rows[1].previous_hash == rows[0].event_hash


def test_audit_events_cannot_be_updated_or_deleted() -> None:
    engine = create_storage_engine("sqlite:///:memory:")
    ensure_storage_schema(engine)
    ensure_organization(engine, organization_id="org-a", analysts=frozenset({"analyst-1"}))
    with engine.begin() as conn:
        record_audit_event(
            conn,
            organization_id="org-a",
            event_type="config",
            actor_id=None,
            route="startup",
            method="SYSTEM",
            resource_type="organization",
            resource_id="org-a",
            outcome="success",
        )
        with pytest.raises(Exception, match="immutable"):
            conn.execute(update(audit_events).values(outcome="failure"))


def test_audit_chain_makes_same_timestamp_events_monotonic() -> None:
    engine = create_storage_engine("sqlite:///:memory:")
    ensure_storage_schema(engine)
    ensure_organization(engine, organization_id="org-a", analysts=frozenset({"analyst-1"}))
    timestamp = datetime(2026, 12, 30, tzinfo=UTC)
    with engine.begin() as conn:
        for index in range(3):
            record_audit_event(
                conn,
                organization_id="org-a",
                event_type="access",
                actor_id=None,
                route=f"/cases/{index}",
                method="GET",
                resource_type="case",
                resource_id=str(index),
                outcome="success",
                created_at=timestamp,
            )
        rows = conn.execute(
            select(audit_events)
            .where(audit_events.c.organization_id == "org-a")
            .order_by(audit_events.c.created_at)
        ).all()
    assert [row.previous_hash for row in rows] == [None, rows[0].event_hash, rows[1].event_hash]
    assert rows[0].created_at < rows[1].created_at < rows[2].created_at
