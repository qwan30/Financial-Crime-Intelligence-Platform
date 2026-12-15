from __future__ import annotations

import argparse
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, event, select, text
from sqlalchemy.engine import Engine, make_url

from fincrime.agent.tools import TraceEdge, TraceNode
from fincrime.cases.models import CaseSnapshot
from fincrime.cases.service import CaseConflict
from fincrime.evidence.models import (
    EvidenceCategory,
    EvidenceItem,
    EvidencePolarity,
    canonical_json_bytes,
    compute_sha256_hex,
)
from fincrime.storage.postgres import (
    case_snapshots,
    cases,
    metadata,
    put_case,
    put_evidence,
    put_graph_edge,
    put_graph_node,
)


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


def import_canvas_case(path: Path, database_url: str) -> str:
    content = json.loads(path.read_text(encoding="utf-8"))

    case_id: str = content["caseId"]
    seed_entity: str = content["seedEntity"]
    created_at = datetime.fromisoformat(content["createdAt"])

    nodes = [
        TraceNode(
            node_id=nd["nodeId"],
            entity_type=nd["entityType"],
            risk_score=nd.get("riskScore"),
            is_seed=nd.get("isSeed", False),
            is_context=nd.get("isContext", False),
            account_holder_name=nd.get("accountHolderName"),
            bank_short_name=nd.get("bankShortName"),
            account_last4=nd.get("accountLast4"),
            badge=nd.get("badge"),
        )
        for nd in content["nodes"]
    ]

    edges = [
        TraceEdge(
            edge_id=ed["edgeId"],
            source=ed["source"],
            target=ed["target"],
            flow_amount=float(ed["flowAmount"]),
            relationship_type=ed["relationshipType"],
            identity_confidence=float(ed["identityConfidence"]),
            currency=ed.get("currency"),
            timestamp=datetime.fromisoformat(ed["timestamp"]) if ed.get("timestamp") else None,
        )
        for ed in content["edges"]
    ]

    evidence_items_list: list[EvidenceItem] = []
    ev_ids: list[str] = []
    for ev in content.get("evidence", []):
        ts = datetime.fromisoformat(ev["snapshotTime"])
        category = EvidenceCategory(ev["category"])
        polarity = EvidencePolarity(ev["polarity"])
        confidence_val = float(ev["confidence"]) if ev.get("confidence") is not None else None
        raw_ev: dict[str, Any] = {
            "evidence_id": ev["evidenceId"],
            "category": category,
            "source_reference": ev["sourceReference"],
            "polarity": polarity,
            "snapshot_time": ts,
            "generation_method_version": ev["generationMethodVersion"],
            "confidence": confidence_val,
            "payload_summary": ev["payloadSummary"],
        }
        item = EvidenceItem(
            evidence_id=ev["evidenceId"],
            category=category,
            source_reference=ev["sourceReference"],
            polarity=polarity,
            snapshot_time=ts,
            generation_method_version=ev["generationMethodVersion"],
            confidence=confidence_val,
            payload_summary=ev["payloadSummary"],
            integrity_hash=compute_sha256_hex(raw_ev),
        )
        evidence_items_list.append(item)
        ev_ids.append(item.evidence_id)

    trace_edge_ids = tuple(sorted(e.edge_id for e in edges))
    snapshot = CaseSnapshot.create_new(
        case_id=case_id,
        seed_entity=seed_entity,
        evidence_ids=tuple(sorted(ev_ids)),
        trace_edge_ids=trace_edge_ids,
        created_at=created_at,
    )
    snapshot_bytes = canonical_json_bytes(snapshot.model_dump(mode="python", by_alias=False))

    engine = _prepare_storage_engine(database_url)
    try:
        with engine.begin() as conn:
            check_stmt = select(case_snapshots).where(
                case_snapshots.c.case_id == case_id,
                case_snapshots.c.snapshot_hash == snapshot.snapshot_hash,
            )
            existing_snap = conn.execute(check_stmt).first()
            if existing_snap is not None:
                if bytes(existing_snap.canonical_bytes) == snapshot_bytes:
                    return snapshot.snapshot_hash
                raise CaseConflict(
                    f"Snapshot '{snapshot.snapshot_hash}' already exists with differing canonical bytes"
                )

            for node in nodes:
                put_graph_node(conn, node)

            for edge in edges:
                put_graph_edge(conn, edge)

            for ev_item in evidence_items_list:
                put_evidence(conn, ev_item)

            case_row = conn.execute(select(cases).where(cases.c.case_id == case_id)).first()
            if case_row is None:
                put_case(conn, snapshot)
            else:
                conn.execute(
                    case_snapshots.insert().values(
                        case_id=case_id,
                        snapshot_hash=snapshot.snapshot_hash,
                        payload=snapshot.model_dump(mode="json"),
                        canonical_bytes=snapshot_bytes,
                    )
                )

        return snapshot.snapshot_hash
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Import forensic canvas fixture into storage")
    parser.add_argument("--path", type=str, required=True, help="Path to fixture JSON")
    args = parser.parse_args()

    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        raise ValueError("DATABASE_URL environment variable is required")

    h = import_canvas_case(Path(args.path), db_url)
    print(f"Imported case successfully with snapshot hash: {h}")


if __name__ == "__main__":
    main()
