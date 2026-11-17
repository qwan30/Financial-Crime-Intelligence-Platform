from __future__ import annotations

import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool

from apps.case_api.main import create_app
from fincrime.agent.tools import InMemoryGraphRepository, TraceEdge, TraceNode
from fincrime.cases.models import CaseSnapshot
from fincrime.cases.service import CaseService
from fincrime.evidence.models import (
    EvidenceCategory,
    EvidenceItem,
    EvidencePolarity,
    compute_sha256_hex,
)
from fincrime.evidence.store import EvidenceStore
from fincrime.storage.postgres import (
    PostgresCaseRepository,
    PostgresEvidenceRepository,
    PostgresGraphRepository,
    metadata,
)


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(_type: object, _compiler: object, **_kw: object) -> str:
    return "JSON"


def _make_evidence_item(evidence_id: str, source_reference: str, summary: str) -> EvidenceItem:
    snap_time = datetime(2026, 3, 1, 10, 0, 0, tzinfo=UTC)
    raw_ev: dict[str, Any] = {
        "evidence_id": evidence_id,
        "category": EvidenceCategory.OBSERVED,
        "source_reference": source_reference,
        "polarity": EvidencePolarity.SUPPORTING,
        "snapshot_time": snap_time,
        "generation_method_version": "v1.0.0",
        "confidence": 0.9,
        "payload_summary": summary,
    }
    return EvidenceItem(
        evidence_id=evidence_id,
        category=EvidenceCategory.OBSERVED,
        source_reference=source_reference,
        polarity=EvidencePolarity.SUPPORTING,
        snapshot_time=snap_time,
        generation_method_version="v1.0.0",
        confidence=0.9,
        payload_summary=summary,
        integrity_hash=compute_sha256_hex(raw_ev),
    )


def _seed_in_memory_case(
    case_id: str = "case-sec-01",
) -> tuple[EvidenceStore, CaseService, InMemoryGraphRepository, CaseSnapshot]:
    ev_store = EvidenceStore()
    ev_item = _make_evidence_item(f"ev-{case_id}", "tx-100", "Observed high-risk transfer")
    ev_store.put(ev_item)

    graph_repo = InMemoryGraphRepository()
    graph_repo.add_node(TraceNode(node_id="hub", entity_type="ACCOUNT", is_seed=True))
    graph_repo.add_node(TraceNode(node_id="mule", entity_type="ACCOUNT"))
    edge = TraceEdge(
        edge_id=f"edge-{case_id}",
        source="mule",
        target="hub",
        flow_amount=1500.0,
        relationship_type="WIRE",
        identity_confidence=0.95,
        currency="USD",
        timestamp=datetime(2026, 3, 1, 9, 30, 0, tzinfo=UTC),
    )
    graph_repo.add_edge(edge)

    case_service = CaseService(evidence_store=ev_store)
    snapshot = CaseSnapshot.create_new(
        case_id=case_id,
        seed_entity="hub",
        evidence_ids=(ev_item.evidence_id,),
        trace_edge_ids=(edge.edge_id,),
        created_at=datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC),
    )
    case_service.create(snapshot, evidence_store=ev_store)
    return ev_store, case_service, graph_repo, snapshot


def test_bearer_auth_required_and_healthz_remains_public(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CASE_API_TOKEN", "shared-secret-token")
    ev_store, case_service, graph_repo, snapshot = _seed_in_memory_case()
    app = create_app(
        case_service=case_service,
        evidence_store=ev_store,
        graph_repo=graph_repo,
    )

    with TestClient(app) as client:
        health_res = client.get("/healthz")
        assert health_res.status_code == 200
        assert health_res.json() == {"status": "ok"}

        protected_calls = [
            lambda: client.get(f"/cases/{snapshot.case_id}"),
            lambda: client.post("/cases", json={}),
            lambda: client.post(f"/cases/{snapshot.case_id}/feedback", json={}),
            lambda: client.post(f"/cases/{snapshot.case_id}/evidence/pin", json={}),
            lambda: client.post(f"/cases/{snapshot.case_id}/graph/expand", json={}),
            lambda: client.post(f"/cases/{snapshot.case_id}/hypothesis", json={}),
            lambda: client.get(f"/cases/{snapshot.case_id}/workbench"),
        ]
        for call in protected_calls:
            unauth_res = call()
            assert unauth_res.status_code == 401
            body = unauth_res.json()
            assert body["success"] is False
            assert body["data"] is None
            assert body["error"]["code"] == "UNAUTHORIZED"

        bad_res = client.get(
            f"/cases/{snapshot.case_id}",
            headers={"Authorization": "Bearer wrong-token"},
        )
        assert bad_res.status_code == 401
        assert bad_res.json()["error"]["code"] == "UNAUTHORIZED"

        ok_res = client.get(
            f"/cases/{snapshot.case_id}",
            headers={"Authorization": "Bearer shared-secret-token"},
        )
        assert ok_res.status_code == 200
        assert ok_res.json()["success"] is True


def test_analyst_bound_tokens_prevent_spoofing_in_feedback_and_pin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CASE_API_TOKENS", "alice:tok-alice, bob:tok-bob")

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    metadata.create_all(engine)

    ev_repo = PostgresEvidenceRepository(engine)
    ev_store = EvidenceStore(repository=ev_repo)
    ev_item = _make_evidence_item("ev-pin-01", "tx-pin", "Observed transfer")
    ev_store.put(ev_item)

    graph_repo = PostgresGraphRepository(engine)
    graph_repo.add_node(TraceNode(node_id="hub", entity_type="ACCOUNT", is_seed=True))
    graph_repo.add_node(TraceNode(node_id="mule", entity_type="ACCOUNT"))
    edge = TraceEdge(
        edge_id="TXN-PIN-01",
        source="mule",
        target="hub",
        flow_amount=2000.0,
        relationship_type="WIRE",
        identity_confidence=0.95,
        currency="USD",
        timestamp=datetime(2026, 3, 1, 9, 0, 0, tzinfo=UTC),
    )
    graph_repo.add_edge(edge)

    case_repo = PostgresCaseRepository(engine)
    case_service = CaseService(evidence_store=ev_store, repository=case_repo)
    snapshot = CaseSnapshot.create_new(
        case_id="case-pin-auth",
        seed_entity="hub",
        evidence_ids=(ev_item.evidence_id,),
        trace_edge_ids=(edge.edge_id,),
        created_at=datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC),
    )
    case_service.create(snapshot, evidence_store=ev_store)

    app = create_app(
        case_service=case_service,
        evidence_store=ev_store,
        graph_repo=graph_repo,
    )

    with TestClient(app) as client:
        app.state.engine = engine
        app.state.pinning_available = True

        alice_headers = {"Authorization": "Bearer tok-alice"}

        spoof_fb = client.post(
            f"/cases/{snapshot.case_id}/feedback",
            headers=alice_headers,
            json={
                "analystId": "bob",
                "disposition": "ESCALATE",
                "reason": "Attempting spoof",
                "snapshotHash": snapshot.snapshot_hash,
            },
        )
        assert spoof_fb.status_code == 403
        assert spoof_fb.json()["error"]["code"] == "FORBIDDEN"

        valid_fb = client.post(
            f"/cases/{snapshot.case_id}/feedback",
            headers=alice_headers,
            json={
                "analystId": "alice",
                "disposition": "ESCALATE",
                "reason": "Authentic analyst submission",
                "snapshotHash": snapshot.snapshot_hash,
            },
        )
        assert valid_fb.status_code == 200

        spoof_pin = client.post(
            f"/cases/{snapshot.case_id}/evidence/pin",
            headers={**alice_headers, "If-Match": f'"{snapshot.snapshot_hash}"'},
            json={
                "edge_id": edge.edge_id,
                "analyst_id": "bob",
                "is_pinned": True,
                "typology_tag": "SMURFING",
            },
        )
        assert spoof_pin.status_code == 403
        assert spoof_pin.json()["error"]["code"] == "FORBIDDEN"

        valid_pin = client.post(
            f"/cases/{snapshot.case_id}/evidence/pin",
            headers={**alice_headers, "If-Match": f'"{snapshot.snapshot_hash}"'},
            json={
                "edge_id": edge.edge_id,
                "analyst_id": "alice",
                "is_pinned": True,
                "typology_tag": "SMURFING",
            },
        )
        assert valid_pin.status_code == 200
        assert valid_pin.json()["data"]["pins"][0]["analystId"] == "alice"

    engine.dispose()


def test_optional_auth_mode_allows_unauthenticated_but_validates_sent_header(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CASE_API_TOKEN", "alice:secret-a")
    monkeypatch.setenv("CASE_API_AUTH_MODE", "optional")
    ev_store, case_service, graph_repo, snapshot = _seed_in_memory_case()
    app = create_app(case_service=case_service, evidence_store=ev_store, graph_repo=graph_repo)

    with TestClient(app) as client:
        unauth = client.get(f"/cases/{snapshot.case_id}")
        assert unauth.status_code == 200

        invalid_hdr = client.get(
            f"/cases/{snapshot.case_id}",
            headers={"Authorization": "Bearer wrong"},
        )
        assert invalid_hdr.status_code == 401
        assert invalid_hdr.json()["error"]["code"] == "UNAUTHORIZED"

        spoof_with_valid_hdr = client.post(
            f"/cases/{snapshot.case_id}/feedback",
            headers={"Authorization": "Bearer secret-a"},
            json={
                "analystId": "bob",
                "disposition": "FALSE_POSITIVE",
                "reason": "Spoofed in optional mode",
            },
        )
        assert spoof_with_valid_hdr.status_code == 403
        assert spoof_with_valid_hdr.json()["error"]["code"] == "FORBIDDEN"


def test_feedback_rejects_mismatched_snapshot_hash_with_409() -> None:
    ev_store, case_service, graph_repo, snapshot = _seed_in_memory_case("case-fb-snap")
    app = create_app(case_service=case_service, evidence_store=ev_store, graph_repo=graph_repo)

    with TestClient(app) as client:
        mismatch_res = client.post(
            f"/cases/{snapshot.case_id}/feedback",
            json={
                "eventId": "fb-mismatch",
                "analystId": "analyst-1",
                "disposition": "CONFIRMED_SUSPICIOUS",
                "reason": "Stale snapshot hash",
                "snapshotHash": "f" * 64,
            },
        )
        assert mismatch_res.status_code == 409
        body = mismatch_res.json()
        assert body["success"] is False
        assert body["error"]["code"] == "SNAPSHOT_CONFLICT"

        none_hash_res = client.post(
            f"/cases/{snapshot.case_id}/feedback",
            json={
                "eventId": "fb-omitted-hash",
                "analystId": "analyst-1",
                "disposition": "CONFIRMED_SUSPICIOUS",
                "reason": "Omitted snapshot hash defaults to current",
            },
        )
        assert none_hash_res.status_code == 200
        assert none_hash_res.json()["success"] is True


def test_hypothesis_sliding_window_rate_limiter_and_zero_disable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CASE_API_HYPOTHESIS_RPM", "2")
    ev_store, case_service, graph_repo, snapshot = _seed_in_memory_case("case-rl-01")
    app = create_app(case_service=case_service, evidence_store=ev_store, graph_repo=graph_repo)

    with TestClient(app) as client:
        for _ in range(2):
            ok = client.post(
                f"/cases/{snapshot.case_id}/hypothesis",
                json={"snapshotHash": snapshot.snapshot_hash},
            )
            assert ok.status_code == 200

        limited = client.post(
            f"/cases/{snapshot.case_id}/hypothesis",
            json={"snapshotHash": snapshot.snapshot_hash},
        )
        assert limited.status_code == 429
        err = limited.json()
        assert err["success"] is False
        assert err["data"] is None
        assert err["error"]["code"] == "RATE_LIMITED"

    monkeypatch.setenv("CASE_API_HYPOTHESIS_RPM", "0")
    unlimited_app = create_app(
        case_service=case_service,
        evidence_store=ev_store,
        graph_repo=graph_repo,
    )
    with TestClient(unlimited_app) as client:
        for _ in range(6):
            res = client.post(
                f"/cases/{snapshot.case_id}/hypothesis",
                json={"snapshotHash": snapshot.snapshot_hash},
            )
            assert res.status_code == 200


def test_hypothesis_rate_limiter_thread_safety() -> None:
    ev_store, case_service, graph_repo, snapshot = _seed_in_memory_case("case-rl-concurrent")
    app = create_app(
        case_service=case_service,
        evidence_store=ev_store,
        graph_repo=graph_repo,
        hypothesis_rpm=4,
    )

    with TestClient(app) as client:

        def _hit(_i: int) -> int:
            return int(
                client.post(
                    f"/cases/{snapshot.case_id}/hypothesis",
                    json={"snapshotHash": snapshot.snapshot_hash},
                ).status_code
            )

        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(pool.map(_hit, range(12)))

    assert statuses.count(200) == 4
    assert statuses.count(429) == 8


def test_hypothesis_cache_lru_eviction_and_in_flight_locks_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ev_store = EvidenceStore()
    graph_repo = InMemoryGraphRepository()
    graph_repo.add_node(TraceNode(node_id="hub", entity_type="ACCOUNT", is_seed=True))
    case_service = CaseService(evidence_store=ev_store)

    snapshots: list[CaseSnapshot] = []
    for idx in range(4):
        snap = CaseSnapshot.create_new(
            case_id=f"case-lru-{idx}",
            seed_entity="hub",
            evidence_ids=(),
            trace_edge_ids=(),
            created_at=datetime(2026, 3, 1, 12, idx, 0, tzinfo=UTC),
        )
        case_service.create(snap, evidence_store=ev_store)
        snapshots.append(snap)

    app = create_app(
        case_service=case_service,
        evidence_store=ev_store,
        graph_repo=graph_repo,
        hypothesis_rpm=0,
        hypothesis_cache_max_entries=3,
    )

    assert isinstance(app.state.hypothesis_cache, OrderedDict)

    with TestClient(app) as client:
        for snap in snapshots[:3]:
            res = client.post(
                f"/cases/{snap.case_id}/hypothesis",
                json={"snapshotHash": snap.snapshot_hash},
            )
            assert res.status_code == 200

        wb0 = client.get(f"/cases/{snapshots[0].case_id}/workbench")
        assert wb0.status_code == 200
        assert wb0.json()["data"]["hypothesisSnapshotHash"] == snapshots[0].snapshot_hash

        res3 = client.post(
            f"/cases/{snapshots[3].case_id}/hypothesis",
            json={"snapshotHash": snapshots[3].snapshot_hash},
        )
        assert res3.status_code == 200

        cached_case_ids = [key[0] for key in app.state.hypothesis_cache]
        assert "case-lru-1" not in cached_case_ids
        assert set(cached_case_ids) == {"case-lru-0", "case-lru-2", "case-lru-3"}
        assert len(app.state.in_flight_locks) == 0

    barrier = threading.Barrier(4)
    call_count = 0
    count_lock = threading.Lock()
    import fincrime.agent.workflow as workflow_mod

    orig_workflow = workflow_mod.investigate_case_workflow

    def _slow_workflow(**kwargs: Any) -> Any:
        nonlocal call_count
        with count_lock:
            call_count += 1
        return orig_workflow(**kwargs)

    monkeypatch.setattr(workflow_mod, "investigate_case_workflow", _slow_workflow)

    dedup_app = create_app(
        case_service=case_service,
        evidence_store=ev_store,
        graph_repo=graph_repo,
        hypothesis_rpm=0,
    )
    target = snapshots[0]
    with TestClient(dedup_app) as client:

        def _concurrent_call(_i: int) -> int:
            barrier.wait()
            return int(
                client.post(
                    f"/cases/{target.case_id}/hypothesis",
                    json={"snapshotHash": target.snapshot_hash},
                ).status_code
            )

        with ThreadPoolExecutor(max_workers=4) as pool:
            codes = list(pool.map(_concurrent_call, range(4)))

    assert codes == [200, 200, 200, 200]
    assert call_count == 1
    assert len(dedup_app.state.in_flight_locks) == 0


def test_sliding_window_rate_limiter_expiry_and_fail_closed_auth(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from apps.case_api.auth import SlidingWindowRateLimiter

    now = [100.0]
    limiter = SlidingWindowRateLimiter(rpm=2, window_seconds=60.0, clock=lambda: now[0])
    assert limiter.allow() is True
    now[0] = 120.0
    assert limiter.allow() is True
    now[0] = 159.9
    assert limiter.allow() is False
    now[0] = 160.1
    assert limiter.allow() is True

    monkeypatch.delenv("CASE_API_TOKEN", raising=False)
    monkeypatch.delenv("CASE_API_TOKENS", raising=False)
    monkeypatch.setenv("CASE_API_AUTH_MODE", "required")
    ev_store, case_service, graph_repo, snapshot = _seed_in_memory_case("case-fail-closed")
    app = create_app(case_service=case_service, evidence_store=ev_store, graph_repo=graph_repo)
    with TestClient(app) as client:
        assert client.get(f"/cases/{snapshot.case_id}").status_code == 401
        assert (
            client.get(
                f"/cases/{snapshot.case_id}",
                headers={"Authorization": "Bearer anything"},
            ).status_code
            == 401
        )
