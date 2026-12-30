"""Local end-to-end verification with independent server processes and ephemeral credentials."""

import json
import os
import secrets
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import httpx


def process_env(url):
    return dict(
        os.environ,
        DATABASE_URL=url,
        DEEPSEEK_API_KEY="",
        CASE_API_TOKEN="",
        PYTHONPATH=str(Path("src").resolve()),
    )


@contextmanager
def server(env):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with (
        subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "apps.case_api.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--log-level",
                "error",
            ],
            env=env,
        ) as process,
        httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=10) as client,
    ):
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError("Uvicorn exited before startup")
                try:
                    if client.get("/healthz").is_success:
                        break
                except httpx.ConnectError:
                    pass
                time.sleep(0.1)
            else:
                raise TimeoutError("Uvicorn startup timed out")
            yield client
        finally:
            process.terminate()
            process.wait(timeout=10)


def cli(env, *args):
    return json.loads(
        subprocess.check_output([sys.executable, "-m", "fincrime.cli", *args], env=env, timeout=120)
    )


def live_pilot(url):
    maker, checker = secrets.token_hex(20), secrets.token_hex(20)
    env = dict(
        process_env(url),
        CASE_API_AUTH_MODE="required",
        CASE_API_TOKENS=f"maker:{maker},checker:{checker}",
        CASE_API_REVIEWERS="maker,checker",
        CASE_API_PILOT_USERS="maker,checker",
    )
    intake = ("import-source-alert", "--input", "configs/pilot-alert.json")
    receipt = cli(env, *intake)
    assert receipt["edge_count"] == 3 and receipt["excluded_late"] == 1
    base = "/cases/" + receipt["case_id"]
    auth = {"Authorization": f"Bearer {maker}"}
    with server(env) as c:
        assert c.get(base + "/discovery?q=hub").status_code == 401
        c.headers.update(auth)
        data = c.get(base + "/discovery?q=hub").raise_for_status().json()["data"]
        candidate = data["candidates"][0]
        snap = data["snapshot_hash"]
        assert snap == receipt["snapshot_hash"]
        pin = c.post(
            base + "/evidence/pin",
            headers={"If-Match": snap},
            json={"edge_id": receipt["case_id"] + ":t1", "analyst_id": "maker", "is_pinned": True},
        )
        snap = pin.raise_for_status().json()["data"]["new_snapshot_hash"]
        for include, lower in ((False, 0), (True, 5_000_000)):
            result = (
                c.post(
                    base + "/investigation",
                    headers={"If-Match": snap},
                    json={
                        "query": "hub",
                        "account_id": candidate["account_id"],
                        "entity_id": candidate["entity_id"],
                        "edge_ids": ["t5"],
                        "include_opening": include,
                    },
                )
                .raise_for_status()
                .json()["data"]
            )
            assert result["attribution"]["lower_vnd"] == lower
            assert result["attribution"]["upper_vnd"] == 10_000_000
            snap = result["snapshot_hash"]
        proposal = {
            "analystId": "maker",
            "reason": "Synthetic manual review",
            "disposition": "ESCALATE",
            "snapshotHash": snap,
        }
        assert c.post(base + "/feedback", json=proposal).is_success
        approved = proposal | {"adjudicationStatus": "ACCEPTED"}
        assert c.post(base + "/feedback", json=approved).status_code == 403
        c.post(
            base + "/feedback",
            json=approved | {"analystId": "checker"},
            headers={"Authorization": f"Bearer {checker}"},
        ).raise_for_status()
        assert c.post(base + "/feedback", json=proposal).is_success
    assert cli(env, *intake) == receipt
    with server(env) as c:
        c.headers.update(auth)
        sar = c.get(base + "/sar").raise_for_status().json()["data"]
        assert sar["snapshotHash"] == snap
        assert sar["pinCount"] == 1 and sar["pinnedByCurrency"] == {"VND": 7_000_000}
        assert sar["latestAdjudicationStatus"] == "ACCEPTED"
        assert len(c.get(base + "/feedback").json()["data"]["items"]) == 2
        assert "[5,000,000, 10,000,000] VND" in sar["markdownReport"]
        print(
            "restart",
            receipt["case_id"],
            "pins",
            sar["pinCount"],
            "status",
            sar["latestAdjudicationStatus"],
            "AI",
            sar["hypothesisStatus"],
        )


def test_sqlite_cli_http_restart(tmp_path):
    live_pilot(f"sqlite:///{tmp_path / 'pilot.db'}")


def test_postgres_cli_http_restart(postgres_url):
    live_pilot(postgres_url)


def test_legacy_queue_http(tmp_path):
    env = dict(
        process_env(f"sqlite:///{tmp_path / 'legacy.db'}"),
        CASE_API_AUTH_MODE="optional",
        CASE_API_TOKENS="",
        CASE_API_REVIEWERS="",
        CASE_API_PILOT_USERS="",
    )
    seeds = cli(env, "seed-alert-cases", "--top-k", "5")
    with server(env) as c:
        items = c.get("/cases").raise_for_status().json()["data"]["items"]
        assert len(items) == 5
        assert [r["caseId"] for r in items] == [s["case_id"] for s in seeds["cases"]]
        path = "/cases/" + items[0]["caseId"]
        workbench = c.get(path + "/workbench").raise_for_status().json()["data"]
        edge = workbench["case"]["traceEdgeIds"][0]
        c.post(
            path + "/evidence/pin",
            headers={"If-Match": items[0]["snapshotHash"]},
            json={"edge_id": edge, "is_pinned": True, "analyst_id": "maker"},
        ).raise_for_status()
        c.post(
            path + "/feedback",
            json={"analystId": "maker", "reason": "manual review", "disposition": "ESCALATE"},
        ).raise_for_status()
        assert c.get(path + "/sar").raise_for_status().json()["data"]["pinCount"] == 1
        print("legacy CLI/HTTP queue 5/5, pin and SAR OK")
