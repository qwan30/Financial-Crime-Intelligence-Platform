# Backend architecture

The application exposes a Python CLI and a FastAPI service. The workbench is an API response that clients can render. The graph and evidence services run on the server.

```mermaid
flowchart LR
    A[AMLSim archive] --> B[Cutoff and account scoring]
    S[Synthetic account alert] --> T[Availability cutoff and source version]
    T --> C
    B --> C[Trace candidates and evidence]
    C --> D[(SQLite or PostgreSQL)]
    D <--> E[Case API]
    P[Read-only synthetic ledger] --> Q[Authorized discovery and selection]
    Q --> R[Conditional VND bounds]
    R --> D
    F[Analyst client] <--> E
    E --> G[Markdown SAR draft]
    E -. optional .-> H[Guarded DeepSeek provider]
    I[Point-in-time features] --> J[Logistic regression or LightGBM]
    J --> K[Evaluation and run artifacts]
    L[Transaction events] --> M[Replay and online graph state]
    M --> N[Parity and drift checks]
```

## From alert to analyst decision

[Source alert intake](../../src/fincrime/cases/source_alert.py) bypasses ranking. It accepts one versioned synthetic account alert with at most 15,000 transfers, validates timezone-aware timestamps and filters by availability at cutoff. It traces up to three hops and 40 edges. The receipt describes the original import. Each subsequent input version has its own case ID. Keep the input file for replay. The case database contains selected edges and a digest, not a complete source ledger.

1. [The CLI](../../src/fincrime/cli.py) accepts an AMLSim archive. [The alert bridge](../../src/fincrime/cases/alert_bridge.py) filters by tick, caps rows, scores accounts heuristically and selects up to `top_k` seeds. A seed score helps prioritize review. The command does not load trained model weights.
2. [Trace candidates](../../src/fincrime/tracing/candidates.py) provide bounded transaction paths. The bridge persists graph records, evidence and case snapshots. The standalone `trace-import-amlsim` and `trace` commands remain available for tracing experiments.
3. [The Case API](../../apps/case_api/main.py) reads the same store using `DATABASE_URL`. PostgreSQL uses Alembic migrations. SQLite supports standalone use. The in-memory fallback cannot persist pins. Clients send the current snapshot hash with `If-Match` when pinning evidence.
4. Analysts inspect the workbench, expand neighborhoods, submit feedback and retrieve a [Markdown SAR draft](../../apps/case_api/sar.py). The optional [DeepSeek provider](../../src/fincrime/agent/deepseek.py) checks budgets, evidence citations and numerical grounding. A hypothesis cannot adjudicate a case. The export requires human review and performs no filing.

The [persistent queue](../../src/fincrime/storage/queue.py) filters and pages in SQL. Dispositions in the queue and draft reference only the current snapshot. Feedback history retains earlier events. [Required authentication](../../README.md#require-independent-review) binds pin and feedback writes to analyst IDs and separates proposal from review.

The [pilot](../runbooks/investigation.md) binds a server allowlist to the exact demo case before counting or retrieving records. A receipt digest pins the supported alert. The [investigation service](../../src/fincrime/cases/investigation.py) checks edges against the independent ledger, loads the selected identity at cutoff and persists an evidence digest and snapshot in one transaction. SQLite uses BEGIN IMMEDIATE and PostgreSQL locks the case row. The [allocation model](../../src/fincrime/cases/attribution.py) operates only at the hub. Downstream edges remain context. [Evaluation labels](../../research/ledger_truth.py) are outside the application package. This single-case configuration requires separate storage and does not provide general multi-tenant access control.

## Research, replay and release evidence

- [Training](../../src/fincrime/training) exposes logistic regression, LightGBM, the promotion decision and the ordered training run. Preserve run artifacts and dataset provenance with the experiment.
- [Evaluation](../../src/fincrime/evaluation) separates account detection from tracing. Unknown edges stay distinct from confirmed benign edges. The [AMLSim sample](../../data/manifests/amlsim-20k-fanin200.json) lacks independent edge-level truth.
- [Streaming](../../src/fincrime/streaming) covers event validation, replay, quarantine and online graph state. [Compose](../../infra/docker-compose.yml) provides Kafka and Redis for local experiments. Starting those services alone does not connect a live consumer to the case store.
- [Monitoring](../../src/fincrime/monitoring) and [release checks](../runbooks/local-release.md) cover drift, API metrics, JUnit receipts and hashed release inventories.

## Historical designs

The [original diagrams](diagrams/) and [earlier implementation views](archify/) describe past designs and snapshots. Some show a browser client, experimental models or external tracking services that have since been removed. Use the [current startup instructions](../../README.md), [dependency manifest](../../pyproject.toml) and [migrations](../../migrations/) for deployment work.

| Original design | Diagram | Editable source |
|---|---|---|
| System architecture | [SVG](diagrams/01-system-architecture.svg) | [Mermaid](diagrams/01-system-architecture.mmd) |
| Investigation sequence | [SVG](diagrams/02-sequence-flows.svg) | [Mermaid](diagrams/02-sequence-flows.mmd) |
| Logical data model | [SVG](diagrams/03-logical-erd.svg) | [Mermaid](diagrams/03-logical-erd.mmd) |
| Module dependencies | [SVG](diagrams/04-module-dependencies.svg) | [Mermaid](diagrams/04-module-dependencies.mmd) |
| State and business flow | [SVG](diagrams/05-state-business-flow.svg) | [Mermaid](diagrams/05-state-business-flow.mmd) |
