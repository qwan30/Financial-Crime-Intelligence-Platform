# Backend architecture

The application exposes a Python CLI and a FastAPI service. The workbench is an API response that clients can render. The graph and evidence services run on the server.

```mermaid
flowchart LR
    A[AMLSim archive] --> B[Cutoff and account scoring]
    B --> C[Trace candidates and evidence]
    C --> D[(SQLite or PostgreSQL)]
    D <--> E[Case API]
    F[Analyst client] <--> E
    E --> G[Markdown SAR draft]
    E -. optional .-> H[Guarded DeepSeek provider]
    I[Point-in-time features] --> J[Logistic regression or LightGBM]
    J --> K[Evaluation and run artifacts]
    L[Transaction events] --> M[Replay and online graph state]
    M --> N[Parity and drift checks]
```

## From alert to analyst decision

1. [The CLI](../../src/fincrime/cli.py) accepts an AMLSim archive. [The alert bridge](../../src/fincrime/cases/alert_bridge.py) filters by tick, caps rows, scores accounts heuristically and selects up to `top_k` seeds. A seed score helps prioritize review. The command does not load trained model weights.
2. [Trace candidates](../../src/fincrime/tracing/candidates.py) provide bounded transaction paths. The bridge persists graph records, evidence and case snapshots. The standalone `trace-import-amlsim` and `trace` commands remain available for tracing experiments.
3. [The Case API](../../apps/case_api/main.py) reads the same store using `DATABASE_URL`. PostgreSQL uses Alembic migrations. SQLite supports standalone use. The in-memory fallback cannot persist pins. Clients send the current snapshot hash with `If-Match` when pinning evidence.
4. Analysts inspect the workbench, expand neighborhoods, submit feedback and retrieve a [Markdown SAR draft](../../apps/case_api/sar.py). The optional [DeepSeek provider](../../src/fincrime/agent/deepseek.py) checks budgets, evidence citations and numerical grounding. A hypothesis cannot adjudicate a case. The export requires human review and performs no filing.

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
