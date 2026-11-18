# Financial Crime Intelligence Platform

An intelligence platform and TraceBench evaluation harness for anti-money laundering (AML) research, forensic graph investigation, and streaming transaction triage.

The platform integrates temporal graph feature engineering, statistical and graph neural network baselines, an automated Alert-to-Case `TraceLab` bridge, a guarded investigator reasoning copilot, and an interactive Forensic Command Center workbench with end-to-end evidence provenance.

---

## Core Trust Model

The platform enforces strict operational boundaries for scientific reproducibility, audit compliance, and data integrity:

- **Leakage-Free Temporal Graph Construction**: Point-in-time account feature calculation and cutoff-aware `MultiDiGraph` construction prevent future-data contamination during training, triage, and `TraceLab` candidate generation.
- **Cryptographic Lineage & Verified Receipts**: Ingested datasets produce deterministic SHA-256 provenance hashes and write-once Parquet artifacts. Every model release is sealed with a SHA-256 manifest and XXE-hardened JUnit XML test receipt verification (`verify_junit_xml_receipt`).
- **Rigorous Model Promotion Gating**: An ordered training-run state machine enforces 5-seed bootstrap evaluation before any model can be promoted.
- **Guarded, Numerically Grounded AI Reasoning**: The DeepSeek reasoning provider is optional, budget-managed, and fail-closed (`INSUFFICIENT_EVIDENCE`, `AI_UNAVAILABLE`, `AI_INVALID_OUTPUT`). Every hypothesis claim must cite valid case evidence IDs and pass semantic numeric grounding (`is_claim_numerically_grounded`).
- **Dual-Dialect Persistence & Idempotent Audit Trail**: Relational persistence runs out-of-the-box on SQLite (`sqlite:///data/fincrime_local.db` with `PRAGMA foreign_keys=ON`) and scales to PostgreSQL 17 (`JSONB` + `SELECT ... FOR UPDATE` pinning locks). Analyst adjudications are recorded as immutable `AnalystFeedbackEvent` entries bound to snapshot hashes.
- **O(1) Streaming Parity**: Persistent copy-on-write online graph accumulation (`OnlineGraphAccumulator`) processes >38,000 events/s while preserving bit-exact `float.hex()` parity against the batch NetworkX oracle, backed by durable JSONL quarantine.

---

## System Architecture

The implemented architecture is organized into three integrated operating lanes:

1. **Offline Research, TraceLab & Alert-to-Case Bridge**: Raw transaction extraction, quarantine, temporal graph feature calculation, tabular (Logistic Regression, LightGBM) and GraphSAGE training, bootstrap promotion gates, `TraceLab` causal tracing, automated alert-to-case seeding (`fincrime seed-alert-cases`), and SHA-256 release packaging.
2. **Investigator Command Center & Guarded Case API**: FastAPI Case API with Bearer authentication, dual-dialect SQLite/PostgreSQL storage, SAR transaction pinning, regulatory SAR/STR Markdown dossier generation, Prometheus `/metrics`, and a React 19 + Cytoscape Forensic Command Center UI.
3. **Streaming Replay & Quarantine**: Strict envelope parsing, replay state machine, path-traversal-hardened JSONL quarantine, and an $O(1)$ persistent online graph accumulator verified for bit-exact offline/online parity.

[![Implemented System Architecture](docs/architecture/archify/implemented-system.gif)](docs/architecture/archify/implemented-system.html)

> **Interactive, Vector & Video Artifacts:**
> - [**Open Interactive HTML App**](docs/architecture/archify/implemented-system.html): Live canvas with zoom/pan, chapter navigation, component spotlighting, and dark/light theme switching.
> - [**View Vector SVG**](docs/architecture/archify/implemented-system.svg) · [**Watch WebM Video**](docs/architecture/archify/implemented-system.webm)

---

## Investigation & Adjudication Workflow

The forensic workflow connects automated graph triage to human analyst adjudication:

1. **Automated Case Seeding & Queue Triage**: `uv run fincrime seed-alert-cases` scores accounts on point-in-time graph features, runs `TraceLab` causal flow tracing, and persists cases with balanced supporting and mitigating SHA-256 `EvidenceItem` records. Analysts filter and prioritize cases via `GET /cases`.
2. **Graph Exploration, Pinning & Guarded Hypothesis**: `GET /cases/{case_id}/workbench` hydrates the immutable `CaseSnapshot`, bounded 3-hop graph, and pinned transactions (`POST /cases/{case_id}/evidence/pin`). DeepSeek Reasoner hypotheses validate cited evidence IDs and numeric claims before surfacing.
3. **Adjudication & Regulatory SAR Export**: Investigators record idempotent dispositions via `POST /cases/{case_id}/feedback`, audit history via `GET /cases/{case_id}/feedback`, and export cryptographic SAR/STR Markdown dossiers via `GET /cases/{case_id}/sar`.

[![Investigation & Adjudication Workflow](docs/architecture/archify/investigation-workflow.gif)](docs/architecture/archify/investigation-workflow.html)

> **Interactive, Vector & Video Artifacts:**
> - [**Open Interactive HTML App**](docs/architecture/archify/investigation-workflow.html): Step through animated state transitions, trace prompt/evidence flows, and inspect fail-closed branches.
> - [**View Vector SVG**](docs/architecture/archify/investigation-workflow.svg) · [**Watch WebM Video**](docs/architecture/archify/investigation-workflow.webm)

---

## Implemented Capabilities

| Subsystem | Components / Modules | Implemented Capability |
|---|---|---|
| **Data Ingestion & Quality** | `src/fincrime/data` | Safe archive extraction, source adapters, quarantine routing, write-once Parquet artifacts, provenance hashing, split leakage checks. |
| **Graph, Features & TraceLab** | `src/fincrime/graph`, `features`, `tracing` | Cutoff-aware NetworkX `MultiDiGraph`, point-in-time account features, `TraceLab` causal forward/backward/both candidate tracing with root-branch fairness. |
| **Alert-to-Case Bridge & CLI** | `src/fincrime/cases/alert_bridge.py`, `import_canvas.py`, `cli.py` | End-to-end AMLSim/event triage scoring to `TraceLab` to persistent relational cases via `fincrime seed-alert-cases` and `fincrime import-canvas`. |
| **Model Training & Gating** | `src/fincrime/training` | Logistic Regression, LightGBM, 2-layer GraphSAGE (PyG), 5-seed bootstrap statistical promotion gate, ordered training state machine. |
| **Evaluation, Telemetry & Release** | `src/fincrime/evaluation`, `mlops`, `monitoring`, `release` | Detection/tracing metrics, MLflow logging, PSI drift calculation, route-normalized Prometheus `/metrics`, SHA-256 release manifests with XXE-safe JUnit XML receipt verification. |
| **Case API & Dual-Dialect Storage** | `apps/case_api`, `src/fincrime/storage`, `cases`, `evidence` | SQLite & PostgreSQL 17 persistence (`JSON().with_variant(JSONB(), "postgresql")`), Bearer auth & rate limiting, `/cases` queue, `/workbench`, `/evidence/pin`, `/graph/expand`, `/hypothesis`, `/feedback` (POST/GET), `/sar`, and `/metrics`. |
| **Forensic Command Center UI** | `apps/investigator-web` | React 19, Vite 6, Cytoscape graph canvas, Case Triage Queue (`@container` responsive table + KPIs), native `<dialog>` SAR Export & Session Auth modals, segmented Inspector `[role="tablist"]`, and adjudication timeline. |
| **Guarded AI Reasoning** | `src/fincrime/agent` | `GuardedDeepSeekProvider` with token budget reservation, fund-trace prompt grounding, citation validation, semantic numeric claim verification (`CLAIM-012`), and fail-closed handling. |
| **Streaming & Parity** | `src/fincrime/streaming` | Strict transaction envelopes, replay state machine, path-traversal-hardened JSONL quarantine, $O(1)$ persistent `OnlineGraphAccumulator` with bit-exact offline/online parity. |

---

## Honest Implementation Boundaries

| Area | Current Implemented Code | Planned Target Architecture |
|---|---|---|
| **Storage & Persistence** | Dual-dialect SQLAlchemy Core persistence (`sqlite:///data/fincrime_local.db` local zero-setup + PostgreSQL 17 `JSONB` with Alembic migrations and CI integration) plus thread-safe in-memory stores. | Distributed read replicas and Redis 8.0 distributed cache/rate-limit backing. |
| **Messaging & Ingestion** | Deterministic streaming replay state machine, $O(1)$ persistent online graph accumulator, and durable JSONL file quarantine. | Live Kafka 4.0 consumer/producer transport adapters with committed consumer group offsets. |
| **Advanced Graph Models** | Logistic Regression, LightGBM, and 2-layer GraphSAGE; `advanced_gate.py` enforces empirical promotion (`JUSTIFIED_NULL` unless statistically superior). | Heterogeneous Graph Transformers (HGT) and Temporal Graph Networks (TGN). |
| **AI Role & Autonomy** | Advisory copilot only; enforces citation + numeric grounding; fails closed to `AI_UNAVAILABLE` or `AI_INVALID_OUTPUT`; requires human adjudication; generates structured SAR dossiers for analyst review. | Multi-jurisdiction regulatory XML e-filing connectors and OIDC/SSO federation. |
| **Architecture Documentation** | `docs/architecture/archify/*` represents current codebase implementation. | `docs/architecture/diagrams/*` represents multi-cluster target specifications. |

---

## Getting Started

### Prerequisites

- **Python**: `>=3.12,<3.13` with [uv](https://docs.astral.sh/uv/) package manager
- **Node.js**: `>=20` with `npm` (for Investigator Command Center UI)
- **Docker**: (Optional) for containerized PostgreSQL 17 / full-stack deployment

---

### 1. Python Environment & Tests

```bash
uv sync --all-groups
uv run --all-groups pytest -q --tb=short
```

---

### 2. Seed Local SQLite Case Database (Zero-Docker Quickstart)

Seed real `TraceLab` alert cases from the bundled AMLSim archive plus the Vietnamese forensic demo case (`canvas_vn_01`) directly into local SQLite:

```bash
uv run fincrime seed-alert-cases \
  --archive data/raw/amlsim/sample/20K_fanin200.tgz \
  --database-url sqlite:///data/fincrime_local.db \
  --top-k 5 \
  --cutoff-tick 100 \
  --include-demo-fixture
```

You can also import an individual forensic canvas fixture:

```bash
uv run fincrime import-canvas \
  --fixture tests/fixtures/forensic_canvas.json \
  --database-url sqlite:///data/fincrime_local.db
```

---

### 3. Run the Case API

Start the FastAPI server backed by local SQLite (or set `DATABASE_URL=postgresql+psycopg://...` for PostgreSQL 17):

```bash
DATABASE_URL=sqlite:///data/fincrime_local.db uv run uvicorn apps.case_api.main:app --host 127.0.0.1 --port 8000
```

Key routes available:
- `GET /healthz`: Liveness probe
- `GET /metrics`: Prometheus request counters (`fincrime_api_requests_total`), latency histograms, and drift gauges
- `GET /cases`: Paginated case triage queue with search (`q`) and disposition filters (`UNREVIEWED`, `CONFIRMED_SUSPICIOUS`, `ESCALATE`, `FALSE_POSITIVE`, `INSUFFICIENT_EVIDENCE`)
- `POST /cases` & `GET /cases/{case_id}`: Create or fetch immutable `CaseSnapshot` records
- `GET /cases/{case_id}/workbench`: Aggregated case snapshot, evidence, bounded graph trace, pins, and hypothesis
- `POST /cases/{case_id}/evidence/pin`: Optimistic-concurrency (`If-Match`) transaction pinning for SAR dossiers
- `POST /cases/{case_id}/graph/expand`: Bounded 3-hop / 100-edge neighborhood expansion
- `POST /cases/{case_id}/hypothesis`: Guarded DeepSeek hypothesis generation with rate limiting and snapshot caching
- `POST /cases/{case_id}/feedback` & `GET /cases/{case_id}/feedback`: Submit idempotent analyst adjudication and retrieve audit history
- `GET /cases/{case_id}/sar`: Export regulatory SAR/STR Markdown dossier with cryptographic snapshot attestation

---

### 4. Run the Forensic Command Center Web UI

Located under `apps/investigator-web` (proxies `/cases`, `/healthz`, and `/metrics` to `http://127.0.0.1:8000`):

```bash
cd apps/investigator-web
npm ci
npm run dev
```

Frontend verification gates:

```bash
npm test -- --run
npm run build
npx playwright test
```

To run the unmocked full-stack Playwright E2E spec against a live Case API + seeded database:

```bash
LIVE_E2E=1 npx playwright test e2e/live-fullstack.spec.ts --project=chromium-1440
```

---

### 5. Full-Stack Docker Compose (`--profile app`)

`infra/docker-compose.yml` binds all ports strictly to `127.0.0.1` and includes healthchecked containers for infrastructure (`postgres`, `redis`, `kafka`) as well as production application images (`infra/Dockerfile.api` and `infra/Dockerfile.web` under the `app` profile):

```bash
# Infrastructure services only (PostgreSQL 17, Redis 8.0, Kafka 4.0)
POSTGRES_PASSWORD=fincrime_local docker compose -f infra/docker-compose.yml up -d

# Full-stack deployment (PostgreSQL 17 + Case API on 127.0.0.1:8000 + Web UI on 127.0.0.1:8080)
POSTGRES_PASSWORD=fincrime_local docker compose -f infra/docker-compose.yml --profile app up -d --build
```

---

## Documentation & License

- **Target Architecture Documentation**: See [docs/architecture/README.md](docs/architecture/README.md) for target specifications, C4 diagrams, and domain entity relationships.
- **License**: Released under the [Apache-2.0 License](LICENSE).
