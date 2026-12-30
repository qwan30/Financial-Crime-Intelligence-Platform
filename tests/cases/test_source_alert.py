import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from apps.case_api.main import create_app
from fincrime.cases.service import CaseConflict
from fincrime.cases.source_alert import SourceAlert, import_alert
from fincrime.storage.postgres import evidence_items


def sample():
    return json.loads(Path("configs/pilot-alert.json").read_text())


def check_intake(url):
    data = sample()
    first = import_alert(SourceAlert.model_validate(data), url)
    assert first.case_id == "source:demo:fan-in-07:v1"
    assert first.excluded_late == 1
    assert first.edge_count == 3
    data["transactions"].reverse()
    assert import_alert(SourceAlert.model_validate(data), url) == first
    with TestClient(create_app(database_url=url)) as client:
        path = "/cases/" + first.case_id
        case = client.get(path).json()["data"]
        assert case["snapshotHash"] == first.snapshot_hash
        assert set(case["traceEdgeIds"]) == {f"{first.case_id}:{tx}" for tx in ("t1", "t2", "t3")}
        assert client.get(path + "/workbench").status_code == 200
        sar = client.get(path + "/sar").json()["data"]["markdownReport"]
        for expected in ("FAN_IN", "KYC", "opening_balance", "PENDING", "2026-05-02", "synthetic"):
            assert expected in sar
        assert "2000000" not in sar
        pin = client.post(
            path + "/evidence/pin",
            headers={"If-Match": first.snapshot_hash},
            json={"edge_id": case["traceEdgeIds"][0], "is_pinned": True, "analyst_id": "a"},
        )
        assert pin.status_code == 200
        assert import_alert(SourceAlert.model_validate(data), url) == first
        assert client.get(path).json()["data"]["snapshotHash"] != first.snapshot_hash
        data["transactions"][-1]["amount_vnd"] += 1
        with pytest.raises(CaseConflict):
            import_alert(SourceAlert.model_validate(data), url)
        data["version"] = 2
        second = import_alert(SourceAlert.model_validate(data), url)
        assert second.previous_case_id == first.case_id
        assert (
            first.case_id
            in client.get("/cases/" + second.case_id + "/sar").json()["data"]["markdownReport"]
        )
        assert client.get("/cases").json()["data"]["total"] == 2
        assert client.get(path + "/sar").json()["data"]["pinCount"] == 1


def test_source_alert_sqlite(tmp_path):
    check_intake(f"sqlite:///{tmp_path / 'intake.db'}")


def test_source_alert_postgres(postgres_url):
    check_intake(postgres_url)


@pytest.mark.parametrize(
    "error", ["duplicate", "naive", "orphan", "fraction", "unavailable", "no_seed", "late_clock"]
)
def test_rejects_invalid_batches_before_writing(tmp_path, error):
    data = sample()
    tx = data["transactions"][0]
    match error:
        case "duplicate":
            data["transactions"].append(tx)
        case "naive":
            data["cutoff"] = "2026-05-01T10:05:00"
        case "orphan":
            data["version"] = 3
        case "fraction":
            tx["amount_vnd"] = 47.25
        case "unavailable":
            data["transactions"] = data["transactions"][-1:]
        case "no_seed":
            data["account"] = "absent"
        case "late_clock":
            tx["available_at"] = "2025-01-01T00:00:00Z"
    url = f"sqlite:///{tmp_path / 'reject.db'}"
    with pytest.raises((ValueError, CaseConflict)):
        import_alert(SourceAlert.model_validate(data), url)
    with TestClient(create_app(database_url=url)) as client:
        assert client.get("/cases").json()["data"]["total"] == 0


def test_missing_evidence_blocks_incomplete_exports(tmp_path):
    url = f"sqlite:///{tmp_path / 'missing.db'}"
    first = import_alert(SourceAlert.model_validate(sample()), url)
    with TestClient(create_app(database_url=url)) as client:
        with client.app.state.engine.begin() as conn:
            conn.execute(delete(evidence_items))
        for route in ("workbench", "sar"):
            response = client.get(f"/cases/{first.case_id}/{route}")
            assert response.status_code == 422
            assert response.json()["error"]["code"] == "TRACE_INTEGRITY_ERROR"


@pytest.mark.parametrize("drift", ["missing_edge", "edge", "evidence", "evidence_bytes", "pin"])
def test_inconsistent_records_block_export_and_reimport(tmp_path, drift):
    from sqlalchemy import select, update

    from fincrime.agent.tools import ReferentialIntegrityError
    from fincrime.evidence.models import canonical_json_bytes
    from fincrime.storage.postgres import graph_edges

    url = f"sqlite:///{tmp_path / 'drift.db'}"
    alert = SourceAlert.model_validate(sample())
    receipt = import_alert(alert, url)
    path = f"/cases/{receipt.case_id}"
    eid = receipt.case_id + ":t1"
    with TestClient(create_app(database_url=url)) as client:
        if drift == "pin":
            assert (
                client.post(
                    path + "/evidence/pin",
                    headers={"If-Match": receipt.snapshot_hash},
                    json={"edge_id": eid, "analyst_id": "a", "is_pinned": True},
                ).status_code
                == 200
            )
        with client.app.state.engine.begin() as conn:
            if drift == "missing_edge":
                conn.execute(delete(graph_edges))
            elif drift == "evidence_bytes":
                conn.execute(update(evidence_items).values(canonical_bytes=b"bad"))
            elif drift == "evidence":
                item = conn.scalar(select(evidence_items.c.payload))
                item["payload_summary"] = "modified"
                conn.execute(update(evidence_items).values(payload=item))
            else:
                clause = graph_edges.c.edge_id == eid
                row = conn.scalar(select(graph_edges.c.payload).where(clause))
                row["flow_amount"] = 42.0
                stmt = update(graph_edges).where(clause).values(payload=row)
                if drift == "pin":
                    stmt = stmt.values(canonical_bytes=canonical_json_bytes(row))
                conn.execute(stmt)
        for route in ("sar", "workbench"):
            res = client.get(path + "/" + route)
            assert res.status_code == 422
            assert res.json()["error"]["code"] == "TRACE_INTEGRITY_ERROR"
        with pytest.raises(ReferentialIntegrityError):
            import_alert(alert, url)
