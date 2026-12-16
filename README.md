# Financial Crime Intelligence Platform

A Python backend for investigating transaction alerts and evaluating anti-money-laundering research. The CLI can turn synthetic AMLSim transactions into ranked cases. Analysts can use the Case API to inspect the transaction graph, pin evidence, record a decision and read a Markdown SAR draft.

Use the CLI or connect a client directly to the API on port 8000. This repository ships no browser workbench or reverse proxy.

## Prepare the AMLSim sample

Use Python 3.12 and [uv](https://docs.astral.sh/uv/). Run the following PowerShell commands from the repository root. The sample is required for seeding and the full test suite. It is excluded from Git. The [manifest](data/manifests/amlsim-20k-fanin200.json) pins the IBM AMLSim revision and checksum.

```powershell
uv sync --locked
$manifest = Get-Content -Raw data/manifests/amlsim-20k-fanin200.json | ConvertFrom-Json
$archive = $manifest.raw_archive_path
if (-not (Test-Path -LiteralPath $archive)) {
    New-Item -ItemType Directory -Force -Path (Split-Path $archive) | Out-Null
    Invoke-WebRequest "https://raw.githubusercontent.com/IBM/AMLSim/$($manifest.source_commit)/sample/20K_fanin200.tgz" -OutFile $archive
}
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $manifest.sha256) {
    throw "AMLSim archive checksum mismatch"
}
```

## Run the Case API

In the same shell, use a fresh SQLite file. The seed command ranks accounts using a heuristic over transactions up to the cutoff. It writes cases, evidence and graph records to the database. The output includes `seeded_count` and the case IDs.

```powershell
$env:DATABASE_URL = "sqlite:///data/fincrime_local.db"
uv run fincrime seed-alert-cases --archive $archive --top-k 5 --cutoff-tick 100
uv run uvicorn apps.case_api.main:app --host 127.0.0.1 --port 8000
```

Keep `DATABASE_URL` set for both commands. The CLI defaults to that SQLite path, while the API falls back to memory when the variable is unset. In memory, evidence pinning is unavailable and cases disappear on restart.

Open [the API reference](http://127.0.0.1:8000/docs) or query the queue from a second PowerShell window.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/healthz
Invoke-RestMethod http://127.0.0.1:8000/cases
```

| Action | HTTP route |
|---|---|
| Health and Prometheus metrics | `GET /healthz`, `GET /metrics` |
| List, create or read cases | `GET /cases`, `POST /cases`, `GET /cases/{case_id}` |
| Inspect evidence and graph context | `GET /cases/{case_id}/workbench` |
| Expand the transaction graph | `POST /cases/{case_id}/graph/expand` |
| Pin or unpin an edge with `If-Match` | `POST /cases/{case_id}/evidence/pin` |
| Request an advisory hypothesis | `POST /cases/{case_id}/hypothesis` |
| Record or read analyst feedback | `POST /cases/{case_id}/feedback`, `GET /cases/{case_id}/feedback` |
| Read the Markdown report for human review | `GET /cases/{case_id}/sar` |

These examples assume synthetic data and a local process. To require bearer authentication, set `CASE_API_AUTH_MODE=required` and supply `CASE_API_TOKEN` or a comma-separated `CASE_API_TOKENS` list of `analyst_id:token` pairs to the API process. Leave `DEEPSEEK_API_KEY` unset to keep outbound AI calls disabled. Hypotheses require evidence citations. Analysts retain the final decision.

## PostgreSQL and optional infrastructure

Set `POSTGRES_PASSWORD` in your shell to a private, URL-safe value. These commands validate the Compose configuration and start the API with its PostgreSQL 17 dependency. Stop any local server already listening on port 8000 first.

```powershell
docker compose -f infra/docker-compose.yml --profile app config --quiet
docker compose -f infra/docker-compose.yml --profile app up -d --build case-api
```

Compose runs Alembic migrations before starting the API. Its database is separate from local SQLite. To seed it, point the host CLI at the same PostgreSQL database using `DATABASE_URL` and run the seed command again. Use `127.0.0.1:5432` on the host, user `fincrime`, database `fincrime` and the `postgresql+psycopg` driver.

The default infrastructure stack includes PostgreSQL, Kafka and Redis. Start it with `docker compose -f infra/docker-compose.yml up -d` for local experiments. Streaming replay and parity tests can run without a live broker.

## Verify and develop

```powershell
uv run --locked pytest -q -rs
uv run --locked ruff check .
uv run --locked mypy src apps research migrations
```

Set `TEST_DATABASE_URL` to a disposable PostgreSQL database to include the integration tests. See the [release checklist](docs/runbooks/local-release.md) for the full verification procedure and [backend architecture](docs/architecture/README.md) for data flows, research boundaries and historical diagrams.

Released under the [Apache License 2.0](LICENSE).
