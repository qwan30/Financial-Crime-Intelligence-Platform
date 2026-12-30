from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from apps.case_api.main import create_app
from fincrime.cases.models import CaseSnapshot
from fincrime.storage.postgres import audit_events


def _headers(who: str) -> dict[str, str]:
    return {"Authorization": f"Bearer test-{who}"}


def _submit(client: TestClient, who: str, event: str, status: str, **extra: str) -> int:
    response = client.post(
        "/cases/c1/feedback",
        headers=_headers(who),
        json={
            "analystId": who,
            "eventId": event,
            "reason": "checked",
            "disposition": "ESCALATE",
            "adjudicationStatus": status,
            "snapshotHash": CASE.snapshot_hash,
            **extra,
        },
    )
    return response.status_code


CASE = CaseSnapshot.create_new("c1", "seed", created_at=datetime(2026, 1, 1, tzinfo=UTC))


def _client(url: str | None) -> TestClient:
    app = create_app(
        database_url=url,
        auth_tokens="alice:test-alice,bob:test-bob,carol:test-carol",
        auth_token="test-shared",
        auth_mode="required",
    )
    return TestClient(app)


@pytest.mark.parametrize("persistent", [False, True])
def test_review_requires_bound_distinct_reviewer_and_current_pending(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, persistent: bool
) -> None:
    monkeypatch.setenv("CASE_API_REVIEWERS", "bob, carol")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    url = f"sqlite:///{tmp_path / 'cases.db'}" if persistent else None
    with _client(url) as client:
        client.app.state.case_service.create(CASE)
        assert _submit(client, "alice", "e1", "ACCEPTED") == 403
        assert _submit(client, "shared", "e2", "PENDING") == 403
        assert _submit(client, "shared", "e3", "REJECTED", analystId="bob") == 403
        assert _submit(client, "bob", "e4", "ACCEPTED") == 409
        assert _submit(client, "bob", "e5", "PENDING") == 200
        assert _submit(client, "bob", "e6", "ACCEPTED") == 403
        assert _submit(client, "carol", "e7", "ACCEPTED", disposition="FALSE_POSITIVE") == 409
        assert _submit(client, "carol", "e8", "ACCEPTED", snapshotHash="a" * 64) == 409
        assert _submit(client, "carol", "e9", "ACCEPTED") == 200
        assert _submit(client, "carol", "e9", "ACCEPTED") == 200
        assert _submit(client, "carol", "e9", "ACCEPTED", reason="changed") == 409
        assert _submit(client, "carol", "e10", "REJECTED") == 409
        history = client.get("/cases/c1/feedback", headers=_headers("alice")).json()["data"]
        assert [event["eventId"] for event in history["items"]] == ["e9", "e5"]


def test_validation_errors_stay_client_errors(tmp_path: Path) -> None:
    with _client(f"sqlite:///{tmp_path / 'cases.db'}") as client:
        client.app.state.case_service.create(CASE)
        payload = CASE.model_dump(mode="json")
        payload["created_at"] = "2026-01-01T00:00:00"
        res = client.post("/cases", json=payload, headers=_headers("alice"))
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "VALIDATION_ERROR"
        res = client.post(
            "/cases/c1/evidence/pin",
            headers={**_headers("alice"), "If-Match": CASE.snapshot_hash},
            json={"edge_id": "x" * 129, "analyst_id": "alice", "is_pinned": True},
        )
        assert res.status_code == 422
        assert _submit(client, "alice", "e1", "PENDING", reason="  ") == 422


def _race(url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CASE_API_REVIEWERS", "bob,carol")
    with _client(url) as client:
        client.app.state.case_service.create(CASE)
        assert _submit(client, "alice", "p", "PENDING") == 200

        def review(who: str) -> int:
            return _submit(client, who, who, "ACCEPTED")

        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(review, ["bob", "carol"])) == [200, 409]


def test_one_sqlite_review_per_proposal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _race(f"sqlite:///{tmp_path / 'race.db'}", monkeypatch)


def test_one_postgres_review_per_proposal(
    postgres_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _race(postgres_url, monkeypatch)


def test_repeated_review_without_event_ids_does_not_reopen(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CASE_API_REVIEWERS", "bob")
    with _client(None) as client:
        client.app.state.case_service.create(CASE)
        for _ in range(2):
            for who, decision in [("alice", "PENDING"), ("bob", "ACCEPTED")]:
                response = client.post(
                    "/cases/c1/feedback",
                    headers=_headers(who),
                    json={
                        "analystId": who,
                        "reason": "checked",
                        "disposition": "ESCALATE",
                        "adjudicationStatus": decision,
                        "snapshotHash": CASE.snapshot_hash,
                    },
                )
                assert response.status_code == 200
        assert len(client.app.state.case_service.list_feedback("c1")) == 2


@pytest.mark.parametrize(
    ("auth_mode", "auth_token"),
    [(None, None), ("optional", "local-token"), ("required", None)],
)
def test_production_requires_non_empty_required_auth(
    monkeypatch: pytest.MonkeyPatch,
    auth_mode: str | None,
    auth_token: str | None,
) -> None:
    monkeypatch.setenv("CASE_API_ENV", "production")
    with pytest.raises(ValueError, match="Production Case API requires"):
        create_app(auth_mode=auth_mode, auth_token=auth_token)


def test_production_accepts_required_identity_bound_token(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CASE_API_ENV", "production")
    monkeypatch.setenv("CASE_API_ORGANIZATION", "org-a")
    monkeypatch.setenv("CASE_API_ANALYSTS", "alice")
    app = create_app(
        database_url=f"sqlite:///{tmp_path / 'tenant.db'}",
        auth_tokens="alice:local-token",
        auth_mode="required",
    )
    with TestClient(app) as client:
        assert client.get("/cases").status_code == 401
        assert client.get(
            "/cases", headers={"Authorization": "Bearer local-token"}
        ).status_code == 200
        with client.app.state.engine.connect() as conn:
            rows = conn.execute(select(audit_events)).all()
        assert {row.event_type for row in rows} >= {"config", "auth", "access"}


def test_production_rejects_identity_outside_allowlist(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CASE_API_ENV", "production")
    monkeypatch.setenv("CASE_API_ORGANIZATION", "org-a")
    monkeypatch.setenv("CASE_API_ANALYSTS", "alice")
    with pytest.raises(ValueError, match="must be identity-bound and match"):
        create_app(
            database_url=f"sqlite:///{tmp_path / 'tenant.db'}",
            auth_tokens="alice:alice-token,bob:bob-token",
            auth_mode="required",
        )


def test_tenant_binding_cannot_be_rebound_on_restart(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CASE_API_ENV", "production")
    monkeypatch.setenv("CASE_API_ORGANIZATION", "org-a")
    monkeypatch.setenv("CASE_API_ANALYSTS", "alice")
    db_url = f"sqlite:///{tmp_path / 'tenant.db'}"
    first = create_app(
        database_url=db_url, auth_tokens="alice:token", auth_mode="required"
    )
    with TestClient(first):
        pass

    monkeypatch.setenv("CASE_API_ORGANIZATION", "org-b")
    rebound = create_app(
        database_url=db_url, auth_tokens="alice:token", auth_mode="required"
    )
    with pytest.raises(RuntimeError, match="cannot be rebound"), TestClient(rebound):
        pass


def test_unowned_legacy_database_is_denied_in_production(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db_url = f"sqlite:///{tmp_path / 'legacy.db'}"
    legacy = create_app(database_url=db_url, auth_mode="optional")
    with TestClient(legacy) as client:
        client.app.state.case_service.create(CASE)

    monkeypatch.setenv("CASE_API_ENV", "production")
    monkeypatch.setenv("CASE_API_ORGANIZATION", "org-a")
    monkeypatch.setenv("CASE_API_ANALYSTS", "alice")
    production = create_app(
        database_url=db_url, auth_tokens="alice:token", auth_mode="required"
    )
    with pytest.raises(RuntimeError, match="unowned legacy data"), TestClient(production):
        pass
