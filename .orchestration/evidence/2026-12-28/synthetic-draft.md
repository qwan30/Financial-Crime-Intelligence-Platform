# DRAFT · Human review required · SAR / STR Forensic Dossier: `source:demo:fan-in-07:v1`

## Executive Metadata

| Field | Value |
| :--- | :--- |
| **Case ID** | `source:demo:fan-in-07:v1` |
| **Subject / Seed Entity** | `source:demo:fan-in-07:v1:hub` |
| **Case Created (UTC)** | `2026-05-01T03:05:00Z` |
| **Dossier Generated (UTC)** | `2026-12-27T19:58:50Z` |
| **Snapshot SHA-256** | `bec70ce001965d266dd786015c29e124c15ec6137df3e8f5d1f731e3393215da` |
| **Latest Analyst Disposition** | `ESCALATE` |
| **Review of current snapshot** | `ACCEPTED` |
| **Pinned Edges** | `0` |
| **Total Pinned Flow** | `0` |
| **Evidence Count (Supporting / Mitigating)** | `0` / `0` |

## 1. Pinned Transactions

_No transaction edges have been pinned for this case snapshot._

## 2. Supporting Forensic Evidence

_No supporting evidence items recorded on this snapshot._

## 3. Mitigating & Countervailing Evidence

_No mitigating evidence items recorded on this snapshot._

### Conditional attribution at the alerted account
- Current revision 2 · bounded · [5,000,000, 10,000,000] VND
  - ev:investigation:377f71835004cd8a4aedf9860f9db735d31464661da3a1159f49f57d3412612f · source:demo:fan-in-07:v1:ledger:v1 · 2026-05-01T03:05:00Z · conditional-vnd-v1
  - Previous snapshot 0240b328ff5b06a2afe56ed3440d27e16b3f1ed0f4edd69e936ba9dd91f37e9e · analyst maker
  - hub → entity-hub (candidate), reasons account_id, sources registry, conflicts none recorded. No automatic merge.
  - Opening funds 45000000 VND. Postings t1, t2, t3, t5. Debits in scope t3.
  - Bounds constrain the total across all branches. Branch maxima cannot be added. No inference of unlawful origin. Complete VND ledger. No credit or intervening entries. All inflows posted before debits. Verified available opening funds.
  - Next evidence · Obtain settlement references to verify individual allocations.
  - t1 · A → hub · 7,000,000 VND · posted · available 2026-05-01T02:01:00Z
  - t2 · B → hub · 3,000,000 VND · posted · available 2026-05-01T02:16:00Z
  - t3 · hub → C · 50,000,000 VND · posted · available 2026-05-01T02:21:00Z
  - t5 · C → E · 20,000,000 VND · posted · available 2026-05-01T02:41:00Z
- Historical revision 1 · conditional · [0, 10,000,000] VND
  - ev:investigation:63d0df14d11a5789f190fe8004f63206f5fcde891da3ec1f57e50ba9ba6cffb9 · source:demo:fan-in-07:v1:ledger:v1 · 2026-05-01T03:05:00Z · conditional-vnd-v1
  - Previous snapshot ee3fabf3b007035c2d259edd83a69153f4b49186e317644142878d8e5d7a5cf4 · analyst maker
  - hub → entity-hub (candidate), reasons account_id, sources registry, conflicts none recorded. No automatic merge.
  - Opening funds unknown VND. Postings t1, t2, t3, t5. Debits in scope t3.
  - Opening funds unknown. Only a conditional envelope is possible. Bounds constrain the total across all branches. Branch maxima cannot be added. No inference of unlawful origin. Complete VND ledger. No credit or intervening entries. All inflows posted before debits. Opening funds sufficient to reconcile debits.
  - Next evidence · Obtain opening balance to constrain alternative funding and the lower bound.
  - t1 · A → hub · 7,000,000 VND · posted · available 2026-05-01T02:01:00Z
  - t2 · B → hub · 3,000,000 VND · posted · available 2026-05-01T02:16:00Z
  - t3 · hub → C · 50,000,000 VND · posted · available 2026-05-01T02:21:00Z
  - t5 · C → E · 20,000,000 VND · posted · available 2026-05-01T02:41:00Z

### Auxiliary & Analyst Action Records

- **`ev:source:6377023524add2bf87bf5ded6b0a1c72775b0ca99ec1759c3801bfadce7fdf1b`** (`TRACE` | `UNKNOWN` | Source: `source:demo:fan-in-07:v1` | Confidence: `N/A`)
  - Snapshot UTC: `2026-05-01T03:05:00Z`
  - Integrity SHA-256: `7eace8de52d26a6077f254c679ac256d960426a4d2d66be85a792fed8d914c3e`
  - Summary: synthetic-vnd alert source:demo:fan-in-07:v1, account=hub, rule=FAN_IN, detected=2026-05-01T03:00:00.000000Z, cutoff=2026-05-01T03:05:00.000000Z, due=2026-05-02T03:00:00.000000Z, previous=NONE, initial_review=PENDING, missing=KYC,opening_balance, eligible=3, excluded_late=1, trace=EXHAUSTED_WITHIN_LIMITS, stop_reasons=NONE, same_timestamp_order_unknown=False, trace_sha256=dff19283981b3b751771fd6162b642597c8efa1d44d41c392f57aeee42917d25. Candidate paths do not establish attribution of funds.

## 4. AI Copilot Hypothesis Assessment

- **Status**: `AI_UNAVAILABLE`
- **Model**: `LLM_OFF`
- **Summary**: AI provider disabled (LLM_OFF mode)

## 5. Analyst Adjudication & Audit Log

- **`fb-71f5d4b1824a9128dc0a358ac49194f7a9d4bae7f0e91665ea9ce232eb09e239`** | `2026-12-27T19:58:50Z` | Analyst: `checker` | Disposition: `ESCALATE` | Status: `ACCEPTED`
  - Bound Snapshot SHA-256: `bec70ce001965d266dd786015c29e124c15ec6137df3e8f5d1f731e3393215da`
  - Rationale: Review settlement references
- **`fb-4bfc2d3c6f6fae55c438ed71ca9241e401833dc3b7b7d20f34ad8fcd2ffe69d6`** | `2026-12-27T19:58:50Z` | Analyst: `maker` | Disposition: `ESCALATE` | Status: `PENDING`
  - Bound Snapshot SHA-256: `bec70ce001965d266dd786015c29e124c15ec6137df3e8f5d1f731e3393215da`
  - Rationale: Review settlement references

---
_Cryptographic Snapshot Attestation: `bec70ce001965d266dd786015c29e124c15ec6137df3e8f5d1f731e3393215da`_
