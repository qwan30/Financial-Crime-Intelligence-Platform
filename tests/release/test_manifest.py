from __future__ import annotations

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from fincrime.monitoring.drift import PSIDriftResult
from fincrime.release.manifest import (
    MANDATORY_INVENTORIES,
    ReleaseManifest,
    build_release_manifest,
    get_mandatory_inventory,
    get_repo_git_sha,
    hash_file_sha256,
    verify_junit_xml_receipt,
    verify_release_manifest,
)


def _create_dummy_files(tmp_path: Path, names: list[str]) -> dict[str, Path]:
    artifacts: dict[str, Path] = {}
    for name in names:
        p = tmp_path / f"{name}.json"
        p.write_text(f'{{"artifact": "{name}"}}', encoding="utf-8")
        artifacts[name] = p
    return artifacts


def test_get_repo_git_sha() -> None:
    sha = get_repo_git_sha()
    assert re.match(r"^[0-9a-f]{40}$", sha) is not None


def test_get_mandatory_inventory() -> None:
    research = get_mandatory_inventory("RESEARCH_RELEASE")
    assert research == (
        "dataset",
        "split",
        "feature_config",
        "model_weights",
        "trace_report",
    )

    full = get_mandatory_inventory("FULL_PRODUCT_RELEASE")
    assert full == (
        "dataset",
        "split",
        "feature_config",
        "model_weights",
        "trace_report",
        "agent_eval_report",
        "streaming_replay_log",
        "monitoring_drift_report",
    )

    with pytest.raises(ValueError, match="Unknown release status"):
        get_mandatory_inventory("INVALID_STATUS")


def test_build_and_verify_research_release(tmp_path: Path) -> None:
    req_names = list(get_mandatory_inventory("RESEARCH_RELEASE"))
    artifacts = _create_dummy_files(tmp_path, req_names)
    drift_res = PSIDriftResult(psi=0.02, threshold=0.1, drift_detected=False, bins=10)
    test_resolver = lambda: "b" * 40

    manifest = build_release_manifest(
        status="RESEARCH_RELEASE",
        artifacts=artifacts,
        psi_drift_result=drift_res,
        actual_cash_cost_vnd=50000,
        tests_passed=True,
        known_limitations=(),
        sha_resolver=test_resolver,
    )

    assert manifest.status == "RESEARCH_RELEASE"
    assert manifest.git_sha == "b" * 40
    assert manifest.actual_cash_cost_vnd == 50000
    assert manifest.tests_passed is True
    assert manifest.artifact_names == set(req_names)

    assert verify_release_manifest(manifest, artifacts, sha_resolver=test_resolver) is True

    artifacts[req_names[0]].write_text('{"tampered": true}', encoding="utf-8")
    assert verify_release_manifest(manifest, artifacts, sha_resolver=test_resolver) is False


def test_build_and_verify_full_product_release_exact_inventory(tmp_path: Path) -> None:
    req_names = list(get_mandatory_inventory("FULL_PRODUCT_RELEASE"))
    artifacts = _create_dummy_files(tmp_path, req_names)
    drift_res = PSIDriftResult(psi=0.02, threshold=0.1, drift_detected=False, bins=10)

    test_resolver = lambda: "a" * 40

    manifest = build_release_manifest(
        status="FULL_PRODUCT_RELEASE",
        artifacts=artifacts,
        psi_drift_result=drift_res,
        actual_cash_cost_vnd=150000,
        tests_passed=True,
        known_limitations=("Local Compose required for streaming",),
        sha_resolver=test_resolver,
    )
    assert manifest.status == "FULL_PRODUCT_RELEASE"
    assert manifest.actual_cash_cost_vnd == 150000
    assert manifest.git_sha == "a" * 40

    assert verify_release_manifest(manifest, artifacts, sha_resolver=test_resolver) is True

    artifacts[req_names[0]].write_text('{"tampered": true}', encoding="utf-8")
    assert verify_release_manifest(manifest, artifacts, sha_resolver=test_resolver) is False


def test_resolver_mismatch_fails_verification(tmp_path: Path) -> None:
    req_names = list(get_mandatory_inventory("RESEARCH_RELEASE"))
    artifacts = _create_dummy_files(tmp_path, req_names)
    drift_res = PSIDriftResult(psi=0.02, threshold=0.1, drift_detected=False, bins=10)

    manifest = build_release_manifest(
        status="RESEARCH_RELEASE",
        artifacts=artifacts,
        psi_drift_result=drift_res,
        actual_cash_cost_vnd=50000,
        tests_passed=True,
        known_limitations=(),
        sha_resolver=lambda: "c" * 40,
    )

    assert verify_release_manifest(manifest, artifacts, sha_resolver=lambda: "d" * 40) is False


def test_extra_unexpected_inventory_rejected_on_build_and_verify(tmp_path: Path) -> None:
    req_names = list(get_mandatory_inventory("RESEARCH_RELEASE"))
    artifacts = _create_dummy_files(tmp_path, req_names + ["unexpected_extra"])
    drift_res = PSIDriftResult(psi=0.02, threshold=0.1, drift_detected=False, bins=10)

    with pytest.raises(ValueError) as exc_info:
        build_release_manifest(
            status="RESEARCH_RELEASE",
            artifacts=artifacts,
            psi_drift_result=drift_res,
            actual_cash_cost_vnd=50000,
            tests_passed=True,
            known_limitations=(),
            sha_resolver=lambda: "c" * 40,
        )
    assert "Unexpected extra release artifacts" in str(exc_info.value)


def test_direct_construction_with_invalid_inventory_rejected() -> None:
    drift_res = PSIDriftResult(psi=0.02, threshold=0.1, drift_detected=False, bins=10)
    with pytest.raises(ValidationError):
        ReleaseManifest(
            status="RESEARCH_RELEASE",
            git_sha="a" * 40,
            artifact_hashes=(("dataset", "a" * 64),),
            psi_drift_result=drift_res,
            actual_cash_cost_vnd=0,
            tests_passed=True,
            known_limitations=(),
        )


def test_incomplete_evidence_rejected_for_full_product_release(tmp_path: Path) -> None:
    partial_artifacts = _create_dummy_files(tmp_path, ["dataset", "split"])
    drift_res = PSIDriftResult(psi=0.02, threshold=0.1, drift_detected=False, bins=10)

    with pytest.raises(ValueError) as exc_info:
        build_release_manifest(
            status="FULL_PRODUCT_RELEASE",
            artifacts=partial_artifacts,
            psi_drift_result=drift_res,
            actual_cash_cost_vnd=100,
            tests_passed=True,
            known_limitations=(),
            sha_resolver=lambda: "a" * 40,
        )
    assert "Missing mandatory release artifacts" in str(exc_info.value)


def test_direct_construction_validation_errors() -> None:
    drift_res = PSIDriftResult(psi=0.02, threshold=0.1, drift_detected=False, bins=10)
    valid_hashes = tuple(
        (name, "a" * 64) for name in sorted(MANDATORY_INVENTORIES["RESEARCH_RELEASE"])
    )

    with pytest.raises(ValidationError):
        ReleaseManifest(
            status="RESEARCH_RELEASE",
            git_sha="abc",
            artifact_hashes=valid_hashes,
            psi_drift_result=drift_res,
            actual_cash_cost_vnd=0,
            tests_passed=True,
            known_limitations=(),
        )

    with pytest.raises(ValidationError):
        ReleaseManifest(
            status="RESEARCH_RELEASE",
            git_sha="a" * 40,
            artifact_hashes=(
                ("dataset", "short_hash"),
                ("feature_config", "a" * 64),
                ("model_weights", "a" * 64),
                ("split", "a" * 64),
                ("trace_report", "a" * 64),
            ),
            psi_drift_result=drift_res,
            actual_cash_cost_vnd=0,
            tests_passed=True,
            known_limitations=(),
        )

    with pytest.raises(ValidationError):
        ReleaseManifest(
            status="RESEARCH_RELEASE",
            git_sha="a" * 40,
            artifact_hashes=(
                (" ", "a" * 64),
                ("feature_config", "a" * 64),
                ("model_weights", "a" * 64),
                ("split", "a" * 64),
                ("trace_report", "a" * 64),
            ),
            psi_drift_result=drift_res,
            actual_cash_cost_vnd=0,
            tests_passed=True,
            known_limitations=(),
        )

    with pytest.raises(ValidationError):
        ReleaseManifest(
            status="RESEARCH_RELEASE",
            git_sha="a" * 40,
            artifact_hashes=(
                ("trace_report", "a" * 64),
                ("dataset", "a" * 64),
                ("feature_config", "a" * 64),
                ("model_weights", "a" * 64),
                ("split", "a" * 64),
            ),
            psi_drift_result=drift_res,
            actual_cash_cost_vnd=0,
            tests_passed=True,
            known_limitations=(),
        )

    with pytest.raises(ValidationError):
        ReleaseManifest(
            status="RESEARCH_RELEASE",
            git_sha="a" * 40,
            artifact_hashes=(
                ("dataset", "a" * 64),
                ("dataset", "b" * 64),
                ("feature_config", "a" * 64),
                ("model_weights", "a" * 64),
                ("split", "a" * 64),
            ),
            psi_drift_result=drift_res,
            actual_cash_cost_vnd=0,
            tests_passed=True,
            known_limitations=(),
        )

    with pytest.raises(ValidationError):
        ReleaseManifest(
            status="RESEARCH_RELEASE",
            git_sha="a" * 40,
            artifact_hashes=valid_hashes,
            psi_drift_result=drift_res,
            actual_cash_cost_vnd=-10,
            tests_passed=True,
            known_limitations=(),
        )


def test_verify_fails_on_drift_detected(tmp_path: Path) -> None:
    req_names = list(get_mandatory_inventory("RESEARCH_RELEASE"))
    artifacts = _create_dummy_files(tmp_path, req_names)
    test_resolver = lambda: "a" * 40

    drift_res = PSIDriftResult(psi=0.25, threshold=0.1, drift_detected=True, bins=10)
    manifest = ReleaseManifest(
        status="RESEARCH_RELEASE",
        git_sha="a" * 40,
        artifact_hashes=tuple(
            (name, hash_file_sha256(artifacts[name])) for name in sorted(req_names)
        ),
        psi_drift_result=drift_res,
        actual_cash_cost_vnd=1000,
        tests_passed=True,
        known_limitations=(),
    )
    assert verify_release_manifest(manifest, artifacts, sha_resolver=test_resolver) is False


def test_verify_fails_on_tests_not_passed(tmp_path: Path) -> None:
    req_names = list(get_mandatory_inventory("RESEARCH_RELEASE"))
    artifacts = _create_dummy_files(tmp_path, req_names)
    test_resolver = lambda: "a" * 40
    drift_res = PSIDriftResult(psi=0.02, threshold=0.1, drift_detected=False, bins=10)

    manifest = ReleaseManifest(
        status="RESEARCH_RELEASE",
        git_sha="a" * 40,
        artifact_hashes=tuple(
            (name, hash_file_sha256(artifacts[name])) for name in sorted(req_names)
        ),
        psi_drift_result=drift_res,
        actual_cash_cost_vnd=1000,
        tests_passed=False,
        known_limitations=(),
    )
    assert verify_release_manifest(manifest, artifacts, sha_resolver=test_resolver) is False


def test_verify_fails_on_deleted_artifact_file(tmp_path: Path) -> None:
    req_names = list(get_mandatory_inventory("RESEARCH_RELEASE"))
    artifacts = _create_dummy_files(tmp_path, req_names)
    test_resolver = lambda: "a" * 40
    drift_res = PSIDriftResult(psi=0.02, threshold=0.1, drift_detected=False, bins=10)

    manifest = build_release_manifest(
        status="RESEARCH_RELEASE",
        artifacts=artifacts,
        psi_drift_result=drift_res,
        actual_cash_cost_vnd=50000,
        tests_passed=True,
        known_limitations=(),
        sha_resolver=test_resolver,
    )

    artifacts[req_names[0]].unlink()
    assert verify_release_manifest(manifest, artifacts, sha_resolver=test_resolver) is False


def test_hash_file_sha256(tmp_path: Path) -> None:
    test_file = tmp_path / "sample.txt"
    test_file.write_text("hello world", encoding="utf-8")
    digest = hash_file_sha256(test_file)
    assert digest == "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"

    missing_file = tmp_path / "missing.txt"
    with pytest.raises(FileNotFoundError):
        hash_file_sha256(missing_file)


def test_build_with_invalid_sha_resolver(tmp_path: Path) -> None:
    req_names = list(get_mandatory_inventory("RESEARCH_RELEASE"))
    artifacts = _create_dummy_files(tmp_path, req_names)
    drift_res = PSIDriftResult(psi=0.02, threshold=0.1, drift_detected=False, bins=10)

    with pytest.raises(ValueError, match="Invalid git_sha from resolver"):
        build_release_manifest(
            status="RESEARCH_RELEASE",
            artifacts=artifacts,
            psi_drift_result=drift_res,
            actual_cash_cost_vnd=50000,
            tests_passed=True,
            known_limitations=(),
            sha_resolver=lambda: "not_a_valid_40_hex_sha",
        )


def test_verify_junit_xml_receipt_accepts_valid_reports(tmp_path: Path) -> None:
    suites_xml = tmp_path / "pytest-suites.xml"
    suites_xml.write_text(
        '<?xml version="1.0" encoding="utf-8"?>'
        '<testsuites><testsuite name="pytest" tests="42" failures="0" errors="0" skipped="1">'
        '<testcase classname="tests.test_a" name="test_one" time="0.01"/>'
        "</testsuite></testsuites>",
        encoding="utf-8",
    )
    assert verify_junit_xml_receipt(suites_xml) is True

    single_xml = tmp_path / "single-suite.xml"
    single_xml.write_text(
        '<testsuite name="unit" tests="5" failures="0" errors="0"/>',
        encoding="utf-8",
    )
    assert verify_junit_xml_receipt(single_xml) is True


def test_verify_junit_xml_receipt_rejects_invalid_failing_empty_and_xxe(tmp_path: Path) -> None:
    failing_xml = tmp_path / "failing.xml"
    failing_xml.write_text(
        '<testsuites><testsuite name="pytest" tests="10" failures="1" errors="0"/></testsuites>',
        encoding="utf-8",
    )
    assert verify_junit_xml_receipt(failing_xml) is False

    errors_xml = tmp_path / "errors.xml"
    errors_xml.write_text(
        '<testsuite name="pytest" tests="10" failures="0" errors="2"/>',
        encoding="utf-8",
    )
    assert verify_junit_xml_receipt(errors_xml) is False

    zero_tests_xml = tmp_path / "zero.xml"
    zero_tests_xml.write_text(
        '<testsuites><testsuite name="pytest" tests="0" failures="0" errors="0"/></testsuites>',
        encoding="utf-8",
    )
    assert verify_junit_xml_receipt(zero_tests_xml) is False

    empty_suites_xml = tmp_path / "empty-suites.xml"
    empty_suites_xml.write_text("<testsuites></testsuites>", encoding="utf-8")
    assert verify_junit_xml_receipt(empty_suites_xml) is False

    child_failure_xml = tmp_path / "child-failure.xml"
    child_failure_xml.write_text(
        '<testsuite name="pytest" tests="2" failures="0" errors="0">'
        '<testcase name="t1"><failure message="boom"/></testcase>'
        "</testsuite>",
        encoding="utf-8",
    )
    assert verify_junit_xml_receipt(child_failure_xml) is False

    xxe_xml = tmp_path / "xxe.xml"
    xxe_xml.write_text(
        '<?xml version="1.0"?>'
        '<!DOCTYPE foo [ <!ENTITY xxe SYSTEM "file:///etc/passwd"> ]>'
        '<testsuite name="&xxe;" tests="5" failures="0" errors="0"/>',
        encoding="utf-8",
    )
    assert verify_junit_xml_receipt(xxe_xml) is False

    entity_bomb_xml = tmp_path / "billion-laughs.xml"
    entity_bomb_xml.write_text(
        '<!DOCTYPE lolz [ <!ENTITY lol "lol"> ]>'
        '<testsuite name="pytest" tests="5" failures="0" errors="0"/>',
        encoding="utf-8",
    )
    assert verify_junit_xml_receipt(entity_bomb_xml) is False

    malformed_xml = tmp_path / "malformed.xml"
    malformed_xml.write_text('<testsuite tests="5"', encoding="utf-8")
    assert verify_junit_xml_receipt(malformed_xml) is False

    assert verify_junit_xml_receipt(tmp_path / "missing.xml") is False


def test_manifest_build_and_verify_enforces_junit_xml_receipt(tmp_path: Path) -> None:
    req_names = list(get_mandatory_inventory("RESEARCH_RELEASE"))
    artifacts = _create_dummy_files(tmp_path, req_names)
    drift_res = PSIDriftResult(psi=0.02, threshold=0.1, drift_detected=False, bins=10)
    sha_fn = lambda: "e" * 40

    valid_xml = tmp_path / "valid-junit.xml"
    valid_xml.write_text(
        '<testsuites><testsuite name="pytest" tests="25" failures="0" errors="0"/></testsuites>',
        encoding="utf-8",
    )
    failing_xml = tmp_path / "failing-junit.xml"
    failing_xml.write_text(
        '<testsuites><testsuite name="pytest" tests="25" failures="1" errors="0"/></testsuites>',
        encoding="utf-8",
    )
    xxe_xml = tmp_path / "xxe-junit.xml"
    xxe_xml.write_text(
        '<!DOCTYPE x [ <!ENTITY ext SYSTEM "file:///etc/hosts"> ]>'
        '<testsuite name="pytest" tests="25" failures="0" errors="0"/>',
        encoding="utf-8",
    )

    manifest = build_release_manifest(
        status="RESEARCH_RELEASE",
        artifacts=artifacts,
        psi_drift_result=drift_res,
        actual_cash_cost_vnd=50000,
        tests_passed=True,
        known_limitations=(),
        sha_resolver=sha_fn,
        junit_xml_path=valid_xml,
    )
    assert (
        verify_release_manifest(manifest, artifacts, sha_resolver=sha_fn, junit_xml_path=valid_xml)
        is True
    )
    assert (
        verify_release_manifest(
            manifest, artifacts, sha_resolver=sha_fn, junit_xml_path=failing_xml
        )
        is False
    )
    assert (
        verify_release_manifest(manifest, artifacts, sha_resolver=sha_fn, junit_xml_path=xxe_xml)
        is False
    )

    with pytest.raises(ValueError, match="JUnit XML receipt"):
        build_release_manifest(
            status="RESEARCH_RELEASE",
            artifacts=artifacts,
            psi_drift_result=drift_res,
            actual_cash_cost_vnd=50000,
            tests_passed=True,
            known_limitations=(),
            sha_resolver=sha_fn,
            junit_xml_path=failing_xml,
        )

    with pytest.raises(ValueError, match="JUnit XML receipt"):
        build_release_manifest(
            status="RESEARCH_RELEASE",
            artifacts=artifacts,
            psi_drift_result=drift_res,
            actual_cash_cost_vnd=50000,
            tests_passed=True,
            known_limitations=(),
            sha_resolver=sha_fn,
            junit_xml_path=xxe_xml,
        )


@pytest.mark.parametrize(
    "xml",
    [
        '<testsuites><testsuite tests="1"><testsuite tests="1" skipped="1"/></testsuite></testsuites>',
        '<testsuite tests="1"><testsuite tests="1" failures="1"/></testsuite>',
        '<testsuites tests="abc"><testsuite tests="1"/></testsuites>',
        '<testsuites tests="2"><testsuite tests="1"/></testsuites>',
        '<testsuites skipped="0"><testsuite tests="2" skipped="1"/></testsuites>',
        '<testsuite tests="1" skipped="1"/>',
        '<testsuite tests="1"><testcase><skipped/></testcase></testsuite>',
        '<testsuite tests="1" skipped="-1"/>',
        '<testsuite tests="1" skipped="2"/>',
    ],
)
def test_invalid_or_unexecuted_receipt(tmp_path: Path, xml: str) -> None:
    receipt = tmp_path / "receipt.xml"
    receipt.write_text(xml, encoding="utf-8")
    assert verify_junit_xml_receipt(receipt) is False


def test_partial_ci_receipt_cannot_authorize_release(tmp_path: Path) -> None:
    receipt = tmp_path / "receipt.xml"
    receipt.write_text('<testsuite tests="2" skipped="1"/>', encoding="utf-8")
    assert verify_junit_xml_receipt(receipt)
    artifacts = _create_dummy_files(tmp_path, list(get_mandatory_inventory("RESEARCH_RELEASE")))
    args = {
        "status": "RESEARCH_RELEASE",
        "artifacts": artifacts,
        "psi_drift_result": PSIDriftResult(psi=0.02, threshold=0.1, drift_detected=False, bins=10),
        "actual_cash_cost_vnd": 0,
        "tests_passed": True,
        "known_limitations": (),
    }
    manifest = build_release_manifest(**args)
    assert not verify_release_manifest(manifest, artifacts, junit_xml_path=receipt)
    with pytest.raises(ValueError, match="JUnit XML receipt"):
        build_release_manifest(**args, junit_xml_path=receipt)
