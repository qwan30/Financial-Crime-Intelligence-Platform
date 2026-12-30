# Financial Crime Intelligence Platform

A Python backend for investigating transaction alerts and evaluating anti-money-laundering research. The CLI can turn synthetic AMLSim transactions into ranked cases. Analysts can use the Case API to inspect the transaction graph, pin evidence, record a decision and read a Markdown SAR draft.

Use the CLI or connect a client directly to the API on port 8000. This repository includes the server-rendered workbench at `/analyst/` and a separately buildable React workbench under `apps/case_ui`. An optional Nginx edge serves the React app and forwards protected API routes.

See the [five-module acceptance review (Vietnamese)](reports/2026-12-27-backend-acceptance.md) for measured results, limitations and the proposed analyst pilot.

## Analyst workbench UI

The Case API serves a responsive analyst workbench from `apps/case_api/static/index.html`. It covers the assigned queue, evidence and transaction discovery, graph expansion, possible attribution bounds, advisory hypothesis status, evidence pinning, maker/checker review history and SAR draft review. The UI keeps synthetic-data and human-review caveats visible, and supports light/dark theme switching.

Use the protected pilot setup below, then open `http://127.0.0.1:8000/` in a browser. The same page is mounted at `/analyst/`.

## Run the protected investigation pilot

Use a **fresh, dedicated database** for the [synthetic VND exercise](docs/runbooks/investigation.md). Configure required authentication and `CASE_API_PILOT_USERS` before starting the service. The pilot serves one assigned case, disables external AI, and allows ledger discovery, identity disputes, conditional attribution and two-person review. The [acceptance report](reports/investigation-acceptance.md) covers scope, measurements and limitations.

Run the complete local exercise on SQLite with Python 3.12 and uv. The test starts and restarts Uvicorn on loopback with ephemeral credentials.

```powershell
uv sync --locked
if ($LASTEXITCODE) { throw "Sync failed" }
uv run --locked pytest -s tests/api/test_pilot_http.py::test_sqlite_cli_http_restart
if ($LASTEXITCODE) { throw "Investigation failed" }
```

## Investigate an existing synthetic alert

With Python 3.12 and [uv](https://docs.astral.sh/uv/), run this from the repository root. This path needs no AMLSim archive or model.

```powershell
uv sync --locked
$env:DATABASE_URL = "sqlite:///data/pilot.db"
uv run fincrime import-source-alert --input configs/pilot-alert.json
uv run uvicorn apps.case_api.main:app --host 127.0.0.1 --port 8000
```

Open [the sample workbench](http://127.0.0.1:8000/cases/source:demo:fan-in-07:v1/workbench) on a local server with optional authentication. The [fixture](configs/pilot-alert.json) supplies an account alert and four transfers in whole VND. Three are visible at cutoff. One arrived late. The evidence names missing KYC and opening balance. The candidate paths cannot establish where the outgoing funds originated.

An identical import returns the original receipt even after pinning. Use the current workbench snapshot for edits. Changed input requires the next consecutive version for the same organization and alert. This creates a linked case and preserves the previous one. Only use synthetic data. Use one database per source organization. The unprotected example above is for legacy intake only. Never point it at a pilot database.

### Bootstrap a disposable local pilot database

The repository includes a deterministic synthetic alert fixture for a quick local workbench. The bootstrap script refuses to overwrite an existing SQLite file and does not create credentials or call an external AI provider.

```powershell
uv sync --locked
./infra/bootstrap-pilot.ps1
$env:DATABASE_URL = "sqlite:///data/fcip_pilot.db"
$env:CASE_API_AUTH_MODE = "required"
$env:CASE_API_TOKENS = "maker:local-maker,checker:local-checker"
$env:CASE_API_REVIEWERS = "checker"
uv run uvicorn apps.case_api.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`, use analyst ID `maker` and the `local-maker` token, then use a separate reviewer token for checker approval. Pass a different `-DatabaseUrl` when you need another disposable store. The script only accepts `sqlite:///` URLs and requires the target file to be absent.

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
| Search the authorized synthetic ledger | `GET /cases/{case_id}/discovery?q=hub` |
| Save a candidate, evidence and bounds with `If-Match` | `POST /cases/{case_id}/investigation` |
| Expand the transaction graph | `POST /cases/{case_id}/graph/expand` |
| Pin or unpin an edge with `If-Match` | `POST /cases/{case_id}/evidence/pin` |
| Request an advisory hypothesis | `POST /cases/{case_id}/hypothesis` |
| Record or read analyst feedback | `POST /cases/{case_id}/feedback`, `GET /cases/{case_id}/feedback` |
| Read the Markdown report for human review | `GET /cases/{case_id}/sar` |

The queue sorts newest first, then by descending `seedRiskScore`, seed and case ID. `maxRiskScore` can belong to a neighbor. Check `missingEdgeCount` before interpreting totals. For mixed currencies, read `flowByCurrency` and `pinnedByCurrency` because the corresponding scalar totals are null. Use a fresh seed database when comparing with earlier versions. Trace evidence and snapshot hashes have changed.

### Require independent review

Optional authentication is for isolated demos only. For a local two-person exercise, set these variables before starting the API in a clean shell. Use distinct credentials from a secret manager for persistent environments.

```powershell
$maker = [guid]::NewGuid().ToString("N")
$checker = [guid]::NewGuid().ToString("N")
$env:CASE_API_AUTH_MODE = "required"
$env:CASE_API_TOKENS = "maker:$maker,checker:$checker"
$env:CASE_API_REVIEWERS = "checker"
```

Send the relevant secret in the Bearer authorization header. In required mode, pin and feedback calls need an identity-bound token matching the analyst. A plain `CASE_API_TOKEN` without an identity cannot perform these operations. Submit a pending disposition, then have a different listed reviewer adjudicate the same disposition on the same snapshot. After a pin change, refresh the snapshot and review again. Leave `DEEPSEEK_API_KEY` unset to disable outbound AI calls. Analysts retain the final decision.

## PostgreSQL and optional infrastructure

Set `POSTGRES_PASSWORD` in your shell to a private, URL-safe value. These commands validate the Compose configuration and start the API with its PostgreSQL 17 dependency. Stop any local server already listening on port 8000 first.

```powershell
docker compose -f infra/docker-compose.yml --profile app config --quiet
docker compose -f infra/docker-compose.yml --profile app up -d --build case-api
```

Compose runs Alembic migrations before starting the API. Its database is separate from local SQLite. To seed it, point the host CLI at the same PostgreSQL database using `DATABASE_URL` and run the seed command again. Use `127.0.0.1:5432` on the host, user `fincrime`, database `fincrime` and the `postgresql+psycopg` driver.

The default infrastructure stack includes PostgreSQL, Kafka and Redis. Start it with `docker compose -f infra/docker-compose.yml up -d` for local experiments. Streaming replay and parity tests can run without a live broker.

### Optional reverse proxy

The optional Nginx profile provides a single edge on port 8080. The `case-ui` service serves the built React workbench at `/`, while protected API routes are forwarded to the healthy Case API. The legacy server-rendered workbench remains available at `/analyst/`, and authentication and authorization remain enforced by FastAPI.

```powershell
$env:POSTGRES_PASSWORD = "replace-with-a-local-secret"
docker compose -f infra/docker-compose.yml --profile app --profile proxy up -d --build
```

Open `http://127.0.0.1:8080/`. The proxy configuration is in `infra/nginx.conf`. Terminate TLS, apply an external access policy and provide production secrets at the deployment boundary. The repository proxy is intended for local or internal staging use.

### Build the separate frontend

The React workbench is an independent Vite app. Use the API origin only when the development server is not fronted by its Vite proxy.

```powershell
npm ci --prefix apps/case_ui
$env:VITE_API_ORIGIN = "http://127.0.0.1:8000"
npm run dev --prefix apps/case_ui
```

For a production artifact, run `npm run build --prefix apps/case_ui`. The Compose `case-ui` service uses `infra/Dockerfile.frontend` and serves the generated `dist` directory behind the optional proxy.

## Verify and develop

```powershell
uv run --locked pytest -q -rs
uv run --locked ruff check .
uv run --locked mypy src apps research migrations
npm run build --prefix apps/case_ui
npm --prefix tests/ui/playwright test
npm --prefix tests/ui/playwright run test:react
```

Set `TEST_DATABASE_URL` to a disposable PostgreSQL database to include the integration tests. See the [release checklist](docs/runbooks/local-release.md) for the full verification procedure and [backend architecture](docs/architecture/README.md) for data flows, research boundaries and historical diagrams.

Released under the [Apache License 2.0](LICENSE).
