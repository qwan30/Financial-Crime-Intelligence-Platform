from __future__ import annotations

import io
import json
import tarfile
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import polars as pl
import pytest

from research import dataset_audit as audit


def config() -> audit.AuditConfig:
    return audit.AuditConfig.model_validate_json(
        (Path(__file__).resolve().parents[2] / "configs/research/dataset-audit.json").read_text()
    )


def test_quarantine_preserves_raw_ordinals_and_duplicate_identity() -> None:
    raw = pl.DataFrame(
        {
            "sourceNodeId": ["001", "002", "001"],
            "targetNodeId": ["002", "003", "002"],
            "value": ["10", "invalid", "10"],
            "time": ["1", "2", "1"],
        }
    )
    public, row_map, quarantine, quality, _ = audit.canonicalize_rows(
        raw, "source-a", "a" * 64, datetime(2000, 1, 1, tzinfo=UTC)
    )
    assert (quality.accepted_rows, quality.rejected_rows, quality.duplicate_rows) == (2, 1, 1)
    assert row_map["raw_row_ordinal"].to_list() == [0, 2]
    assert quarantine["row_ordinal"].to_list() == [1]
    assert public["edge_id"].n_unique() == 2
    assert public["source_id"].to_list() == ["source-a:001", "source-a:001"]
    assert set(public.columns) == {"edge_id", "source_id", "target_id", "amount", "event_time"}
    assert public["amount"].to_list() == [10.0, 10.0]


def test_empty_source_has_no_research_admission() -> None:
    raw = pl.DataFrame(schema={name: pl.String for name in audit.RAW_COLUMNS})
    public, _, _, quality, typed = audit.canonicalize_rows(
        raw, "source-a", "a" * 64, config().observation_start
    )
    result = audit.eligibility_for("source-a", public, typed, None, config())
    assert quality.input_rows == 0
    assert result["uses"]["descriptive_graph_analysis"]["verdict"] == "NOT_EVALUABLE"
    assert result["uses"]["temporal_detection_generalisation"]["verdict"] == "BLOCKED"
    assert result["release_eligible"] is False


def test_checksum_mismatch_blocks_before_tar_parsing(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(audit, "ROOT", tmp_path)
    (tmp_path / "tampered.tgz").write_bytes(b"not even an archive")
    source = audit.SourceConfig(
        source_id="source-a",
        archive_path="tampered.tgz",
        archive_sha256="a" * 64,
        transactions_member="x/transactions.csv",
        nodes_member="x/nodes.csv",
        metadata_member="x/metadata.txt",
    )
    with pytest.raises(ValueError, match="checksum mismatch"):
        audit.read_members(source)
    assert list(tmp_path.iterdir()) == [tmp_path / "tampered.tgz"]


@pytest.mark.parametrize("unsafe", ["duplicate", "symlink", "quota"])
def test_archive_member_admission(tmp_path: Path, monkeypatch, unsafe: str) -> None:
    monkeypatch.setattr(audit, "ROOT", tmp_path)
    path = tmp_path / "source.tgz"
    with tarfile.open(path, "w:gz") as archive:
        for name in ["transactions.csv", "nodes.csv", "metadata.txt"]:
            member = tarfile.TarInfo("x/" + name)
            data = b"a\n"
            if unsafe == "symlink" and name == "transactions.csv":
                member.type, member.linkname = tarfile.SYMTYPE, "elsewhere"
                archive.addfile(member)
            else:
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
        if unsafe == "duplicate":
            member = tarfile.TarInfo("x/nodes.csv")
            archive.addfile(member)
    source = audit.SourceConfig(
        source_id="source-a",
        archive_path="source.tgz",
        archive_sha256=sha256(path.read_bytes()).hexdigest(),
        transactions_member="x/transactions.csv",
        nodes_member="x/nodes.csv",
        metadata_member="x/metadata.txt",
    )
    if unsafe == "quota":
        with tarfile.open(path, "w:gz") as archive:
            for name in ["transactions.csv", "nodes.csv", "metadata.txt"]:
                member = tarfile.TarInfo("x/" + name)
                member.size = 12 * 1024 * 1024
                archive.addfile(member, io.BytesIO(b"0" * member.size))
        source = source.model_copy(update={"archive_sha256": sha256(path.read_bytes()).hexdigest()})
    with pytest.raises(ValueError, match="duplicate|regular|quota"):
        audit.read_members(source)


def test_existing_output_is_immutable_even_with_missing_config(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(audit, "ROOT", tmp_path)
    output = tmp_path / "existing"
    output.mkdir()
    marker = output / "inventory.json"
    marker.write_text('{"immutable":true}\n')
    before = marker.read_bytes()
    assert audit.run_audit(Path("missing.json"), Path("existing")) == 1
    assert marker.read_bytes() == before
    assert list(output.iterdir()) == [marker]


def test_raw_ranking_reports_effective_budget_and_null_denominators() -> None:
    from research.dataset_analysis import descriptive_ranking

    result = descriptive_ranking(["a", "b", "c"], [1, 0, 0], [3.0, 2.0, 1.0], 100)
    assert result["effective_k"] == 3
    assert result["selected_positives"] == 1
    assert result["precision"] == pytest.approx(1 / 3)
    assert result["recall"] == 1
    assert result["missed_positives"] == 0
    empty = descriptive_ranking([], [], [], 100)
    assert empty["precision"] is None
    assert empty["recall"] is None
    zero = descriptive_ranking(["a"], [0], [1.0], 100)
    assert zero["recall"] is None


def test_corpus_hydration_verifies_all_declared_edges(tmp_path: Path) -> None:
    from research.dataset_consumption import audit_consumption

    settings = config().model_dump(mode="json")
    settings.update(repo_root=str(audit.ROOT), output_dir=str(tmp_path))
    result = audit_consumption(settings, {})
    corpus = result["corpus"]
    assert isinstance(corpus, dict)
    assert corpus["declared_edges"] == 11
    assert corpus["loaded_edges"] == 11
    assert corpus["graph_corpus_verdict"] == "GO"
    assert corpus["deterministic_lane"]["status"] == "COMPLETED"
    assert corpus["hydration_discrepancy"]["defect_analysis"] is None
    matrix = result["consumption_matrix"]
    assert isinstance(matrix, dict)
    stages = {s["stage"]: s for s in matrix["stages"]}
    assert stages["public_to_case_graph"]["status"] == "PASS"
    assert stages["case_evidence_to_prompt"]["status"] == "PASS"
    limitations = result["limitations"]
    assert isinstance(limitations, list)
    assert not any(
        "hydration failed" in item or "ignores graph topology" in item or "amount-heuristic" in item
        for item in limitations
    )


def test_analysis_empty_and_invalid_labels() -> None:
    from research.dataset_analysis import analyze_source

    settings = config().model_dump(mode="json")
    empty_public = pl.DataFrame(
        schema={
            name: pl.String
            for name in ["edge_id", "source_id", "target_id", "amount", "event_time"]
        }
    )
    empty_nodes = pl.DataFrame(
        schema={name: pl.String for name in ["nodeid", "isFraud", "fraudStep", "init_balance"]}
    )
    res = analyze_source(empty_public, empty_nodes, "src-empty", settings)
    assert res["verification_passed"] is True
    assert res["ranking"] is None

    invalid_nodes = pl.DataFrame(
        {"nodeid": ["001"], "isFraud": ["maybe"], "fraudStep": ["1"], "init_balance": ["100"]}
    )
    res2 = analyze_source(empty_public, invalid_nodes, "src-invalid", settings)
    assert res2["ranking"] is None
    assert res2["error-analysis"] is None


def test_reverse_time_probe_defect_detected() -> None:
    from research.dataset_consumption import run_reverse_time_probe

    res = run_reverse_time_probe()
    assert res["defect_observed"] is False
    assert res["temporal_monotonicity_enforced"] is True
    assert res["actual_edges_returned"] == ["e1"]
    assert "e2" not in res["actual_edges_returned"]
    excluded_counts = res["excluded_transition_counts"]
    assert isinstance(excluded_counts, dict)
    assert excluded_counts["TEMPORAL_ORDER_VIOLATION"] == 1
    excluded_reasons = res["excluded_edge_reasons"]
    assert isinstance(excluded_reasons, dict)
    assert excluded_reasons["e2"] == "TEMPORAL_ORDER_VIOLATION"


def test_asset_inventory_handles_missing_nested_amlsim_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(audit, "ROOT", tmp_path)
    cfg = config().model_copy(
        update={
            "sources": (
                audit.SourceConfig(
                    source_id="source-a",
                    archive_path="missing.tgz",
                    archive_sha256="a" * 64,
                    transactions_member="x/transactions.csv",
                    nodes_member="x/nodes.csv",
                    metadata_member="x/metadata.txt",
                ),
            )
        }
    )
    inv = audit.asset_inventory(cfg)
    assert inv["nested_amlsim_revision"] is None


def test_replay_probes_catch_duplicates_and_out_of_order(tmp_path: Path) -> None:
    from research.dataset_replay import audit_replay

    df = pl.DataFrame(
        {
            "edge_id": ["e1", "e2"],
            "source_id": ["s:1", "s:2"],
            "target_id": ["s:2", "s:3"],
            "amount": [100.0, 200.0],
            "event_time": [
                datetime(2000, 1, 1, 0, 0, 1, tzinfo=UTC),
                datetime(2000, 1, 1, 0, 0, 2, tzinfo=UTC),
            ],
        }
    )
    src_dir = tmp_path / "src-test"
    src_dir.mkdir()
    df.write_parquet(src_dir / "public-transactions.parquet")
    res = audit_replay(
        {"stream_prefix_rows": [2], "stream_timeout_seconds": 10}, {"src-test": src_dir}
    )
    assert res["verification_passed"] is True, res["sources"]
    prefix_res = res["sources"]["src-test"]["prefixes"][0]
    assert prefix_res["parity_matched"] is True
    assert prefix_res["probes"]["passed"] is True


def test_baseline_training_pipeline_contract(tmp_path: Path) -> None:
    from research.train_baseline import train_and_evaluate_baselines

    cfg_path = tmp_path / "baseline_cfg.json"
    cfg_path.write_text(json.dumps({"run_id": "test-small-baseline", "alert_budget": 5}))

    features_data = []
    for i in range(80):
        is_fraud = 1 if i < 20 else 0
        features_data.append(
            {
                "account_id": f"acct_{i:03d}",
                "is_fraud": is_fraud,
                "in_degree": 10 if is_fraud else 2,
                "out_degree": 8 if is_fraud else 1,
                "incoming_amount": 5000.0 if is_fraud else 200.0,
                "outgoing_amount": 4800.0 if is_fraud else 50.0,
                "pass_through_ratio": 0.96 if is_fraud else 0.25,
            }
        )
    features_path = tmp_path / "synthetic_features.json"
    features_path.write_text(json.dumps({"data": features_data}))
    out_dir = tmp_path / "baseline-test"

    report = train_and_evaluate_baselines(cfg_path, features_path, out_dir)
    assert report["admission_status"] == "UNADMITTED_EXPLORATORY_ONLY"
    assert report["release_eligible"] is False
    assert report["research_verdict"] == "NO-GO"
    assert (out_dir / "evaluation.json").is_file()
    assert (out_dir / "training_state.json").is_file()
    assert (out_dir / "lightgbm_model.pkl").is_file()
    assert (out_dir / "logistic_model.pkl").is_file()
    assert not report["comparison"]["lightgbm_improves_precision"]
    delta = report["comparison"]["lightgbm_vs_logistic_delta_p_at_k"]
    assert f"precision@5 is {delta:+.6f}" in report["promotion_recommendation"]


@pytest.mark.parametrize("label", [0.5, 2, -1, True, False])
def test_baseline_feature_loader_rejects_non_binary_labels(tmp_path: Path, label: object) -> None:
    from research.train_baseline import load_dataset_features

    row = {
        "account_id": "acct-1",
        "is_fraud": label,
        "in_degree": 1,
        "out_degree": 1,
        "incoming_amount": 1.0,
        "outgoing_amount": 1.0,
        "pass_through_ratio": 1.0,
    }
    features_path = tmp_path / "features.json"
    features_path.write_text(json.dumps({"data": [row]}))

    with pytest.raises(ValueError, match="expected 0 or 1"):
        load_dataset_features(features_path)


def test_baseline_feature_loader_rejects_duplicate_accounts(tmp_path: Path) -> None:
    from research.train_baseline import load_dataset_features

    row = {
        "account_id": "acct-1",
        "is_fraud": 0,
        "in_degree": 1,
        "out_degree": 1,
        "incoming_amount": 1.0,
        "outgoing_amount": 1.0,
        "pass_through_ratio": 1.0,
    }
    features_path = tmp_path / "features.json"
    features_path.write_text(json.dumps({"data": [row, row]}))

    with pytest.raises(ValueError, match="duplicate account_id"):
        load_dataset_features(features_path)


def test_partial_replay_timeout_does_not_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import subprocess
    from unittest.mock import Mock

    from research.dataset_replay import audit_replay

    (tmp_path / "public-transactions.parquet").touch()
    completed = Mock(returncode=0)
    completed.communicate.return_value = (
        json.dumps({"status": "COMPLETED", "parity_matched": True, "probes": {"passed": True}}),
        "",
    )
    timed_out = Mock()
    timed_out.communicate.side_effect = [subprocess.TimeoutExpired("worker", 1), ("", "")]
    monkeypatch.setattr(subprocess, "Popen", Mock(side_effect=[completed, timed_out]))
    report = audit_replay({"stream_prefix_rows": [1, 2, 3]}, {"source": tmp_path})
    assert report["summary"]["prefixes_timed_out"] == 1
    assert report["summary"]["prefixes_skipped"] == 1
    assert report["verification_passed"] is False
    assert report["status"] == "FAILED"
