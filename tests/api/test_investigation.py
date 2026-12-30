from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.case_api.main import create_app
from fincrime.cases.service import CaseConflict
from fincrime.cases.source_alert import SourceAlert, import_alert

ALERT = SourceAlert.model_validate_json(Path("configs/pilot-alert.json").read_bytes())
BASE = "/cases/" + ALERT.case_id(1)
SELECTION = {"query": "hub", "account_id": "hub", "entity_id": "entity-hub", "edge_ids": ["t5"]}


def headers(who="maker", snapshot=None):
    values = {"Authorization": f"Bearer test-{who}"}
    if snapshot:
        values["If-Match"] = snapshot
    return values


def pilot(url, monkeypatch):
    monkeypatch.setenv("CASE_API_PILOT_USERS", "maker,checker")
    monkeypatch.setenv("CASE_API_REVIEWERS", "maker,checker")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    return TestClient(
        create_app(
            database_url=url,
            auth_mode="required",
            auth_token="test-shared",
            auth_tokens="maker:test-maker,checker:test-checker,other:test-other",
        )
    )


def exercise(url, monkeypatch):
    receipt = import_alert(ALERT, url)
    with pytest.raises(CaseConflict, match="separate database"):
        import_alert(ALERT.model_copy(update={"organization": "other"}), url)
    foreign = import_alert(ALERT.model_copy(update={"alert_id": "other"}), url)
    with pilot(url, monkeypatch) as c:
        for path in ("/cases", BASE, BASE + "/sar", BASE + "/discovery?q=hub"):
            assert c.get(path).status_code == 401
            for who in ("other", "shared"):
                assert c.get(path, headers=headers(who)).status_code == 403
        for suffix in ("", "/workbench", "/sar", "/feedback", "/discovery?q=hub"):
            assert c.get("/cases/" + foreign.case_id + suffix, headers=headers()).status_code == 403
        assert c.get("/cases", headers=headers()).json()["data"]["total"] == 1
        assert c.get("/cases?q=other", headers=headers()).json()["data"]["total"] == 0
        assert c.post("/cases", headers=headers(), json={}).status_code == 403
        assert (
            c.get(BASE + "/discovery?q=hub&organization=other", headers=headers()).status_code
            == 422
        )
        search = c.get(BASE + "/discovery?q=hub", headers=headers()).json()["data"]
        assert search["candidates"][0]["sources"]
        assert {p["id"] for p in search["transactions"]} == {"t1", "t2", "t3", "t5", "t6", "t7"}
        assert not c.get(BASE + "/discovery?q=t4", headers=headers()).json()["data"]["transactions"]
        assert (
            c.get(BASE, headers=headers()).json()["data"]["snapshotHash"] == receipt.snapshot_hash
        )
        route = BASE + "/investigation"
        assert c.post(route, json=SELECTION, headers=headers()).status_code == 428
        for bad in (
            {"edge_ids": ["t4"]},
            {"edge_ids": ["t6"]},
            {"edge_ids": ["t7"]},
            {"entity_id": "foreign"},
            {"balance_vnd": 1},
            {"organization": "other"},
        ):
            assert (
                c.post(
                    route, json=SELECTION | bad, headers=headers(snapshot=receipt.snapshot_hash)
                ).status_code
                == 422
            )

        def save(change):
            return c.post(
                route, json=SELECTION | change, headers=headers(snapshot=receipt.snapshot_hash)
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(save, [{}, {"assessment": "disputed"}]))
        assert sorted(r.status_code for r in responses) == [200, 409]
        winner = next(i for i, r in enumerate(responses) if r.is_success)
        change = {"assessment": "disputed"} if winner else {}
        first = responses[winner].json()["data"]
        assert save(change).json()["data"] == first
        assert first["attribution"]["width_vnd"] == 10_000_000
        assert first["attribution"]["status"] == "conditional"
        assert first["attribution"]["next_evidence"]
        old = first["snapshot_hash"]

        def feedback(who, status, snap):
            return c.post(
                BASE + "/feedback",
                headers=headers(who),
                json={
                    "analystId": who,
                    "adjudicationStatus": status,
                    "reason": "review",
                    "disposition": "ESCALATE",
                    "snapshotHash": snap,
                },
            )

        assert feedback("maker", "PENDING", old).is_success
        assert feedback("maker", "ACCEPTED", old).status_code == 403
        assert feedback("checker", "ACCEPTED", old).is_success
        res = c.post(
            route,
            json=SELECTION | {"include_opening": True, "assessment": "disputed"},
            headers=headers(snapshot=old),
        )
        second = res.json()["data"]
        snap = second["snapshot_hash"]
        assert snap != old
        assert (second["attribution"]["lower_vnd"], second["attribution"]["upper_vnd"]) == (
            5_000_000,
            10_000_000,
        )
        assert c.get(BASE + "/sar", headers=headers()).json()["data"]["latestDisposition"] is None
        assert feedback("checker", "ACCEPTED", old).status_code == 409
        assert feedback("maker", "PENDING", snap).is_success
        assert feedback("checker", "ACCEPTED", snap).is_success
        assert import_alert(ALERT, url) == receipt
    with pilot(url, monkeypatch) as c:
        sar = c.get(BASE + "/sar", headers=headers()).json()["data"]
        assert sar["snapshotHash"] == snap and sar["latestAdjudicationStatus"] == "ACCEPTED"
        assert all(
            s in sar["markdownReport"]
            for s in ("disputed", "5,000,000", "10,000,000", "t5", "registry", old, snap, "DRAFT")
        )
        assert len(c.get(BASE + "/feedback", headers=headers()).json()["data"]["items"]) == 4
    monkeypatch.delenv("CASE_API_PILOT_USERS")
    monkeypatch.delenv("CASE_API_REVIEWERS")
    with pytest.raises(RuntimeError, match="pilot"), TestClient(create_app(database_url=url)):
        pass


def test_investigation_sqlite(tmp_path, monkeypatch):
    exercise(f"sqlite:///{tmp_path / 'pilot.db'}", monkeypatch)


def test_investigation_postgres(postgres_url, monkeypatch):
    exercise(postgres_url, monkeypatch)


def test_reject_inexact_eligible_total():
    payload = ALERT.model_dump()
    for tx, amount in zip(payload["transactions"][:3], (2**53 - 1, 2, 2), strict=True):
        tx["amount_vnd"] = amount
    with pytest.raises(ValueError, match="exact graph range"):
        SourceAlert.model_validate(payload)
    payload["transactions"][0]["amount_vnd"] -= 4
    SourceAlert.model_validate(payload)


def test_protected_evidence_and_drift(tmp_path, monkeypatch):
    from sqlalchemy import select, update

    from fincrime.evidence.models import canonical_json_bytes
    from fincrime.storage.postgres import graph_edges

    url = f"sqlite:///{tmp_path / 'drift.db'}"
    receipt = import_alert(ALERT, url)
    with (
        TestClient(create_app(database_url=url, auth_mode="optional")) as legacy,
        pilot(url, monkeypatch) as c,
    ):
        assert legacy.get(BASE + "/discovery?q=hub").status_code == 403
        assert legacy.get("/cases?organization=demo").status_code == 422
        result = c.post(
            BASE + "/investigation", json=SELECTION, headers=headers(snapshot=receipt.snapshot_hash)
        )
        assert result.status_code == 200
        assert legacy.get(BASE + "/sar").status_code == 403
        c.post(
            BASE + "/evidence/pin",
            headers=headers(snapshot=result.json()["data"]["snapshot_hash"]),
            json={"edge_id": receipt.case_id + ":t1", "analyst_id": "maker", "is_pinned": True},
        ).raise_for_status()
        retry = c.post(
            BASE + "/investigation", json=SELECTION, headers=headers(snapshot=receipt.snapshot_hash)
        )
        assert retry.status_code == 409
        with c.app.state.engine.begin() as conn:
            clause = graph_edges.c.edge_id == receipt.case_id + ":t5"
            row = conn.scalar(select(graph_edges.c.payload).where(clause))
            row["flow_amount"] += 1
            conn.execute(
                update(graph_edges)
                .where(clause)
                .values(payload=row, canonical_bytes=canonical_json_bytes(row))
            )
        for route in ("/discovery?q=hub", "/workbench", "/sar"):
            assert c.get(BASE + route, headers=headers()).status_code == 422
