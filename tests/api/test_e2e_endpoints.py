from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from apps.case_api.main import create_app
from fincrime.agent.tools import TraceEdge, TraceNode
from fincrime.evidence.models import (
    EvidenceCategory,
    EvidenceItem,
    EvidencePolarity,
    compute_sha256_hex,
)
from fincrime.storage.postgres import (
    create_storage_engine,
    ensure_storage_schema,
    put_evidence,
    put_graph_edge,
    put_graph_node,
)


def _make_evidence(
    evidence_id: str,
    *,
    polarity: EvidencePolarity = EvidencePolarity.SUPPORTING,
    category: EvidenceCategory = EvidenceCategory.OBSERVED,
    summary: str = "Structured wire transfer velocity anomaly",
) -> EvidenceItem:
    snap_time = datetime(2026, 5, 1, 9, 0, 0, tzinfo=UTC)
    raw: dict[str, Any] = {
        "evidence_id": evidence_id,
        "category": category,
        "source_reference": f"src:{evidence_id}",
        "polarity": polarity,
        "snapshot_time": snap_time,
        "generation_method_version": "v1.0.0",
        "confidence": 0.92,
        "payload_summary": summary,
    }
    return EvidenceItem(**raw, integrity_hash=compute_sha256_hex(raw))


def _case_payload(
    case_id: str,
    seed_entity: str,
    evidence_ids: list[str],
    trace_edge_ids: list[str],
    created_at: datetime,
) -> dict[str, Any]:
    sorted_ev = tuple(sorted(set(evidence_ids)))
    sorted_edges = tuple(sorted(set(trace_edge_ids)))
    h = compute_sha256_hex(
        {
            "case_id": case_id,
            "seed_entity": seed_entity,
            "evidence_ids": sorted_ev,
            "trace_edge_ids": sorted_edges,
            "created_at": created_at,
        }
    )
    return {
        "caseId": case_id,
        "seedEntity": seed_entity,
        "evidenceIds": list(sorted_ev),
        "traceEdgeIds": list(sorted_edges),
        "createdAt": created_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "snapshotHash": h,
    }


def test_sqlite_full_lifecycle_queue_pin_feedback_sar_metrics_and_restart(
    tmp_path: Path,
) -> None:
    db_url = f"sqlite:///{tmp_path / 'fincrime_e2e.db'}"

    seed_engine = create_storage_engine(db_url)
    try:
        ensure_storage_schema(seed_engine)
        ev_sup = _make_evidence(
            "ev-sup-01",
            polarity=EvidencePolarity.SUPPORTING,
            category=EvidenceCategory.DERIVED,
            summary="Fan-in smurfing inflow of 25000000 VND across 2 channels",
        )
        ev_mit = _make_evidence(
            "ev-mit-01",
            polarity=EvidencePolarity.MITIGATING,
            category=EvidenceCategory.OBSERVED,
            summary="Account active for 36 months with verified merchant registration",
        )
        with seed_engine.begin() as conn:
            put_evidence(conn, ev_sup)
            put_evidence(conn, ev_mit)
            put_graph_node(
                conn,
                TraceNode(
                    node_id="acc:hub:9001",
                    entity_type="ACCOUNT",
                    risk_score=0.91,
                    is_seed=True,
                    account_holder_name="SYNTH-9001",
                    bank_short_name="VCB",
                    account_last4="9001",
                    badge="SEED_HUB",
                ),
            )
            put_graph_node(
                conn,
                TraceNode(
                    node_id="acc:mule:1002",
                    entity_type="ACCOUNT",
                    risk_score=0.74,
                    badge="SMURFING",
                ),
            )
            put_graph_node(
                conn,
                TraceNode(
                    node_id="acc:sink:3003",
                    entity_type="ACCOUNT",
                    risk_score=0.83,
                    badge="CASHOUT",
                ),
            )
            put_graph_edge(
                conn,
                TraceEdge(
                    edge_id="TXN-E2E-01",
                    source="acc:mule:1002",
                    target="acc:hub:9001",
                    flow_amount=15000000.0,
                    relationship_type="NAPAS_247",
                    identity_confidence=0.98,
                    currency="VND",
                    timestamp=datetime(2026, 5, 1, 8, 15, 0, tzinfo=UTC),
                ),
            )
            put_graph_edge(
                conn,
                TraceEdge(
                    edge_id="TXN-E2E-02",
                    source="acc:hub:9001",
                    target="acc:sink:3003",
                    flow_amount=10000000.0,
                    relationship_type="NAPAS_247",
                    identity_confidence=0.96,
                    currency="VND",
                    timestamp=datetime(2026, 5, 1, 8, 45, 0, tzinfo=UTC),
                ),
            )
    finally:
        seed_engine.dispose()

    t_older = datetime(2026, 5, 1, 10, 0, 0, tzinfo=UTC)
    t_newer = datetime(2026, 5, 1, 12, 0, 0, tzinfo=UTC)

    with TestClient(create_app(database_url=db_url)) as client:
        c_unhydrated = _case_payload(
            case_id="case-unhydrated-02",
            seed_entity="acc:unhydrated:7777",
            evidence_ids=[],
            trace_edge_ids=["TXN-MISSING-99"],
            created_at=t_older,
        )
        c_main = _case_payload(
            case_id="case-e2e-01",
            seed_entity="acc:hub:9001",
            evidence_ids=["ev-mit-01", "ev-sup-01"],
            trace_edge_ids=["TXN-E2E-01", "TXN-E2E-02"],
            created_at=t_newer,
        )

        assert client.post("/cases", json=c_unhydrated).status_code == 200
        create_main = client.post("/cases", json=c_main)
        assert create_main.status_code == 200
        initial_hash = create_main.json()["data"]["snapshotHash"]

        queue_res = client.get("/cases")
        assert queue_res.status_code == 200
        queue_body = queue_res.json()
        assert queue_body["success"] is True
        assert queue_body["data"]["total"] == 2
        items = queue_body["data"]["items"]
        assert [it["caseId"] for it in items] == ["case-e2e-01", "case-unhydrated-02"]

        first_item = items[0]
        assert first_item["seedEntity"] == "acc:hub:9001"
        assert first_item["evidenceCount"] == 2
        assert first_item["traceEdgeCount"] == 2
        assert first_item["maxRiskScore"] == 0.91
        assert first_item["totalFlowAmount"] == 25000000.0
        assert first_item["pinCount"] == 0
        assert first_item["feedbackCount"] == 0
        assert first_item["latestDisposition"] is None
        assert first_item["latestAdjudicationStatus"] is None

        second_item = items[1]
        assert second_item["maxRiskScore"] is None
        assert second_item["totalFlowAmount"] == 0.0
        assert second_item["pinCount"] == 0

        q_res = client.get("/cases", params={"q": "HUB:9001"})
        assert q_res.status_code == 200
        assert q_res.json()["data"]["total"] == 1
        assert q_res.json()["data"]["items"][0]["caseId"] == "case-e2e-01"

        unrev_res = client.get("/cases", params={"disposition": "UNREVIEWED"})
        assert unrev_res.json()["data"]["total"] == 2

        before_pin_utc = datetime.now(UTC).replace(microsecond=0)
        pin_res = client.post(
            "/cases/case-e2e-01/evidence/pin",
            headers={"If-Match": f'"{initial_hash}"'},
            json={
                "edge_id": "TXN-E2E-01",
                "analyst_id": "analyst_vn_01",
                "is_pinned": True,
                "typology_tag": "SMURFING",
            },
        )
        assert pin_res.status_code == 200
        pin_data = pin_res.json()["data"]
        pinned_hash = pin_data["new_snapshot_hash"]
        assert pinned_hash != initial_hash
        assert len(pin_data["pins"]) == 1
        pin_updated_at = datetime.strptime(
            pin_data["pins"][0]["updatedAt"], "%Y-%m-%dT%H:%M:%SZ"
        ).replace(tzinfo=UTC)
        assert abs((pin_updated_at - before_pin_utc).total_seconds()) < 60

        hyp_res = client.post(
            "/cases/case-e2e-01/hypothesis",
            json={"snapshotHash": pinned_hash},
        )
        assert hyp_res.status_code == 200

        fb1 = client.post(
            "/cases/case-e2e-01/feedback",
            json={
                "eventId": "fb-e2e-01",
                "analystId": "analyst_vn_01",
                "disposition": "ESCALATE",
                "reason": "Initial triage escalation for rapid pass-through",
                "createdAt": "2026-05-01T13:00:00Z",
                "snapshotHash": pinned_hash,
                "adjudicationStatus": "PENDING",
            },
        )
        assert fb1.status_code == 200

        fb2 = client.post(
            "/cases/case-e2e-01/feedback",
            json={
                "eventId": "fb-e2e-02",
                "analystId": "analyst_vn_02",
                "disposition": "CONFIRMED_SUSPICIOUS",
                "reason": "Confirmed smurfing and immediate cashout corridor",
                "createdAt": "2026-05-01T14:00:00Z",
                "snapshotHash": pinned_hash,
                "adjudicationStatus": "ACCEPTED",
            },
        )
        assert fb2.status_code == 200

        fb_hist = client.get("/cases/case-e2e-01/feedback")
        assert fb_hist.status_code == 200
        fb_data = fb_hist.json()["data"]
        assert fb_data["caseId"] == "case-e2e-01"
        assert [it["eventId"] for it in fb_data["items"]] == ["fb-e2e-02", "fb-e2e-01"]
        assert fb_data["items"][0]["disposition"] == "CONFIRMED_SUSPICIOUS"
        assert fb_data["items"][0]["adjudicationStatus"] == "ACCEPTED"

        assert client.get("/cases/does-not-exist/feedback").status_code == 404

        filtered_conf = client.get("/cases", params={"disposition": "CONFIRMED_SUSPICIOUS"})
        assert filtered_conf.json()["data"]["total"] == 1
        conf_item = filtered_conf.json()["data"]["items"][0]
        assert conf_item["caseId"] == "case-e2e-01"
        assert conf_item["pinCount"] == 1
        assert conf_item["feedbackCount"] == 2
        assert conf_item["latestDisposition"] == "CONFIRMED_SUSPICIOUS"
        assert conf_item["latestAdjudicationStatus"] == "ACCEPTED"

        filtered_unrev = client.get("/cases", params={"disposition": "UNREVIEWED"})
        assert filtered_unrev.json()["data"]["total"] == 1
        assert filtered_unrev.json()["data"]["items"][0]["caseId"] == "case-unhydrated-02"

        paged = client.get("/cases", params={"limit": 1, "offset": 1})
        assert paged.json()["data"]["total"] == 2
        assert [it["caseId"] for it in paged.json()["data"]["items"]] == ["case-unhydrated-02"]

        sar_res = client.get("/cases/case-e2e-01/sar")
        assert sar_res.status_code == 200
        sar = sar_res.json()["data"]
        assert sar["caseId"] == "case-e2e-01"
        assert sar["seedEntity"] == "acc:hub:9001"
        assert sar["snapshotHash"] == pinned_hash
        assert sar["pinCount"] == 1
        assert sar["totalPinnedAmount"] == 15000000.0
        assert sar["supportingEvidenceCount"] == 1
        assert sar["mitigatingEvidenceCount"] == 1
        assert sar["latestDisposition"] == "CONFIRMED_SUSPICIOUS"
        assert sar["hypothesisStatus"] == "AI_UNAVAILABLE"
        md = sar["markdownReport"]
        assert pinned_hash in md
        assert "TXN-E2E-01" in md
        assert "ev-sup-01" in md
        assert ev_sup.integrity_hash in md
        assert "ev-mit-01" in md
        assert ev_mit.integrity_hash in md
        assert "Confirmed smurfing and immediate cashout corridor" in md

        assert client.get("/cases/does-not-exist/sar").status_code == 404
        assert client.get("/nonexistent-random-probe/secret-id-999").status_code == 404

        metrics_res = client.get("/metrics")
        assert metrics_res.status_code == 200
        assert "text/plain" in metrics_res.headers["content-type"]
        metrics_text = metrics_res.text
        assert "fincrime_api_requests_total" in metrics_text
        assert "fincrime_api_request_latency_seconds" in metrics_text
        assert 'route="/cases"' in metrics_text
        assert 'route="/cases/{case_id}/evidence/pin"' in metrics_text
        assert 'route="/cases/{case_id}/feedback"' in metrics_text
        assert 'route="/cases/{case_id}/sar"' in metrics_text
        assert 'route="UNMATCHED"' in metrics_text
        assert "case-e2e-01" not in metrics_text
        assert "secret-id-999" not in metrics_text

    with TestClient(create_app(database_url=db_url)) as restarted:
        wb = restarted.get("/cases/case-e2e-01/workbench")
        assert wb.status_code == 200
        wb_data = wb.json()["data"]
        assert wb_data["case"]["snapshotHash"] == pinned_hash
        assert wb_data["pinningAvailable"] is True
        assert [p["edgeId"] for p in wb_data["pins"]] == ["TXN-E2E-01"]

        q_after = restarted.get("/cases").json()["data"]
        assert q_after["total"] == 2
        assert q_after["items"][0]["snapshotHash"] == pinned_hash
        assert q_after["items"][0]["pinCount"] == 1
        assert q_after["items"][0]["feedbackCount"] == 2

        fb_after = restarted.get("/cases/case-e2e-01/feedback").json()["data"]
        assert [it["eventId"] for it in fb_after["items"]] == ["fb-e2e-02", "fb-e2e-01"]

        sar_after = restarted.get("/cases/case-e2e-01/sar").json()["data"]
        assert sar_after["snapshotHash"] == pinned_hash
        assert sar_after["pinCount"] == 1


def test_new_endpoints_auth_protection_and_public_metrics(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path / 'auth_e2e.db'}"
    app = create_app(database_url=db_url, auth_token="top-secret-token", auth_mode="required")

    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/metrics").status_code == 200

        for path in ("/cases", "/cases/c1/feedback", "/cases/c1/sar"):
            unauth = client.get(path)
            assert unauth.status_code == 401
            assert unauth.json()["error"]["code"] == "UNAUTHORIZED"

        authed = client.get("/cases", headers={"Authorization": "Bearer top-secret-token"})
        assert authed.status_code == 200
        assert authed.json()["data"] == {"items": [], "total": 0}


def test_list_cases_query_validation_and_sar_with_cached_ai_claims(tmp_path: Path) -> None:
    from apps.case_api.mappers import HypothesisResponse, MaterialClaimResponse

    nested_db_url = f"sqlite:///{tmp_path / 'nested' / 'sub' / 'cases.db'}"
    app = create_app(database_url=nested_db_url)

    with TestClient(app) as client:
        assert client.get("/cases", params={"limit": 0}).status_code == 422
        assert client.get("/cases", params={"limit": 201}).status_code == 422
        assert client.get("/cases", params={"offset": -1}).status_code == 422

        ev_sup = _make_evidence(
            "ev-claim-01",
            polarity=EvidencePolarity.SUPPORTING,
            summary="Rapid layering transfer of 50000 USD through shell account",
        )
        with app.state.engine.begin() as conn:
            put_evidence(conn, ev_sup)

        created_at = datetime(2026, 6, 1, 10, 0, 0, tzinfo=UTC)
        payload = _case_payload(
            case_id="case-ai-sar-01",
            seed_entity="acc:shell:500",
            evidence_ids=["ev-claim-01"],
            trace_edge_ids=[],
            created_at=created_at,
        )
        res = client.post("/cases", json=payload)
        assert res.status_code == 200
        snap_hash = res.json()["data"]["snapshotHash"]

        app.state.hypothesis_cache[("case-ai-sar-01", snap_hash)] = HypothesisResponse(
            hypothesis_id="hyp-ai-01",
            case_id="case-ai-sar-01",
            status="HYPOTHESIS_GENERATED",
            summary="Shell entity exhibits high-velocity layering consistent with ML typology.",
            claims=[
                MaterialClaimResponse(
                    claim_text="50,000 USD layered via shell account within single window.",
                    cited_evidence_ids=["ev-claim-01"],
                )
            ],
            generated_at="2026-06-01T10:05:00Z",
            model_version="deepseek-v4-flash",
        )

        sar_res = client.get("/cases/case-ai-sar-01/sar")
        assert sar_res.status_code == 200
        sar = sar_res.json()["data"]
        assert sar["hypothesisStatus"] == "HYPOTHESIS_GENERATED"
        assert "high-velocity layering" in sar["hypothesisSummary"]
        assert "deepseek-v4-flash" in sar["markdownReport"]
        assert "50,000 USD layered via shell account" in sar["markdownReport"]
        assert "`ev-claim-01`" in sar["markdownReport"]


def test_mixed_currencies_are_not_added_together(tmp_path: Path) -> None:
    with TestClient(create_app(database_url=f"sqlite:///{tmp_path / 'mixed.db'}")) as client:
        with client.app.state.engine.begin() as conn:
            for node in ("x", "y"):
                put_graph_node(conn, TraceNode(node_id=node, entity_type="ACCOUNT"))
            for unit in ("VND", "USD"):
                put_graph_edge(
                    conn,
                    TraceEdge(
                        edge_id=unit,
                        source="x",
                        target="y",
                        flow_amount=1000.0,
                        relationship_type="TRANSFER",
                        identity_confidence=None,
                        currency=unit,
                    ),
                )
        payload = _case_payload("mixed", "x", [], ["USD", "VND"], datetime(2026, 5, 1, tzinfo=UTC))
        snapshot = client.post("/cases", json=payload).json()["data"]["snapshotHash"]
        for unit in ("VND", "USD"):
            pin = client.post(
                "/cases/mixed/evidence/pin",
                headers={"If-Match": snapshot},
                json={"edge_id": unit, "is_pinned": True, "analyst_id": "a"},
            )
            snapshot = pin.json()["data"]["new_snapshot_hash"]
        queue = client.get("/cases").json()["data"]["items"][0]
        sar = client.get("/cases/mixed/sar").json()["data"]
        assert queue["totalFlowAmount"] is None
        assert sar["totalPinnedAmount"] is None
        assert queue["flowByCurrency"] == sar["pinnedByCurrency"] == {"VND": 1000.0, "USD": 1000.0}
        assert "1,000 USD" in sar["markdownReport"] and "1,000 VND" in sar["markdownReport"]
        assert "2,000" not in sar["markdownReport"]
