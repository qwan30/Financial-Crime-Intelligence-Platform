from __future__ import annotations

import hashlib
import re
import subprocess
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from fincrime.monitoring.drift import PSIDriftResult, is_drift_detected

_GIT_SHA_REGEX = re.compile(r"^[0-9a-f]{40}$")
_HEX64_REGEX = re.compile(r"^[0-9a-f]{64}$")
_FORBIDDEN_XML_DECL_REGEX = re.compile(r"<!\s*(doctype|entity|element|attlist)\b", re.IGNORECASE)

MANDATORY_INVENTORIES: dict[str, tuple[str, ...]] = {
    "RESEARCH_RELEASE": (
        "dataset",
        "split",
        "feature_config",
        "model_weights",
        "trace_report",
    ),
    "FULL_PRODUCT_RELEASE": (
        "dataset",
        "split",
        "feature_config",
        "model_weights",
        "trace_report",
        "agent_eval_report",
        "streaming_replay_log",
        "monitoring_drift_report",
    ),
}


def get_mandatory_inventory(status: str) -> tuple[str, ...]:
    """Return the mandatory artifact names required for the specified release status."""
    if status not in MANDATORY_INVENTORIES:
        raise ValueError(f"Unknown release status: '{status}'")
    return MANDATORY_INVENTORIES[status]


def get_repo_git_sha() -> str:
    """Derive the current commit 40-character lowercase hexadecimal git SHA from the repository."""
    try:
        out = (
            subprocess.check_output(
                ["git", "rev-parse", "HEAD"],
                text=True,
                stderr=subprocess.PIPE,
            )
            .strip()
            .lower()
        )
    except (subprocess.SubprocessError, OSError) as exc:
        raise RuntimeError(f"Failed to derive git SHA from repository: {exc}") from exc
    if not _GIT_SHA_REGEX.match(out):
        raise ValueError(f"Derived invalid git SHA from HEAD: '{out}'")
    return out


def verify_junit_xml_receipt(xml_path: Path) -> bool:
    """Safely parse a JUnit XML receipt, rejecting DTD/entity declarations, and verify passing tests."""
    if not xml_path.exists() or not xml_path.is_file():
        return False
    try:
        raw_text = xml_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False

    if "\x00" in raw_text or _FORBIDDEN_XML_DECL_REGEX.search(raw_text) is not None:
        return False

    try:
        parser = ET.XMLParser()
        expat = getattr(parser, "parser", None)
        if expat is not None:

            def _forbid_dtd(*_args: object) -> None:
                raise ET.ParseError("DTD and entity declarations are forbidden")

            expat.StartDoctypeDeclHandler = _forbid_dtd
            expat.EntityDeclHandler = _forbid_dtd
            expat.UnparsedEntityDeclHandler = _forbid_dtd
        parser.feed(raw_text)
        root = parser.close()
    except ET.ParseError:
        return False

    if root.tag == "testsuite":
        suites = [root]
    elif root.tag == "testsuites":
        suites = list(root.findall("testsuite"))
        if not suites:
            if "tests" not in root.attrib:
                return False
            suites = [root]
        else:
            if "failures" in root.attrib and int(root.attrib["failures"]) != 0:
                return False
            if "errors" in root.attrib and int(root.attrib["errors"]) != 0:
                return False
            if "tests" in root.attrib and int(root.attrib["tests"]) <= 0:
                return False
    else:
        return False

    total_tests = 0
    total_failures = 0
    total_errors = 0

    try:
        for suite in suites:
            if "tests" not in suite.attrib:
                return False
            tests = int(suite.attrib["tests"])
            failures = int(suite.attrib.get("failures", "0"))
            errors = int(suite.attrib.get("errors", "0"))
            if tests < 0 or failures < 0 or errors < 0:
                return False
            if suite.find(".//failure") is not None or suite.find(".//error") is not None:
                return False
            total_tests += tests
            total_failures += failures
            total_errors += errors
    except ValueError:
        return False

    return total_tests > 0 and total_failures == 0 and total_errors == 0


class ReleaseManifest(BaseModel):
    """Immutable release manifest with exact artifact inventory and verified provenance."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    status: Literal["RESEARCH_RELEASE", "FULL_PRODUCT_RELEASE"]
    git_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    artifact_hashes: tuple[tuple[str, str], ...] = Field(min_length=1)
    psi_drift_result: PSIDriftResult
    actual_cash_cost_vnd: int = Field(ge=0)
    tests_passed: bool
    known_limitations: tuple[str, ...]

    @field_validator("artifact_hashes")
    @classmethod
    def validate_hashes(cls, v: tuple[tuple[str, str], ...]) -> tuple[tuple[str, str], ...]:
        names: set[str] = set()
        for name, h in v:
            if not name.strip():
                raise ValueError("Artifact name must not be blank")
            if name in names:
                raise ValueError(f"Duplicate artifact name '{name}' in manifest")
            names.add(name)
            if not _HEX64_REGEX.match(h):
                raise ValueError(f"Invalid lowercase SHA-256 '{h}' for artifact '{name}'")
        if v != tuple(sorted(v, key=lambda x: x[0])):
            raise ValueError("artifact_hashes must be sorted by name")
        return v

    @model_validator(mode="after")
    def validate_exact_status_inventory(self) -> ReleaseManifest:
        expected_names = set(get_mandatory_inventory(self.status))
        actual_names = self.artifact_names
        if actual_names != expected_names:
            raise ValueError(
                f"ReleaseManifest artifact_names {actual_names} do not match exact mandatory inventory {expected_names} for status '{self.status}'"
            )
        return self

    def get_hash(self, name: str) -> str | None:
        """Retrieve the SHA-256 hash for a specific artifact name, or None if not present."""
        for k, v in self.artifact_hashes:
            if k == name:
                return v
        return None

    @property
    def artifact_names(self) -> set[str]:
        """Return the set of artifact names present in the manifest."""
        return {k for k, _ in self.artifact_hashes}


def hash_file_sha256(path: Path) -> str:
    """Compute the lowercase 64-character hexadecimal SHA-256 hash of a file."""
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Artifact file not found: {path}")
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().lower()


def build_release_manifest(
    status: Literal["RESEARCH_RELEASE", "FULL_PRODUCT_RELEASE"],
    artifacts: Mapping[str, Path],
    psi_drift_result: PSIDriftResult,
    actual_cash_cost_vnd: int,
    tests_passed: bool,
    known_limitations: tuple[str, ...],
    sha_resolver: Callable[[], str] = get_repo_git_sha,
    junit_xml_path: Path | None = None,
) -> ReleaseManifest:
    """Build a validated ReleaseManifest enforcing exact inventory matching and SHA hashing."""
    if junit_xml_path is not None and not verify_junit_xml_receipt(junit_xml_path):
        raise ValueError(f"Invalid or failing JUnit XML receipt at '{junit_xml_path}'")

    final_sha = sha_resolver().lower()
    if not _GIT_SHA_REGEX.match(final_sha):
        raise ValueError(
            f"Invalid git_sha from resolver: must be 40-character lowercase hex, got '{final_sha}'"
        )

    mandatory = set(get_mandatory_inventory(status))
    supplied = set(artifacts.keys())

    missing = mandatory - supplied
    if missing:
        raise ValueError(
            f"Missing mandatory release artifacts: {sorted(missing)} for status '{status}'"
        )

    extra = supplied - mandatory
    if extra:
        raise ValueError(
            f"Unexpected extra release artifacts: {sorted(extra)} for status '{status}' (exact allowed: {sorted(mandatory)})"
        )

    hashes = {name: hash_file_sha256(path) for name, path in artifacts.items()}
    return ReleaseManifest(
        status=status,
        git_sha=final_sha,
        artifact_hashes=tuple(sorted(hashes.items(), key=lambda x: x[0])),
        psi_drift_result=psi_drift_result,
        actual_cash_cost_vnd=actual_cash_cost_vnd,
        tests_passed=tests_passed,
        known_limitations=known_limitations,
    )


def verify_release_manifest(
    manifest: ReleaseManifest,
    artifacts: Mapping[str, Path],
    sha_resolver: Callable[[], str] = get_repo_git_sha,
    junit_xml_path: Path | None = None,
) -> bool:
    """Verify that a ReleaseManifest matches disk artifacts, repository git SHA, tests, and drift bounds."""
    try:
        if junit_xml_path is not None and not verify_junit_xml_receipt(junit_xml_path):
            return False

        target_sha = sha_resolver().lower()
        if not _GIT_SHA_REGEX.match(target_sha):
            return False
        if manifest.git_sha != target_sha:
            return False

        mandatory = set(get_mandatory_inventory(manifest.status))
        if set(artifacts.keys()) != mandatory or manifest.artifact_names != mandatory:
            return False
        if not manifest.tests_passed:
            return False
        if manifest.psi_drift_result.drift_detected:
            return False
        if is_drift_detected(manifest.psi_drift_result.psi, manifest.psi_drift_result.threshold):
            return False

        for name, path in artifacts.items():
            expected = manifest.get_hash(name)
            if expected is None:
                return False
            try:
                actual = hash_file_sha256(path)
            except OSError:
                return False
            if actual != expected:
                return False

        return True
    except Exception:  # noqa: BLE001
        return False
