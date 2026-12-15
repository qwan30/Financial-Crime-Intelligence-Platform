from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest

from fincrime.cases.models import (
    AdjudicationStatus,
    AnalystFeedbackEvent,
    CaseSnapshot,
    Disposition,
)
from fincrime.cases.service import (
    CaseConflict,
    CaseNotFound,
    CaseService,
    FeedbackConflict,
)
from fincrime.evidence.models import (
    EvidenceCategory,
    EvidenceItem,
    EvidencePolarity,
    compute_sha256_hex,
)
from fincrime.evidence.store import (
    EvidenceNotFound,
    EvidenceStore,
)


def create_sample_evidence(evidence_id: str) -> EvidenceItem:
    raw = {
        "evidence_id": evidence_id,
        "category": EvidenceCategory.OBSERVED,
        "source_reference": f"src-{evidence_id}",
        "polarity": EvidencePolarity.SUPPORTING,
        "snapshot_time": datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC),
        "generation_method_version": "v1.0.0",
        "confidence": 0.9,
        "payload_summary": "Sample evidence payload",
    }
    h = compute_sha256_hex(raw)
    return EvidenceItem(**raw, integrity_hash=h)


def create_sample_case(
    case_id: str = "case-001",
    seed_entity: str = "account:12345",
    evidence_ids: tuple[str, ...] = (),
    trace_edge_ids: tuple[str, ...] = (),
) -> CaseSnapshot:
    raw = {
        "case_id": case_id,
        "seed_entity": seed_entity,
        "evidence_ids": evidence_ids,
        "trace_edge_ids": trace_edge_ids,
        "created_at": datetime(2026, 3, 1, 14, 0, 0, tzinfo=UTC),
    }
    h = compute_sha256_hex(raw)
    return CaseSnapshot(**raw, snapshot_hash=h)


def create_sample_feedback(
    event_id: str = "fb-001",
    case_id: str = "case-001",
    reason: str = "Suspicious behavior confirmed.",
    snapshot_hash: str = "0" * 64,
) -> AnalystFeedbackEvent:
    return AnalystFeedbackEvent(
        event_id=event_id,
        analyst_id="analyst-1",
        case_id=case_id,
        disposition=Disposition.CONFIRMED_SUSPICIOUS,
        reason=reason,
        created_at=datetime(2026, 3, 2, 10, 0, 0, tzinfo=UTC),
        snapshot_hash=snapshot_hash,
        adjudication_status=AdjudicationStatus.PENDING,
    )


def test_case_service_create_and_get() -> None:
    store = EvidenceStore()
    store.put(create_sample_evidence("ev-001"))
    store.put(create_sample_evidence("ev-002"))

    service = CaseService(evidence_store=store)
    case = create_sample_case("case-100", evidence_ids=("ev-001", "ev-002"))

    created = service.create(case)
    assert created == case

    fetched = service.get("case-100")
    assert fetched == case


def test_case_service_create_missing_evidence_raises() -> None:
    store = EvidenceStore()
    service = CaseService(evidence_store=store)
    case = create_sample_case("case-missing-ev", evidence_ids=("ev-missing",))

    with pytest.raises(EvidenceNotFound, match="EvidenceItem 'ev-missing' not found"):
        service.create(case)


def test_case_service_create_idempotent() -> None:
    store = EvidenceStore()
    service = CaseService(evidence_store=store)
    case1 = create_sample_case("case-idem", seed_entity="account:111")
    case2 = create_sample_case("case-idem", seed_entity="account:111")

    res1 = service.create(case1)
    res2 = service.create(case2)
    assert res1 == res2
    assert service.get("case-idem") == case1


def test_case_service_create_conflict() -> None:
    store = EvidenceStore()
    service = CaseService(evidence_store=store)
    case1 = create_sample_case("case-conflict", seed_entity="account:AAA")
    case2 = create_sample_case("case-conflict", seed_entity="account:BBB")

    service.create(case1)
    with pytest.raises(CaseConflict, match="already exists with differing canonical bytes"):
        service.create(case2)


def test_case_service_get_not_found() -> None:
    store = EvidenceStore()
    service = CaseService(evidence_store=store)
    with pytest.raises(CaseNotFound, match="Case 'case-not-exists' not found"):
        service.get("case-not-exists")


def test_case_service_append_feedback_success() -> None:
    store = EvidenceStore()
    service = CaseService(evidence_store=store)
    case = service.create(create_sample_case("case-fb-1"))

    feedback = create_sample_feedback("fb-1", case_id="case-fb-1", snapshot_hash=case.snapshot_hash)
    appended = service.append_feedback(feedback)
    assert appended == feedback


def test_case_service_append_feedback_case_not_found() -> None:
    store = EvidenceStore()
    service = CaseService(evidence_store=store)
    feedback = create_sample_feedback("fb-orphan", case_id="case-nonexistent")

    with pytest.raises(CaseNotFound, match="Case 'case-nonexistent' not found"):
        service.append_feedback(feedback)


def test_case_service_append_feedback_idempotent() -> None:
    store = EvidenceStore()
    service = CaseService(evidence_store=store)
    case = service.create(create_sample_case("case-fb-idem"))

    fb1 = create_sample_feedback(
        "fb-2", case_id="case-fb-idem", reason="Same reason", snapshot_hash=case.snapshot_hash
    )
    fb2 = create_sample_feedback(
        "fb-2", case_id="case-fb-idem", reason="Same reason", snapshot_hash=case.snapshot_hash
    )

    res1 = service.append_feedback(fb1)
    res2 = service.append_feedback(fb2)
    assert res1 == res2


def test_case_service_append_feedback_conflict() -> None:
    store = EvidenceStore()
    service = CaseService(evidence_store=store)
    case = service.create(create_sample_case("case-fb-conflict"))

    fb1 = create_sample_feedback(
        "fb-3", case_id="case-fb-conflict", reason="Reason A", snapshot_hash=case.snapshot_hash
    )
    fb2 = create_sample_feedback(
        "fb-3", case_id="case-fb-conflict", reason="Reason B", snapshot_hash=case.snapshot_hash
    )

    service.append_feedback(fb1)
    with pytest.raises(FeedbackConflict, match="already exists with differing canonical bytes"):
        service.append_feedback(fb2)


def test_case_service_thread_safety() -> None:
    store = EvidenceStore()
    for i in range(50):
        store.put(create_sample_evidence(f"ev-th-{i}"))

    service = CaseService(evidence_store=store)

    def create_worker(idx: int) -> CaseSnapshot:
        case = create_sample_case(f"case-th-{idx}", evidence_ids=(f"ev-th-{idx}",))
        return service.create(case)

    with ThreadPoolExecutor(max_workers=8) as executor:
        cases = list(executor.map(create_worker, range(50)))

    assert len(cases) == 50

    def feedback_worker(idx: int) -> AnalystFeedbackEvent:
        fb = create_sample_feedback(
            f"fb-th-{idx}",
            case_id=f"case-th-{idx}",
            snapshot_hash=cases[idx].snapshot_hash,
        )
        return service.append_feedback(fb)

    with ThreadPoolExecutor(max_workers=8) as executor:
        feedbacks = list(executor.map(feedback_worker, range(50)))

    assert len(feedbacks) == 50


def test_in_memory_list_cases_sorting_and_pagination() -> None:
    service = CaseService(evidence_store=EvidenceStore())
    empty_items, empty_total = service.list_cases()
    assert empty_items == []
    assert empty_total == 0

    t1 = datetime(2026, 3, 1, 10, 0, 0, tzinfo=UTC)
    t2 = datetime(2026, 3, 2, 10, 0, 0, tzinfo=UTC)

    c_old = CaseSnapshot.create_new("case-c", "acc:1", created_at=t1)
    c_tie_b = CaseSnapshot.create_new("case-b", "acc:2", created_at=t2)
    c_tie_a = CaseSnapshot.create_new("case-a", "acc:3", created_at=t2)

    service.create(c_old)
    service.create(c_tie_b)
    service.create(c_tie_a)

    all_items, total = service.list_cases(limit=10, offset=0)
    assert total == 3
    assert [c.case_id for c in all_items] == ["case-a", "case-b", "case-c"]

    page, page_total = service.list_cases(limit=1, offset=1)
    assert page_total == 3
    assert [c.case_id for c in page] == ["case-b"]

    with pytest.raises(ValueError, match="limit"):
        service.list_cases(limit=0)
    with pytest.raises(ValueError, match="offset"):
        service.list_cases(offset=-1)


def test_in_memory_list_feedback_sorting_and_not_found() -> None:
    service = CaseService(evidence_store=EvidenceStore())
    with pytest.raises(CaseNotFound):
        service.list_feedback("missing-case")

    c1 = service.create(create_sample_case("case-f1"))
    c2 = service.create(create_sample_case("case-f2"))
    assert service.list_feedback("case-f1") == []

    t_early = datetime(2026, 3, 2, 9, 0, 0, tzinfo=UTC)
    t_late = datetime(2026, 3, 2, 11, 0, 0, tzinfo=UTC)

    fb_early = AnalystFeedbackEvent.create_new(
        event_id="fb-early",
        analyst_id="a1",
        case_id="case-f1",
        disposition=Disposition.ESCALATE,
        reason="Initial review",
        snapshot_hash=c1.snapshot_hash,
        created_at=t_early,
    )
    fb_late_b = AnalystFeedbackEvent.create_new(
        event_id="fb-late-b",
        analyst_id="a2",
        case_id="case-f1",
        disposition=Disposition.CONFIRMED_SUSPICIOUS,
        reason="Confirmed B",
        snapshot_hash=c1.snapshot_hash,
        created_at=t_late,
    )
    fb_late_a = AnalystFeedbackEvent.create_new(
        event_id="fb-late-a",
        analyst_id="a3",
        case_id="case-f1",
        disposition=Disposition.CONFIRMED_SUSPICIOUS,
        reason="Confirmed A",
        snapshot_hash=c1.snapshot_hash,
        created_at=t_late,
    )
    fb_other = AnalystFeedbackEvent.create_new(
        event_id="fb-other",
        analyst_id="a1",
        case_id="case-f2",
        disposition=Disposition.FALSE_POSITIVE,
        reason="Other case",
        snapshot_hash=c2.snapshot_hash,
        created_at=t_late,
    )

    service.append_feedback(fb_early)
    service.append_feedback(fb_late_b)
    service.append_feedback(fb_late_a)
    service.append_feedback(fb_other)

    f1_events = service.list_feedback("case-f1")
    assert [e.event_id for e in f1_events] == ["fb-late-a", "fb-late-b", "fb-early"]
    assert [e.event_id for e in service.list_feedback("case-f2")] == ["fb-other"]


def test_dual_dialect_sqlite_engine_list_and_ddl_parity(tmp_path: pytest.TempPathFactory) -> None:
    from pathlib import Path

    from sqlalchemy import insert
    from sqlalchemy.dialects import postgresql, sqlite
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.schema import CreateTable

    from fincrime.storage.postgres import (
        PostgresCaseRepository,
        PostgresEvidenceRepository,
        case_evidence,
        case_feedback,
        case_snapshots,
        cases,
        create_storage_engine,
        ensure_storage_schema,
        evidence_items,
        graph_edges,
        graph_nodes,
    )

    for tbl in (evidence_items, graph_nodes, graph_edges, cases, case_snapshots, case_feedback):
        pg_ddl = str(CreateTable(tbl).compile(dialect=postgresql.dialect()))
        sq_ddl = str(CreateTable(tbl).compile(dialect=sqlite.dialect()))
        assert "JSONB" in pg_ddl
        assert "JSON" in sq_ddl
        assert "JSONB" not in sq_ddl

    ce_pg_ddl = str(CreateTable(case_evidence).compile(dialect=postgresql.dialect()))
    assert "TIMESTAMP WITH TIME ZONE" in ce_pg_ddl

    db_file = Path(str(tmp_path)) / "dual_dialect.db"
    engine = create_storage_engine(f"sqlite:///{db_file}")
    try:
        ensure_storage_schema(engine)
        ev_repo = PostgresEvidenceRepository(engine)
        case_repo = PostgresCaseRepository(engine)

        ev = create_sample_evidence("ev-sq-1")
        ev_repo.put(ev)

        t1 = datetime(2026, 4, 1, 8, 0, 0, tzinfo=UTC)
        t2 = datetime(2026, 4, 2, 8, 0, 0, tzinfo=UTC)
        c1 = CaseSnapshot.create_new(
            "case-sq-2", "seed:2", evidence_ids=("ev-sq-1",), created_at=t1
        )
        c2 = CaseSnapshot.create_new(
            "case-sq-1", "seed:1", evidence_ids=("ev-sq-1",), created_at=t2
        )
        case_repo.create(c1)
        case_repo.create(c2)

        listed, total = case_repo.list_cases(limit=10, offset=0)
        assert total == 2
        assert [c.case_id for c in listed] == ["case-sq-1", "case-sq-2"]

        fb1 = AnalystFeedbackEvent.create_new(
            event_id="fb-sq-b",
            analyst_id="a1",
            case_id="case-sq-1",
            disposition=Disposition.ESCALATE,
            reason="Escalate B",
            snapshot_hash=c2.snapshot_hash,
            created_at=t2,
        )
        fb2 = AnalystFeedbackEvent.create_new(
            event_id="fb-sq-a",
            analyst_id="a2",
            case_id="case-sq-1",
            disposition=Disposition.CONFIRMED_SUSPICIOUS,
            reason="Confirm A",
            snapshot_hash=c2.snapshot_hash,
            created_at=t2,
        )
        case_repo.append_feedback(fb1)
        case_repo.append_feedback(fb2)

        fbs = case_repo.list_feedback("case-sq-1")
        assert [f.event_id for f in fbs] == ["fb-sq-a", "fb-sq-b"]

        with pytest.raises(CaseNotFound):
            case_repo.list_feedback("missing-sq")

        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(
                insert(case_feedback).values(
                    event_id="orphan-raw",
                    case_id="does-not-exist",
                    payload={},
                    canonical_bytes=b"{}",
                )
            )
    finally:
        engine.dispose()
