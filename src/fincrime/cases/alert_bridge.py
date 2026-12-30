from __future__ import annotations

import hashlib
import math
import re
import tarfile
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import polars as pl
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.engine import Engine, make_url

from fincrime.agent.tools import TraceEdge, TraceNode, TypologyTag
from fincrime.cases.models import CaseSnapshot
from fincrime.cases.service import CaseConflict
from fincrime.data.adapters import AMLSimSampleAdapter
from fincrime.data.artifacts import write_public_artifact
from fincrime.data.provenance import sha256_file
from fincrime.evidence.models import (
    EvidenceCategory,
    EvidenceItem,
    EvidencePolarity,
    canonical_json_bytes,
    compute_sha256_hex,
)
from fincrime.features.point_in_time import AccountFeatures, account_features
from fincrime.graph.build import build_graph
from fincrime.graph.events import TransactionEvent
from fincrime.storage.postgres import (
    case_snapshots,
    metadata,
    put_case,
    put_evidence,
    put_graph_edge,
    put_graph_node,
)
from fincrime.tracing.candidates import generate_candidates
from fincrime.tracing.models import AccountSeed, TraceExport, TraceRequest, format_iso_datetime
from fincrime.tracing.snapshots import TraceSnapshot, load_trace_snapshot

_SYNTH_BANKS: tuple[str, ...] = (
    "SYNTH-BANK-ALPHA",
    "SYNTH-BANK-BETA",
    "SYNTH-BANK-GAMMA",
    "SYNTH-BANK-DELTA",
)
_SAFE_ID_RE = re.compile(r"[^a-zA-Z0-9_\-:]")


class AlertCaseSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    case_id: str = Field(min_length=1)
    seed_entity: str = Field(min_length=1)
    risk_score: float = Field(ge=0.05, le=0.99)
    snapshot_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    node_count: int = Field(ge=1)
    trace_edge_count: int = Field(ge=0)
    evidence_count: int = Field(ge=1)
    total_flow_amount: float = Field(ge=0.0)
    cutoff: datetime


def _enable_sqlite_fks(dbapi_conn: Any, _conn_record: Any) -> None:
    cursor = dbapi_conn.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def _prepare_storage_engine(database_url: str) -> Engine:
    url = make_url(database_url)
    db_name = url.database
    if (
        url.get_backend_name() == "sqlite"
        and db_name is not None
        and db_name not in ("", ":memory:")
    ):
        Path(db_name).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(database_url)
    if engine.dialect.name == "sqlite":
        event.listen(engine, "connect", _enable_sqlite_fks)
        metadata.create_all(engine)
        with engine.connect() as conn:
            conn.execute(text("PRAGMA foreign_keys=ON"))
    return engine


def _sanitize_id_segment(raw: str) -> str:
    cleaned = _SAFE_ID_RE.sub("_", raw.strip())
    return cleaned or "unknown"


def _derive_last4(account_id: str) -> str:
    if account_id.isdigit():
        return account_id[-4:].zfill(4)
    digits = "".join(ch for ch in account_id if ch.isdigit())
    if len(digits) >= 4:
        return digits[-4:]
    digest = hashlib.sha256(account_id.encode("utf-8")).hexdigest()
    return f"{int(digest[:8], 16) % 10000:04d}"


def _derive_synth_bank(account_id: str) -> str:
    digest = hashlib.sha256(account_id.encode("utf-8")).digest()
    return _SYNTH_BANKS[digest[0] % len(_SYNTH_BANKS)]


_REFERENCE_LOG_VOLUME = math.log1p(1_000_000.0)
_REFERENCE_LOG_DEGREE = math.log1p(100.0)


def heuristic_score(
    volume: float,
    degree: float,
    pass_through_ratio: float,
    *,
    incoming_amount: float | None = None,
    outgoing_amount: float | None = None,
) -> float:
    """Compute a cohort-independent heuristic ranking score."""
    if not all(math.isfinite(value) for value in (volume, degree, pass_through_ratio)):
        raise ValueError("heuristic inputs must be finite")
    if volume < 0 or degree < 0:
        raise ValueError("heuristic volume and degree must be non-negative")
    vol_norm = min(1.0, math.log1p(volume) / _REFERENCE_LOG_VOLUME)
    deg_norm = min(1.0, math.log1p(max(degree - 1.0, 0.0)) / _REFERENCE_LOG_DEGREE)
    flow_balance = max(0.0, min(1.0, pass_through_ratio))
    if (
        incoming_amount is not None
        and outgoing_amount is not None
        and incoming_amount > 0.0
        and outgoing_amount > 0.0
    ):
        sym_balance = min(incoming_amount, outgoing_amount) / max(
            incoming_amount, outgoing_amount
        )
        flow_balance = 0.5 * flow_balance + 0.5 * sym_balance
    raw_score = 0.40 * vol_norm + 0.40 * deg_norm + 0.20 * flow_balance
    return round(min(0.99, max(0.05, 0.05 + 0.94 * raw_score)), 4)


def _compute_heuristic_risk_scores(
    features_by_account: dict[str, AccountFeatures],
) -> dict[str, float]:
    if not features_by_account:
        return {}
    scores: dict[str, float] = {}
    for account_id, feat in features_by_account.items():
        scores[account_id] = heuristic_score(
            feat.incoming_amount + feat.outgoing_amount,
            feat.in_degree + feat.out_degree,
            feat.pass_through_ratio,
            incoming_amount=feat.incoming_amount,
            outgoing_amount=feat.outgoing_amount,
        )
    return scores


def _classify_node_badge(
    feat: AccountFeatures,
    risk_score: float,
    *,
    is_seed: bool,
) -> tuple[TypologyTag, bool]:
    if is_seed:
        return "SEED_HUB", False
    if risk_score < 0.28:
        return "BENIGN", True
    if feat.in_degree >= 1 and feat.out_degree == 0:
        return "CASHOUT", False
    if feat.in_degree >= 1 and feat.out_degree >= 1 and feat.pass_through_ratio >= 0.60:
        return "LAYERING", False
    return "SMURFING", False


def _build_trace_node(
    account_id: str,
    feat: AccountFeatures,
    risk_score: float,
    *,
    is_seed: bool,
) -> TraceNode:
    last4 = _derive_last4(account_id)
    badge, is_context = _classify_node_badge(feat, risk_score, is_seed=is_seed)
    holder_label = f"SYNTH-{last4} [{account_id[:160]}]"
    return TraceNode(
        node_id=account_id,
        entity_type="ACCOUNT",
        risk_score=risk_score,
        is_seed=is_seed,
        is_context=is_context,
        account_holder_name=holder_label,
        bank_short_name=_derive_synth_bank(account_id),
        account_last4=last4,
        badge=badge,
    )


def _make_evidence_item(
    *,
    evidence_id: str,
    category: EvidenceCategory,
    source_reference: str,
    polarity: EvidencePolarity,
    snapshot_time: datetime,
    generation_method_version: str,
    confidence: float | None,
    payload_summary: str,
) -> EvidenceItem:
    raw: dict[str, Any] = {
        "evidence_id": evidence_id,
        "category": category,
        "source_reference": source_reference,
        "polarity": polarity,
        "snapshot_time": snapshot_time,
        "generation_method_version": generation_method_version,
        "confidence": confidence,
        "payload_summary": payload_summary,
    }
    return EvidenceItem(
        evidence_id=evidence_id,
        category=category,
        source_reference=source_reference,
        polarity=polarity,
        snapshot_time=snapshot_time,
        generation_method_version=generation_method_version,
        confidence=confidence,
        payload_summary=payload_summary,
        integrity_hash=compute_sha256_hex(raw),
    )


def build_event_snapshot(
    eligible_events: Sequence[TransactionEvent], source_id: str, cutoff_utc: datetime
) -> TraceSnapshot:
    parent_raw_sha256 = compute_sha256_hex(
        {
            "cutoff": format_iso_datetime(cutoff_utc),
            "transactions": [
                (
                    ev.edge_id,
                    ev.source_id,
                    ev.target_id,
                    ev.amount,
                    format_iso_datetime(ev.event_time),
                )
                for ev in eligible_events
            ],
            "source_id": source_id,
        }
    )

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_root = Path(tmp_dir)
        parquet_path = tmp_root / "bridge_canonical.parquet"
        lineage_path = parquet_path.with_suffix(".manifest.json")

        canonical_frame = pl.DataFrame(
            {
                "edge_id": pl.Series([ev.edge_id for ev in eligible_events], dtype=pl.String),
                "source_id": pl.Series([ev.source_id for ev in eligible_events], dtype=pl.String),
                "target_id": pl.Series([ev.target_id for ev in eligible_events], dtype=pl.String),
                "amount": pl.Series([float(ev.amount) for ev in eligible_events], dtype=pl.Float64),
                "event_time": pl.Series(
                    [ev.event_time.astimezone(UTC) for ev in eligible_events],
                    dtype=pl.Datetime("us", "UTC"),
                ),
            }
        )
        lineage = write_public_artifact(
            frame=canonical_frame,
            output_path=parquet_path,
            source_id=source_id,
            parent_raw_sha256=parent_raw_sha256,
            adapter_name="AlertBridgeEventAdapter",
            adapter_version="1.0",
            conversion_parameters=(("time_basis", "EVENT_TIME"),),
        )
        lineage_path.write_text(lineage.model_dump_json(indent=2), encoding="utf-8")

        return load_trace_snapshot(
            artifact_path=parquet_path,
            lineage_path=lineage_path,
            cutoff=cutoff_utc,
        )


def bridge_events_to_cases(
    events: Sequence[TransactionEvent],
    *,
    database_url: str,
    source_id: str = "amlsim",
    cutoff: datetime | None = None,
    top_k: int = 5,
    max_hops: int = 3,
    max_edges: int = 40,
) -> tuple[AlertCaseSummary, ...]:
    if top_k < 1:
        raise ValueError(f"top_k must be >= 1, got {top_k}")
    if not (1 <= max_hops <= 4):
        raise ValueError(f"max_hops must be in 1..4, got {max_hops}")
    if not (1 <= max_edges <= 100):
        raise ValueError(f"max_edges must be in 1..100, got {max_edges}")
    if cutoff is not None and (cutoff.tzinfo is None or cutoff.utcoffset() is None):
        raise ValueError("cutoff must be timezone-aware when provided")

    engine = _prepare_storage_engine(database_url)
    try:
        if not events:
            return ()

        cutoff_utc = (
            cutoff.astimezone(UTC)
            if cutoff is not None
            else max(ev.event_time.astimezone(UTC) for ev in events)
        )
        eligible_events = sorted(
            (ev for ev in events if ev.event_time.astimezone(UTC) <= cutoff_utc),
            key=lambda item: (item.event_time.astimezone(UTC), item.edge_id),
        )
        if not eligible_events:
            return ()

        graph = build_graph(eligible_events, cutoff_utc)
        active_accounts = sorted(str(node_id) for node_id in graph.nodes())
        if not active_accounts:
            return ()

        features_by_account = {
            acc_id: account_features(graph, acc_id) for acc_id in active_accounts
        }
        scores_by_account = _compute_heuristic_risk_scores(features_by_account)
        ranked_accounts = sorted(
            active_accounts,
            key=lambda acc_id: (-scores_by_account[acc_id], acc_id),
        )
        selected_seeds = ranked_accounts[:top_k]
        top_seeds_set = set(selected_seeds)

        currency: Literal["VND", "USD"] = "VND" if "vnd" in source_id.lower() else "USD"
        relationship_type = "NAPAS_247" if currency == "VND" else "WIRE_TRANSFER"

        window_start = min(ev.event_time.astimezone(UTC) for ev in eligible_events)
        trace_snapshot = build_event_snapshot(eligible_events, source_id, cutoff_utc)

        nodes_to_persist: dict[str, TraceNode] = {}
        edges_to_persist: dict[str, TraceEdge] = {}
        evidence_to_persist: list[EvidenceItem] = []
        cases_to_persist: list[CaseSnapshot] = []
        summaries: list[AlertCaseSummary] = []

        safe_source = _sanitize_id_segment(source_id)
        cutoff_iso = format_iso_datetime(cutoff_utc)

        for seed_id in selected_seeds:
            trace_req = TraceRequest(
                seed=AccountSeed(account_id=seed_id),
                direction="both",
                window_start=window_start,
                window_end=cutoff_utc,
                max_hops=max_hops,
                max_edges=max_edges,
            )
            trace_res = generate_candidates(trace_snapshot, trace_req)

            case_node_ids: set[str] = {seed_id}
            case_flow_total = 0.0
            for tx in trace_res.transactions:
                case_node_ids.add(tx.source_id)
                case_node_ids.add(tx.target_id)
                flow_val = (
                    float(round(tx.amount)) if currency == "VND" else round(float(tx.amount), 2)
                )
                case_flow_total += flow_val
                if tx.edge_id not in edges_to_persist:
                    edges_to_persist[tx.edge_id] = TraceEdge(
                        edge_id=tx.edge_id,
                        source=tx.source_id,
                        target=tx.target_id,
                        flow_amount=flow_val,
                        relationship_type=relationship_type,
                        identity_confidence=0.95,
                        currency=currency,
                        timestamp=tx.event_time.astimezone(UTC),
                    )

            for nid in sorted(case_node_ids):
                if nid not in nodes_to_persist:
                    feat = features_by_account[nid]
                    score = scores_by_account[nid]
                    nodes_to_persist[nid] = _build_trace_node(
                        nid,
                        feat,
                        score,
                        is_seed=(nid in top_seeds_set),
                    )

            seed_feat = features_by_account[seed_id]
            seed_score = scores_by_account[seed_id]
            safe_seed = _sanitize_id_segment(seed_id)
            excluded_reverse = trace_res.excluded_transition_counts.get(
                "TEMPORAL_ORDER_VIOLATION", 0
            )
            counterparties = set(graph.predecessors(seed_id)) | set(graph.successors(seed_id))
            counterparties.discard(seed_id)
            trace_export = TraceExport.create(trace_snapshot.descriptor, trace_req, trace_res)
            same_time = any(
                "SAME_TIMESTAMP_ORDER_UNKNOWN" in step.reason_codes
                for path in trace_res.paths
                for step in path.steps
            )
            time_warning = " SAME_TIMESTAMP_ORDER_UNKNOWN." if same_time else ""

            ev_derived = _make_evidence_item(
                evidence_id=f"ev:{safe_source}:{safe_seed}:derived",
                category=EvidenceCategory.DERIVED,
                source_reference=f"account:{seed_id}",
                polarity=EvidencePolarity.SUPPORTING,
                snapshot_time=cutoff_utc,
                generation_method_version="alert-bridge-pit-v1",
                confidence=seed_score,
                payload_summary=(
                    f"Point-in-time profile for account {seed_id}: "
                    f"in_degree={seed_feat.in_degree}, out_degree={seed_feat.out_degree}, "
                    f"incoming_amount={seed_feat.incoming_amount:.2f} {currency}, "
                    f"outgoing_amount={seed_feat.outgoing_amount:.2f} {currency}, "
                    f"pass_through_ratio={seed_feat.pass_through_ratio:.4f}, "
                    f"triage_score={seed_score:.4f}."
                ),
            )
            ev_trace = _make_evidence_item(
                evidence_id=f"ev:{safe_source}:{safe_seed}:trace:{trace_export.result_sha256}",
                category=EvidenceCategory.TRACE,
                source_reference=f"tracelab:{trace_snapshot.descriptor.snapshot_id[:16]}:{seed_id}",
                polarity=EvidencePolarity.SUPPORTING,
                snapshot_time=cutoff_utc,
                generation_method_version=f"tracelab-{trace_export.algorithm_version}",
                confidence=0.95,
                payload_summary=(
                    f"TraceLab temporal candidates for account {seed_id}: "
                    f"status={trace_res.status}, "
                    f"stop_reasons={','.join(trace_res.stop_reasons) or 'NONE'}, "
                    f"admitted_edges={len(trace_res.edge_ids)}, "
                    f"candidate_prefixes={len(trace_res.paths)}, "
                    f"excluded_reverse_time={excluded_reverse}, "
                    f"total_flow={case_flow_total:.2f} {currency}.{time_warning} "
                    "These candidates are not proof of funds attribution."
                ),
            )
            ev_context = _make_evidence_item(
                evidence_id=f"ev:{safe_source}:{safe_seed}:context",
                category=EvidenceCategory.OBSERVED,
                source_reference=f"context:{source_id}:{seed_id}",
                polarity=EvidencePolarity.UNKNOWN,
                snapshot_time=cutoff_utc,
                generation_method_version="alert-bridge-context-v2",
                confidence=None,
                payload_summary=(
                    f"Counterparty and temporal boundary context for account {seed_id} "
                    f"({len(counterparties)} direct counterparties in the input up to {cutoff_iso}): "
                    f"synthetic dataset ({source_id}) with unverified KYC status; "
                    "temporal candidate flow requires human corroboration before SAR filing."
                ),
            )

            case_ev_items = (ev_derived, ev_trace, ev_context)
            evidence_to_persist.extend(case_ev_items)

            case_id = f"alert:{safe_source}:{safe_seed}"
            case_snap = CaseSnapshot.create_new(
                case_id=case_id,
                seed_entity=seed_id,
                evidence_ids=tuple(sorted(it.evidence_id for it in case_ev_items)),
                trace_edge_ids=trace_res.edge_ids,
                created_at=cutoff_utc,
            )
            cases_to_persist.append(case_snap)
            summaries.append(
                AlertCaseSummary(
                    case_id=case_id,
                    seed_entity=seed_id,
                    risk_score=seed_score,
                    snapshot_hash=case_snap.snapshot_hash,
                    node_count=len(case_node_ids),
                    trace_edge_count=len(trace_res.edge_ids),
                    evidence_count=len(case_ev_items),
                    total_flow_amount=round(case_flow_total, 2),
                    cutoff=cutoff_utc,
                )
            )

        with engine.begin() as conn:
            for node_id in sorted(nodes_to_persist):
                put_graph_node(conn, nodes_to_persist[node_id])

            for edge_id in sorted(edges_to_persist):
                put_graph_edge(conn, edges_to_persist[edge_id])

            for ev_item in evidence_to_persist:
                put_evidence(conn, ev_item)

            for case_snap in cases_to_persist:
                snap_bytes = canonical_json_bytes(
                    case_snap.model_dump(mode="python", by_alias=False)
                )
                existing_snap = conn.execute(
                    select(case_snapshots).where(
                        case_snapshots.c.case_id == case_snap.case_id,
                        case_snapshots.c.snapshot_hash == case_snap.snapshot_hash,
                    )
                ).first()
                if existing_snap is not None:
                    if bytes(existing_snap.canonical_bytes) == snap_bytes:
                        continue
                    raise CaseConflict(
                        f"Snapshot '{case_snap.snapshot_hash}' already exists with differing canonical bytes"
                    )
                put_case(conn, case_snap)

        return tuple(summaries)
    finally:
        engine.dispose()


def _extract_amlsim_csv_frame(archive_path: Path) -> pl.DataFrame:
    with tarfile.open(archive_path, "r:*") as tar:
        csv_members: list[tarfile.TarInfo] = []
        for member in tar.getmembers():
            member_path = Path(member.name)
            if member_path.is_absolute() or ".." in member_path.parts:
                raise ValueError(f"Unsafe tar member path rejected: {member.name!r}")
            if member_path.name == "transactions.csv":
                if not member.isreg() or member.issym() or member.islnk():
                    raise ValueError(
                        f"Non-regular transactions.csv tar member rejected: {member.name!r}"
                    )
                csv_members.append(member)

        if len(csv_members) != 1:
            raise ValueError(
                f"Expected exactly 1 regular transactions.csv member in {archive_path}, found {len(csv_members)}"
            )

        extracted = tar.extractfile(csv_members[0])
        if extracted is None:
            raise ValueError(f"Unable to read transactions.csv from {archive_path}")
        return pl.read_csv(extracted)


def seed_cases_from_amlsim_archive(
    archive_path: Path,
    *,
    database_url: str,
    source_id: str = "amlsim-20k-fanin200",
    expected_sha256: str | None = None,
    cutoff_tick: int = 100,
    max_rows: int = 15000,
    top_k: int = 5,
) -> tuple[AlertCaseSummary, ...]:
    if cutoff_tick < 0:
        raise ValueError(f"cutoff_tick must be >= 0, got {cutoff_tick}")
    if max_rows < 1:
        raise ValueError(f"max_rows must be >= 1, got {max_rows}")
    if top_k < 1:
        raise ValueError(f"top_k must be >= 1, got {top_k}")
    if not archive_path.is_file():
        raise FileNotFoundError(f"AMLSim archive not found: {archive_path}")

    actual_sha256 = sha256_file(archive_path)
    if expected_sha256 is not None and actual_sha256 != expected_sha256:
        raise ValueError(
            f"AMLSim archive SHA-256 mismatch: expected {expected_sha256}, got {actual_sha256}"
        )

    raw_df = _extract_amlsim_csv_frame(archive_path)
    if "time" not in raw_df.columns:
        raise ValueError("AMLSim transactions.csv missing required 'time' column")

    sliced_df = raw_df.filter(pl.col("time") <= cutoff_tick).head(max_rows)
    observation_start = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)
    tick_duration = timedelta(hours=1)
    cutoff_dt = observation_start + cutoff_tick * tick_duration

    adapter = AMLSimSampleAdapter(
        observation_start=observation_start,
        tick_duration=tick_duration,
        edge_id_prefix="amlsim:",
    )
    canonical_df = adapter.transactions(sliced_df)

    events = [
        TransactionEvent(
            edge_id=str(edge_id),
            source_id=str(src_id),
            target_id=str(dst_id),
            amount=float(amount),
            event_time=ev_time,
        )
        for edge_id, src_id, dst_id, amount, ev_time in zip(
            canonical_df["edge_id"].to_list(),
            canonical_df["source_id"].to_list(),
            canonical_df["target_id"].to_list(),
            canonical_df["amount"].to_list(),
            canonical_df["event_time"].to_list(),
            strict=True,
        )
    ]

    return bridge_events_to_cases(
        events,
        database_url=database_url,
        source_id=source_id,
        cutoff=cutoff_dt,
        top_k=top_k,
    )
