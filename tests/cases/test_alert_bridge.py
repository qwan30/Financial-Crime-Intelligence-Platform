from __future__ import annotations

import io
import json
import subprocess
import sys
import tarfile
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import create_engine

from fincrime.cases.alert_bridge import (
    AlertCaseSummary,
    bridge_events_to_cases,
    seed_cases_from_amlsim_archive,
)
from fincrime.cases.import_canvas import import_canvas_case
from fincrime.data.provenance import sha256_file
from fincrime.evidence.models import EvidenceCategory, EvidencePolarity
from fincrime.graph.events import TransactionEvent
from fincrime.storage.postgres import (
    PostgresCaseRepository,
    PostgresEvidenceRepository,
    PostgresGraphRepository,
)


def _synthetic_bridge_events() -> list[TransactionEvent]:
    return [
        TransactionEvent(
            edge_id="tx_smurf_1",
            source_id="feeder_1",
            target_id="hub_main",
            amount=12000.0,
            event_time=datetime(2026, 5, 1, 8, 0, tzinfo=UTC),
        ),
        TransactionEvent(
            edge_id="tx_smurf_2",
            source_id="feeder_2",
            target_id="hub_main",
            amount=13000.0,
            event_time=datetime(2026, 5, 1, 8, 5, tzinfo=UTC),
        ),
        TransactionEvent(
            edge_id="tx_smurf_3",
            source_id="feeder_3",
            target_id="hub_main",
            amount=15000.0,
            event_time=datetime(2026, 5, 1, 8, 10, tzinfo=UTC),
        ),
        TransactionEvent(
            edge_id="tx_layer_1",
            source_id="hub_main",
            target_id="layer_mid",
            amount=38000.0,
            event_time=datetime(2026, 5, 1, 9, 0, tzinfo=UTC),
        ),
        TransactionEvent(
            edge_id="tx_layer_2",
            source_id="layer_mid",
            target_id="layer_2",
            amount=37800.0,
            event_time=datetime(2026, 5, 1, 9, 15, tzinfo=UTC),
        ),
        TransactionEvent(
            edge_id="tx_cashout_1",
            source_id="layer_2",
            target_id="sink_atm",
            amount=37500.0,
            event_time=datetime(2026, 5, 1, 9, 30, tzinfo=UTC),
        ),
        TransactionEvent(
            edge_id="tx_reverse_noncausal",
            source_id="layer_mid",
            target_id="early_sink",
            amount=500.0,
            event_time=datetime(2026, 5, 1, 7, 0, tzinfo=UTC),
        ),
        TransactionEvent(
            edge_id="tx_benign_ctx",
            source_id="hub_main",
            target_id="utility_low",
            amount=25.0,
            event_time=datetime(2026, 5, 1, 9, 15, tzinfo=UTC),
        ),
        TransactionEvent(
            edge_id="tx_after_cutoff",
            source_id="hub_main",
            target_id="future_sink",
            amount=99999.0,
            event_time=datetime(2026, 5, 1, 12, 0, tzinfo=UTC),
        ),
    ]


def test_bridge_events_to_cases_persists_causal_graph_and_balanced_evidence(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "nested" / "bridge_test.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    cutoff = datetime(2026, 5, 1, 10, 0, tzinfo=UTC)

    summaries = bridge_events_to_cases(
        _synthetic_bridge_events(),
        database_url=db_url,
        source_id="synth-test",
        cutoff=cutoff,
        top_k=2,
        max_hops=3,
        max_edges=20,
    )

    assert len(summaries) == 2
    top_summary = summaries[0]
    assert isinstance(top_summary, AlertCaseSummary)
    assert top_summary.seed_entity == "hub_main"
    assert 0.05 <= top_summary.risk_score <= 0.99
    assert top_summary.risk_score >= summaries[1].risk_score

    summaries_repeat = bridge_events_to_cases(
        _synthetic_bridge_events(),
        database_url=db_url,
        source_id="synth-test",
        cutoff=cutoff,
        top_k=2,
        max_hops=3,
        max_edges=20,
    )
    assert summaries_repeat == summaries

    engine = create_engine(db_url)
    try:
        case_repo = PostgresCaseRepository(engine)
        graph_repo = PostgresGraphRepository(engine)
        ev_repo = PostgresEvidenceRepository(engine)

        persisted_case = case_repo.get(top_summary.case_id)
        assert persisted_case.seed_entity == "hub_main"
        assert persisted_case.snapshot_hash == top_summary.snapshot_hash
        assert "tx_smurf_1" in persisted_case.trace_edge_ids
        assert "tx_layer_1" in persisted_case.trace_edge_ids
        assert "tx_cashout_1" in persisted_case.trace_edge_ids
        assert "tx_reverse_noncausal" not in persisted_case.trace_edge_ids
        assert "tx_after_cutoff" not in persisted_case.trace_edge_ids

        seed_node = graph_repo.get_node("hub_main")
        assert seed_node.is_seed is True
        assert seed_node.badge == "SEED_HUB"
        assert seed_node.account_holder_name is not None
        assert seed_node.account_holder_name.startswith("SYNTH-")
        assert seed_node.account_last4 is not None and len(seed_node.account_last4) == 4

        sink_node = graph_repo.get_node("sink_atm")
        assert sink_node.badge == "CASHOUT"

        layer_node = graph_repo.get_node("layer_2")
        assert layer_node.badge == "LAYERING"

        feeder_node = graph_repo.get_node("feeder_1")
        assert feeder_node.badge == "SMURFING"

        benign_node = graph_repo.get_node("utility_low")
        assert benign_node.badge == "BENIGN"

        edges = graph_repo.get_edges(persisted_case.trace_edge_ids)
        assert len(edges) == top_summary.trace_edge_count
        assert all(e.timestamp is not None and e.timestamp.tzinfo is not None for e in edges)

        ev_items = ev_repo.get_many(persisted_case.evidence_ids)
        categories = {it.category for it in ev_items}
        polarities = {it.polarity for it in ev_items}
        assert {
            EvidenceCategory.DERIVED,
            EvidenceCategory.TRACE,
            EvidenceCategory.OBSERVED,
        }.issubset(categories)
        assert EvidencePolarity.SUPPORTING in polarities
        assert EvidencePolarity.MITIGATING in polarities
    finally:
        engine.dispose()


def _write_synthetic_amlsim_tgz(archive_path: Path) -> None:
    csv_text = (
        "sourceNodeId,targetNodeId,value,time\n"
        "101,500,250.50,1\n"
        "102,500,310.25,2\n"
        "103,500,190.00,3\n"
        "500,600,720.00,4\n"
        "600,700,700.00,5\n"
        "500,800,999.00,25\n"
    )
    csv_bytes = csv_text.encode("utf-8")
    with tarfile.open(archive_path, "w:gz") as tar:
        info = tarfile.TarInfo(name="sample/transactions.csv")
        info.size = len(csv_bytes)
        tar.addfile(info, io.BytesIO(csv_bytes))


def test_seed_cases_from_amlsim_archive_and_hash_guard(tmp_path: Path) -> None:
    archive_path = tmp_path / "mini_amlsim.tgz"
    _write_synthetic_amlsim_tgz(archive_path)
    actual_hash = sha256_file(archive_path)

    db_url = f"sqlite:///{(tmp_path / 'amlsim_seed.db').as_posix()}"

    with pytest.raises(ValueError, match="SHA-256"):
        seed_cases_from_amlsim_archive(
            archive_path,
            database_url=db_url,
            expected_sha256="0" * 64,
            cutoff_tick=10,
            max_rows=100,
            top_k=2,
        )

    summaries = seed_cases_from_amlsim_archive(
        archive_path,
        database_url=db_url,
        expected_sha256=actual_hash,
        cutoff_tick=10,
        max_rows=100,
        top_k=2,
    )
    assert len(summaries) == 2
    assert summaries[0].seed_entity == "500"


def test_import_canvas_sqlite_and_cli_subcommands(tmp_path: Path) -> None:
    db_path = tmp_path / "cli_cases.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    fixture_path = Path("tests/fixtures/forensic_canvas.json")

    snap_hash = import_canvas_case(fixture_path, db_url)
    assert len(snap_hash) == 64
    assert import_canvas_case(fixture_path, db_url) == snap_hash

    proc_import = subprocess.run(
        [
            sys.executable,
            "-m",
            "fincrime.cli",
            "import-canvas",
            "--fixture",
            str(fixture_path),
            "--database-url",
            db_url,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_import.returncode == 0, proc_import.stderr
    import_out = json.loads(proc_import.stdout)
    assert import_out["case_id"] == "canvas_vn_01"
    assert import_out["database_url"] == db_url

    archive_path = tmp_path / "cli_amlsim.tgz"
    _write_synthetic_amlsim_tgz(archive_path)
    seed_db_url = f"sqlite:///{(tmp_path / 'cli_seed.db').as_posix()}"

    proc_seed = subprocess.run(
        [
            sys.executable,
            "-m",
            "fincrime.cli",
            "seed-alert-cases",
            "--archive",
            str(archive_path),
            "--database-url",
            seed_db_url,
            "--top-k",
            "2",
            "--cutoff-tick",
            "10",
            "--max-rows",
            "100",
            "--include-demo-fixture",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_seed.returncode == 0, proc_seed.stderr
    seed_out = json.loads(proc_seed.stdout)
    assert len(seed_out["cases"]) == 2
    assert seed_out["demo_fixture_case_id"] == "canvas_vn_01"

    engine = create_engine(seed_db_url)
    try:
        case_repo = PostgresCaseRepository(engine)
        assert case_repo.get("canvas_vn_01").seed_entity == "hub"
        assert case_repo.get(seed_out["cases"][0]["case_id"]).seed_entity == "500"
    finally:
        engine.dispose()


def test_real_amlsim_sample_archive_canvas_and_pinning_e2e(tmp_path: Path) -> None:
    from fincrime.cases.canvas import CanvasService
    from fincrime.cases.pinning import PinCommand, PinningService
    from fincrime.cases.service import CaseService
    from fincrime.evidence.store import EvidenceStore

    sample_archive = Path("data/raw/amlsim/sample/20K_fanin200.tgz")
    assert sample_archive.is_file()

    db_url = f"sqlite:///{(tmp_path / 'real_amlsim.db').as_posix()}"
    summaries = seed_cases_from_amlsim_archive(
        sample_archive,
        database_url=db_url,
        cutoff_tick=40,
        max_rows=2500,
        top_k=2,
    )
    assert len(summaries) == 2
    first = summaries[0]
    assert first.trace_edge_count >= 1
    assert first.evidence_count == 3

    engine = create_engine(db_url)
    try:
        ev_store = EvidenceStore(repository=PostgresEvidenceRepository(engine))
        case_svc = CaseService(
            evidence_store=ev_store,
            repository=PostgresCaseRepository(engine),
        )
        graph_repo = PostgresGraphRepository(engine)
        canvas = CanvasService(cases=case_svc, graph=graph_repo)

        initial_trace = canvas.initial(first.case_id)
        assert len(initial_trace.graph.edges) >= 1
        assert any(n.node_id == first.seed_entity and n.is_seed for n in initial_trace.graph.nodes)

        pin_svc = PinningService(engine)
        edge_to_pin = initial_trace.graph.edges[0].edge_id
        pinned = pin_svc.set_pin(
            first.case_id,
            PinCommand(
                edge_id=edge_to_pin,
                analyst_id="analyst_bridge_e2e",
                is_pinned=True,
                typology_tag="LAYERING",
            ),
            first.snapshot_hash,
        )
        assert len(pinned.pins) == 1
        assert pinned.case.snapshot_hash != first.snapshot_hash
    finally:
        engine.dispose()

    re_summaries = seed_cases_from_amlsim_archive(
        sample_archive,
        database_url=db_url,
        cutoff_tick=40,
        max_rows=2500,
        top_k=2,
    )
    assert re_summaries == summaries


def test_unsafe_tar_member_and_vnd_integer_rounding(tmp_path: Path) -> None:
    traversal_archive = tmp_path / "unsafe.tgz"
    payload = b"sourceNodeId,targetNodeId,value,time\n1,2,10.0,1\n"
    with tarfile.open(traversal_archive, "w:gz") as tar:
        info = tarfile.TarInfo(name="../transactions.csv")
        info.size = len(payload)
        tar.addfile(info, io.BytesIO(payload))

    with pytest.raises(ValueError, match="Unsafe tar member path"):
        seed_cases_from_amlsim_archive(
            traversal_archive,
            database_url=f"sqlite:///{(tmp_path / 'unsafe.db').as_posix()}",
        )

    vnd_db_url = f"sqlite:///{(tmp_path / 'vnd_cases.db').as_posix()}"
    vnd_events = [
        TransactionEvent(
            edge_id="vnd_tx_1",
            source_id="acc_src",
            target_id="acc_dst",
            amount=1500000.4,
            event_time=datetime(2026, 6, 1, 8, 0, tzinfo=UTC),
        )
    ]
    vnd_summaries = bridge_events_to_cases(
        vnd_events,
        database_url=vnd_db_url,
        source_id="napas-vnd",
        top_k=1,
    )
    assert len(vnd_summaries) == 1
    assert vnd_summaries[0].total_flow_amount == 1500000.0
