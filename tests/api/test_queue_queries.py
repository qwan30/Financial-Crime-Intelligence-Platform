from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import event

from apps.case_api.main import create_app
from fincrime.cases.alert_bridge import seed_cases_from_amlsim_archive


def check_queue(url: str) -> None:
    seeds = seed_cases_from_amlsim_archive(
        Path("data/raw/amlsim/sample/20K_fanin200.tgz"),
        database_url=url,
        max_rows=500,
    )
    with TestClient(create_app(database_url=url)) as client:
        queries = []
        event.listen(
            client.app.state.engine, "before_cursor_execute", lambda *args: queries.append(args[2])
        )
        items = client.get("/cases?limit=5").json()["data"]["items"]
        assert len(queries) <= 7
        assert [i["caseId"] for i in items] == [s.case_id for s in seeds]
        assert [i["seedRiskScore"] for i in items] == [s.risk_score for s in seeds]
        assert client.get("/cases?limit=1&offset=1").json()["data"]["items"] == items[1:2]
        assert client.get("/cases?offset=10").json()["data"] == {"items": [], "total": 5}
        assert client.get("/cases?disposition=invalid").status_code == 422
        assert client.get("/cases", params={"q": "%"}).json()["data"]["total"] == 0
        queries.clear()
        assert client.get(f"/cases/{seeds[0].case_id}/workbench").status_code == 200
        assert len(queries) <= 6
        assert (
            client.post(
                f"/cases/{seeds[0].case_id}/feedback",
                json={"analystId": "a", "reason": "verify", "disposition": "ESCALATE"},
            ).status_code
            == 200
        )
        queries.clear()
        page = client.get("/cases?disposition=UNREVIEWED&limit=1").json()["data"]
        assert page["total"] == 4 and page["items"] == items[1:2]
        assert len(queries) <= 7


def test_queue_sqlite(tmp_path: Path) -> None:
    check_queue(f"sqlite:///{tmp_path / 'queue.db'}")


def test_queue_postgres(postgres_url: str) -> None:
    check_queue(postgres_url)
