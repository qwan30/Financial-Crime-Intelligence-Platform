"""Offline, write-once dataset audit. No training, provider, or database activation."""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import TYPE_CHECKING, Annotated, Any, Literal, Self, TypedDict

import polars as pl
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from fincrime.data.provenance import Hash, sha256_file, sha256_header

if TYPE_CHECKING:
    from fincrime.data.quality import QualityReport


class AssetInventory(TypedDict):
    sources: list[dict[str, Any]]
    assets: list[dict[str, object]]
    model_run_search: dict[str, object]
    nested_amlsim_revision: str | None
    label_asset: str
    amlbench_payload: str


class SourceAuditResult(TypedDict):
    profile: dict[str, object]
    raw: pl.DataFrame
    nodes: pl.DataFrame
    public: pl.DataFrame
    typed: pl.DataFrame
    labels: pl.DataFrame | None
    row_map: pl.DataFrame
    output: Path


def _as_int(value: object) -> int:
    if isinstance(value, (int, float, str)):
        return int(value)
    raise TypeError(f"Expected int-convertible value, got {type(value).__name__}")


ROOT = Path(__file__).resolve().parents[1]
RAW_COLUMNS = ("sourceNodeId", "targetNodeId", "value", "time")
LIMITATIONS = [
    "Synthetic eventual account involvement; not transaction or path truth.",
    "Epoch and seconds are deterministic coordinates, not source calendar provenance.",
    "Archives share simulator identities/background; not independent holdouts.",
    "No live LLM, training, database, acquisition, or research release.",
]


def repo_path(value: str | Path) -> Path:
    text = str(value)
    if (
        Path(text).is_absolute()
        or PureWindowsPath(text).drive
        or ".." in PurePosixPath(text.replace("\\", "/")).parts
    ):
        raise ValueError(f"path must be relative under repository: {text}")
    path = (ROOT / text).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError("path escapes repository")
    if ".worktrees" in path.relative_to(ROOT).parts or path.name.startswith(".env"):
        raise ValueError("audit must not access worktrees or environment secrets")
    return path


class SourceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    source_id: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]+$")]
    archive_path: str
    archive_sha256: Hash
    transactions_member: str
    nodes_member: str
    metadata_member: str

    @model_validator(mode="after")
    def validate_paths(self) -> Self:
        repo_path(self.archive_path)
        for name in (self.transactions_member, self.nodes_member, self.metadata_member):
            path = PurePosixPath(name)
            if (
                path.is_absolute()
                or ".." in path.parts
                or "\\" in name
                or PureWindowsPath(name).drive
            ):
                raise ValueError("unsafe archive member path")
        if len({self.transactions_member, self.nodes_member, self.metadata_member}) != 3:
            raise ValueError("selected member names must be unique")
        return self


class AuditConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: Literal["dataset-audit.v1"]
    sources: tuple[SourceConfig, ...] = Field(min_length=1)
    observation_start: AwareDatetime
    tick_seconds: int = Field(gt=0)
    snapshot_ticks: tuple[int, ...]
    window_ticks: tuple[int, ...]
    primary_alert_budget: int = Field(gt=0)
    diagnostic_alert_budgets: tuple[int, ...]
    temporal_probe_cutoff: int = Field(ge=0)
    temporal_probe_embargo: int = Field(ge=0)
    stream_prefix_rows: tuple[int, ...]
    stream_timeout_seconds: int = Field(gt=0)
    llm_mode: Literal["OFF"]
    training_mode: Literal["ASSESS_ONLY"]
    network_allowed: Literal[False]

    @model_validator(mode="after")
    def validate_protocol(self) -> Self:
        if len({s.source_id for s in self.sources}) != len(self.sources):
            raise ValueError("duplicate source IDs")
        for values in (
            self.snapshot_ticks,
            self.window_ticks,
            self.diagnostic_alert_budgets,
            self.stream_prefix_rows,
        ):
            if not values or any(v <= 0 for v in values) or tuple(sorted(set(values))) != values:
                raise ValueError("protocol lists must be positive, unique, increasing")
        return self


def _write_json(path: Path, payload: dict[str, object]) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, sort_keys=True, allow_nan=False, ensure_ascii=False)
        stream.write("\n")


def _git(*args: str, cwd: Path = ROOT) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)
    return result.stdout.strip()


def code_identity() -> dict[str, object]:
    paths = [
        *sorted((ROOT / "research").glob("*.py")),
        *sorted((ROOT / "src").rglob("*.py")),
        *sorted((ROOT / "apps/case_api").rglob("*.py")),
        ROOT / "pyproject.toml",
        ROOT / "uv.lock",
    ]
    return {
        "git_sha": _git("rev-parse", "HEAD"),
        "dirty_tree": bool(_git("status", "--porcelain", "--untracked-files=normal")),
        "source_file_hashes": {
            p.relative_to(ROOT).as_posix(): sha256_file(p) for p in paths if p.is_file()
        },
        "history_first_parent": _git(
            "log", "--first-parent", "--format=%H %ad %s", "--date=iso-strict"
        ).splitlines(),
        "tracelab_unmerged": _git(
            "log", "main..origin/feat/tracelab", "--format=%H %ad %s", "--date=iso-strict"
        ).splitlines(),
    }


def read_members(source: SourceConfig) -> dict[str, bytes]:
    path = repo_path(source.archive_path)
    if sha256_file(path) != source.archive_sha256:
        raise ValueError("archive checksum mismatch; canonicalization prohibited")
    selected = {source.transactions_member, source.nodes_member, source.metadata_member}
    with tarfile.open(path, "r:gz") as archive:
        names: set[str] = set()
        chosen = {}
        for member in archive:
            member_path = PurePosixPath(member.name)
            if (
                member_path.is_absolute()
                or ".." in member_path.parts
                or "\\" in member.name
                or PureWindowsPath(member.name).drive
            ):
                raise ValueError("unsafe archive member path")
            if member.name in names:
                raise ValueError(f"duplicate archive member: {member.name}")
            names.add(member.name)
            if member.name in selected:
                if not member.isfile() or member.issym() or member.islnk():
                    raise ValueError("selected member must be regular")
                chosen[member.name] = member
        if set(chosen) != selected:
            raise ValueError("selected archive member missing")
        if sum(m.size for m in chosen.values()) > 32 * 1024 * 1024:
            raise ValueError("selected members exceed 32 MiB quota")
        result = {}
        for name, member in chosen.items():
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError("selected member unreadable")
            with stream:
                result[name] = stream.read()
        return result


def file_record(path: Path, kind: str) -> dict[str, object]:
    record: dict[str, object] = {
        "path": path.relative_to(ROOT).as_posix(),
        "kind": kind,
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "availability": "PRESENT",
    }
    if path.suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.reader(stream)
            header = next(rows, [])
            record.update(
                schema=header,
                schema_sha256=sha256_header(",".join(header)),
                rows=sum(1 for _ in rows),
            )
    elif path.name == "forensic_canvas.json":
        value = json.loads(path.read_text(encoding="utf-8"))
        record["schema"] = list(value) if isinstance(value, dict) else "array"
        record["counts"] = (
            {k: len(v) for k, v in value.items() if isinstance(v, list)}
            if isinstance(value, dict)
            else {"rows": len(value)}
        )
    return record


def asset_inventory(config: AuditConfig) -> AssetInventory:
    sources: list[dict[str, Any]] = []
    for source in config.sources:
        path = repo_path(source.archive_path)
        record: dict[str, Any] = {
            **source.model_dump(),
            "availability": "PRESENT" if path.is_file() else "MISSING",
            "observed_at": datetime.now(UTC).isoformat(),
            "retrieved_at": None,
            "generator_seed": None,
            "generator_config": None,
            "provenance_status": "INCOMPLETE",
            "permitted_uses": [
                "descriptive_graph_analysis",
                "retrospective_account_enrichment_if_labels_valid",
            ],
            "prohibited_uses": [
                "independent_holdout",
                "causal_trace_gold",
                "predictive_label_time",
                "banking_effectiveness",
            ],
        }
        if path.is_file():
            actual = sha256_file(path)
            record.update(
                actual_sha256=actual,
                hash_status="MATCH" if actual == source.archive_sha256 else "MISMATCH",
            )
        manifest = ROOT / "data/manifests" / f"{source.source_id}.json"
        record["project_manifest"] = (
            file_record(manifest, "source_manifest") if manifest.is_file() else None
        )
        record["license_declaration"] = (
            json.loads(manifest.read_text(encoding="utf-8")).get("license")
            if manifest.is_file()
            else None
        )
        sources.append(record)
    assets: list[dict[str, object]] = []
    for directory, kind in (
        ("data/raw/amlsim/sample/outputs", "tiny_fixture"),
        ("data/raw/amlsim/sample/paramFiles", "generator_configuration"),
        ("data/raw/amlsim/sample/distributions", "image_not_observation"),
        ("data/raw/amlbench", "unregistered_upstream_asset"),
    ):
        base = ROOT / directory
        if base.is_dir():
            assets.extend(
                file_record(p, kind)
                for p in sorted(base.rglob("*"))
                if p.is_file() and ".git" not in p.parts
            )
    for rel_path, kind in (
        ("tests/fixtures/forensic_canvas.json", "tiny_case_fixture"),
        ("data/manifests/eval_corpus_gold_cases.json", "evaluation_corpus"),
    ):
        if (ROOT / rel_path).is_file():
            assets.append(file_record(ROOT / rel_path, kind))
    artifact_search: dict[str, object] = {}
    for directory in ("models", "artifacts", "mlruns", "data/processed", "data/derived"):
        base = ROOT / directory
        files = (
            [
                file_record(p, "model_or_run_candidate")
                for p in sorted(base.rglob("*"))
                if p.is_file()
            ]
            if base.is_dir()
            else []
        )
        artifact_search[directory] = {
            "availability": "PRESENT" if files else "NO_LOCAL_EVIDENCE",
            "files": files,
        }
    amlsim_root = ROOT / "data/raw/amlsim"
    nested_amlsim_revision = (
        _git("rev-parse", "HEAD", cwd=amlsim_root) if (amlsim_root / ".git").exists() else None
    )
    return {
        "sources": sources,
        "assets": assets,
        "model_run_search": artifact_search,
        "nested_amlsim_revision": nested_amlsim_revision,
        "label_asset": "nodes.csv inside each configured archive, separate restricted projection",
        "amlbench_payload": "UNREGISTERED_IF_PRESENT_ELSE_MISSING; metadata is not payload evidence",
    }


def canonicalize_rows(
    raw: pl.DataFrame,
    source_id: str,
    member_hash: str,
    observation_start: datetime,
    tick_seconds: int = 1,
) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame, QualityReport, pl.DataFrame]:
    from fincrime.data.adapters import AMLSimSampleAdapter
    from fincrime.data.quality import clean_amlsim_rows

    accepted, quarantine, quality = clean_amlsim_rows(
        raw.select(RAW_COLUMNS), raw_sha256=member_hash, source_id=source_id
    )
    rejected = set(quarantine["row_ordinal"].to_list())
    ordinals = [i for i in range(raw.height) if i not in rejected]
    typed = accepted.with_columns(pl.col("value").cast(pl.Float64), pl.col("time").cast(pl.Int64))
    public = AMLSimSampleAdapter(
        observation_start, timedelta(seconds=tick_seconds), source_id
    ).transactions(typed)
    edge_ids = [f"{source_id}:{member_hash}:{i}" for i in ordinals]
    public = public.with_columns(
        pl.Series("edge_id", edge_ids, dtype=pl.String),
        (pl.lit(source_id + ":") + pl.col("source_id")).alias("source_id"),
        (pl.lit(source_id + ":") + pl.col("target_id")).alias("target_id"),
    )
    row_map = pl.DataFrame(
        {
            "source_id": pl.Series([source_id] * len(ordinals), dtype=pl.String),
            "transaction_member_sha256": pl.Series([member_hash] * len(ordinals), dtype=pl.String),
            "raw_row_ordinal": pl.Series(ordinals, dtype=pl.Int64),
            "canonical_edge_id": pl.Series(edge_ids, dtype=pl.String),
        }
    )
    assert public.height == row_map.height == quality.accepted_rows
    assert public["edge_id"].n_unique() == public.height
    return public, row_map, quarantine, quality, typed


def numeric_profile(series: pl.Series) -> dict[str, object]:
    numeric = series.cast(pl.Float64, strict=False)
    finite = numeric.filter(numeric.is_finite())
    return {
        "rows": len(series),
        "null": series.null_count(),
        "raw_dtype": str(series.dtype),
        "unparseable_non_null": numeric.null_count() - series.null_count(),
        "nonfinite": int((numeric.is_not_null() & ~numeric.is_finite()).sum()),
        "min": finite.min(),
        "max": finite.max(),
        "quantiles": {
            str(q): finite.quantile(q, interpolation="linear") if len(finite) else None
            for q in (0, 0.25, 0.5, 0.75, 0.95, 0.99, 1)
        },
    }


def profile_source(
    source: SourceConfig,
    config: AuditConfig,
    members: dict[str, bytes],
    output: Path,
    envelope: dict[str, object] | None = None,
) -> SourceAuditResult:
    from fincrime.data.artifacts import write_clean_artifact
    from fincrime.data.labels import account_labels

    raw = pl.read_csv(io.BytesIO(members[source.transactions_member]), infer_schema=False)
    nodes = pl.read_csv(io.BytesIO(members[source.nodes_member]), infer_schema=False)
    hashes = {name: sha256(value).hexdigest() for name, value in members.items()}
    tx_hash = hashes[source.transactions_member]
    public, row_map, quarantine, quality, typed = canonicalize_rows(
        raw, source.source_id, tx_hash, config.observation_start, config.tick_seconds
    )
    label_status, label_reason = "ADMITTED", None
    labels = None
    try:
        labels = account_labels(nodes)
        conflicts = (
            labels.group_by("account_id")
            .agg(
                pl.col("is_fraud").n_unique().alias("labels"),
                pl.col("label_provenance").n_unique().alias("times"),
            )
            .filter((pl.col("labels") > 1) | (pl.col("times") > 1))
        )
        if conflicts.height:
            raise ValueError(f"contradictory repeated node labels: {conflicts.height}")
        if nodes["nodeid"].n_unique() != nodes.height:
            raise ValueError("duplicate node IDs; unique population not admitted")
        labels = labels.with_columns(
            (pl.lit(source.source_id + ":") + pl.col("account_id")).alias("account_id")
        )
    except (ValueError, pl.exceptions.PolarsError) as error:
        label_status, label_reason, labels = "BLOCKED", str(error), None
    ids = set(nodes["nodeid"].drop_nulls().to_list()) if "nodeid" in nodes.columns else set()
    endpoints = set(typed["sourceNodeId"]) | set(typed["targetNodeId"])
    pairs = typed.group_by(["sourceNodeId", "targetNodeId"]).len()
    metadata = members[source.metadata_member].decode("utf-8")
    positives = int(labels["is_fraud"].sum()) if labels is not None else None
    metadata_numbers = re.findall(r"(?i)([\d,]+)\s+fraud\s+nodes", metadata)
    profile = {
        "source_id": source.source_id,
        "member_hashes": hashes,
        "raw_schema": dict(zip(raw.columns, map(str, raw.dtypes))),
        "schema_sha256": sha256_header(",".join(raw.columns)),
        "node_schema": dict(zip(nodes.columns, map(str, nodes.dtypes))),
        "member_schema_sha256": {
            source.transactions_member: sha256_header(",".join(raw.columns)),
            source.nodes_member: sha256_header(",".join(nodes.columns)),
        },
        "node_column_profiles": {
            name: numeric_profile(nodes[name])
            for name in ("isFraud", "fraudStep", "init_balance")
            if name in nodes.columns
        },
        "identifier_profiles": {
            name: {
                "rows": raw.height,
                "nulls": raw[name].null_count(),
                "unique": raw[name].n_unique(),
                "blank": int((raw[name].str.strip_chars() == "").sum()),
            }
            for name in ("sourceNodeId", "targetNodeId")
        },
        "input_rows": raw.height,
        "accepted_rows": public.height,
        "rejected_rows": quarantine.height,
        "duplicate_rows": quality.duplicate_rows,
        "node_rows": nodes.height,
        "duplicate_node_ids": nodes.height - len(ids),
        "active_nodes": len(endpoints),
        "isolated_nodes": len(ids - endpoints),
        "orphan_endpoints": len(endpoints - ids),
        "self_loops": typed.filter(pl.col("sourceNodeId") == pl.col("targetNodeId")).height,
        "repeated_pairs": pairs.filter(pl.col("len") > 1).height,
        "extra_pair_edges": public.height - pairs.height,
        "null_counts": {name: raw[name].null_count() for name in raw.columns},
        "amount": numeric_profile(raw["value"]),
        "ticks": numeric_profile(raw["time"]),
        "tick_frequency": typed.group_by("time").len().sort("time").to_dicts(),
        "ticks_nondecreasing": typed["time"].is_sorted(),
        "label_admission": {"status": label_status, "reason": label_reason},
        "positives": positives,
        "prevalence": positives / nodes.height if positives is not None and nodes.height else None,
        "label_fraudstep_crosstab": nodes.group_by(["isFraud", "fraudStep"])
        .len()
        .sort(["isFraud", "fraudStep"])
        .to_dicts()
        if {"isFraud", "fraudStep"} <= set(nodes.columns)
        else [],
        "positive_unknown_fraudstep": nodes.filter(
            (pl.col("isFraud") == "1") & (pl.col("fraudStep") == "-1")
        ).height
        if labels is not None
        else None,
        "metadata_text": metadata,
        "metadata_fraud_numbers": metadata_numbers,
        "metadata_discrepancy": {
            "observed_positive_nodes": positives,
            "declared_numbers": metadata_numbers,
            "mismatch": int(metadata_numbers[0].replace(",", "")) != positives
            if metadata_numbers and positives is not None
            else None,
            "raw_metadata_preserved": True,
        },
        "init_balance": numeric_profile(nodes["init_balance"])
        if "init_balance" in nodes.columns
        else None,
        "limitations": LIMITATIONS,
    }
    output.mkdir()
    manifest = write_clean_artifact(
        public,
        output / "public-transactions.parquet",
        source.source_id,
        tx_hash,
        "AMLSimSampleAdapter+audit-lineage",
        "dataset-audit.v1",
        quality,
        (
            ("archive_sha256", source.archive_sha256),
            ("edge_identity", "source:member_sha256:raw_ordinal"),
            ("observation_start", config.observation_start.isoformat()),
            ("tick_seconds", str(config.tick_seconds)),
        ),
    )
    row_map.write_parquet(output / "row-map.parquet")
    quarantine.write_parquet(output / "quarantine.parquet")
    nodes.write_parquet(output / "nodes-restricted.parquet")
    if labels is not None:
        labels.write_parquet(output / "account-labels.parquet")
    _write_json(output / "quality.json", quality.model_dump(mode="json"))
    _write_json(output / "lineage.json", manifest.model_dump(mode="json"))
    _write_json(output / "profile.json", {**(envelope or {}), **profile})
    return {
        "profile": profile,
        "raw": raw,
        "nodes": nodes,
        "public": public,
        "typed": typed,
        "labels": labels,
        "row_map": row_map,
        "output": output,
    }


def eligibility_for(
    source_id: str,
    public: pl.DataFrame,
    typed: pl.DataFrame,
    labels: pl.DataFrame | None,
    config: AuditConfig,
) -> dict[str, object]:
    from fincrime.data.splits import audit_temporal_evidence

    cutoff = config.temporal_probe_cutoff
    before = public.filter(typed["time"] <= cutoff)
    after = public.filter(typed["time"] > cutoff + config.temporal_probe_embargo)

    def _entities(frame: pl.DataFrame) -> set[str]:
        return set(frame["source_id"]) | set(frame["target_id"])

    split = audit_temporal_evidence(
        source_id,
        typed["time"],
        cutoff,
        config.temporal_probe_embargo,
        _entities(before),
        _entities(after),
        set(before["edge_id"]),
        set(after["edge_id"]),
    )
    split_summary = {
        k: v
        for k, v in split.model_dump(mode="json").items()
        if k not in ("entity_overlap", "edge_overlap", "embargo_violations")
    }
    for name in ("entity_overlap", "edge_overlap", "embargo_violations"):
        values = getattr(split, name)
        split_summary[name + "_count"] = len(values)
        split_summary[name + "_sha256"] = sha256(json.dumps(values).encode()).hexdigest()
        if name in ("entity_overlap", "edge_overlap"):
            split_summary[name + "_id_hashes"] = [
                sha256(value.encode()).hexdigest() for value in values
            ]
    return {
        "source_id": source_id,
        "status": "ASSESSED",
        "grain": "account at observation cutoff",
        "training_executed": False,
        "release_eligible": False,
        "research_verdict": "NO-GO",
        "split_evidence": split_summary,
        "uses": {
            "descriptive_graph_analysis": {
                "verdict": "GO" if public.height else "NOT_EVALUABLE",
                "reason": "valid canonical rows" if public.height else "empty observations",
            },
            "retrospective_account_enrichment": {
                "verdict": "GO" if labels is not None and labels.height else "BLOCKED",
                "reason": "eventual synthetic involvement only; not causal/predictive",
            },
            "temporal_detection_generalisation": {
                "verdict": "BLOCKED",
                "reason": "label availability unverified; current entity-disjoint split evidence "
                + str(split.verdict),
            },
            "unseen_generator_generalisation": {
                "verdict": "NOT_EVALUABLE",
                "reason": "independent generator seed/config missing",
            },
            "learned_trace_evaluation": {
                "verdict": "NOT_EVALUABLE",
                "reason": "independent tri-state TraceGoldManifest missing",
            },
            "live_ai_quality": {
                "verdict": "OFF",
                "reason": "provider disabled; corpus integrity assessed separately",
            },
        },
        "limitations": [
            *LIMITATIONS,
            "Entity overlap violates current contract, not proof every continuous-ledger policy leaks.",
        ],
    }


def cross_source_overlap(results: dict[str, SourceAuditResult]) -> dict[str, object]:
    from itertools import combinations

    rows = []
    for (left_id, left), (right_id, right) in combinations(results.items(), 2):
        a, b = left["nodes"], right["nodes"]
        common = a.join(b, on="nodeid", how="inner", suffix="_right")
        tx_a, tx_b = (
            set(left["raw"].select(RAW_COLUMNS).iter_rows()),
            set(right["raw"].select(RAW_COLUMNS).iter_rows()),
        )
        rows.append(
            {
                "left": left_id,
                "right": right_id,
                "shared_raw_ids": common.height,
                "left_nodes": a.height,
                "right_nodes": b.height,
                "same_init_balance": common.filter(
                    pl.col("init_balance") == pl.col("init_balance_right")
                ).height,
                "label_disagreement": common.filter(
                    pl.col("isFraud") != pl.col("isFraud_right")
                ).height,
                "identical_transaction_tuples": len(tx_a & tx_b),
                "left_unique_tuples": len(tx_a),
                "right_unique_tuples": len(tx_b),
            }
        )
    return {
        "pairs": rows,
        "unit": "exact raw string tuples before namespace; not independent transactions",
        "independent_holdout": False,
    }


def decision_records(profiles: dict[str, dict[str, object]]) -> list[dict[str, object]]:
    invalid = sum(_as_int(p["rejected_rows"]) for p in profiles.values())
    proposals = [
        (
            "P1",
            "Data Engineer",
            "Clean lại transaction hàng loạt",
            "DO_NEXT" if invalid else "NOT_JUSTIFIED",
            "Quarantine có locator nếu phát hiện invalid; giữ duplicates/outliers và raw.",
            "Quality gate và count reconciliation",
            "accepted + rejected = input; raw không thay đổi",
            "Giữ chất lượng mà không mất lineage",
        ),
        (
            "P0",
            "Data Scientist",
            "Tự động sửa nhãn/mốc thời gian",
            "BLOCKED",
            "Cần source-authoritative evidence hoặc independent adjudication; mixed metadata 1803 khác labels 1804.",
            "Label revision mới có reviewer/rationale; giữ revision cũ",
            "Không gán fraudStep=-1 thành thời gian 0",
            "Tránh label leakage và sửa gold tùy ý",
        ),
        (
            "P1",
            "Data Scientist",
            "Mở rộng khai thác features analysis-only",
            "DO_NEXT",
            "Đã đo window/distinct counterparties/uncapped ratio; chọn hypothesis từ coverage và error clusters.",
            "Descriptive evidence; admitted protocol trước promotion",
            "Per-cohort denominators và independent evaluation trước serving",
            "Định lượng signal chưa dùng và saturation",
        ),
        (
            "P0",
            "AI Engineer",
            "Sửa corpus loader trước AI benchmark",
            "DO_NEXT",
            "Rà populate_corpus_fixtures graphEdges/traceEdgeIds, seed/endpoints và conflict handling.",
            "Reread main và unmerged TraceLab; không tự merge",
            "11 declared edges phải được consumer nạp đúng; lỗi không bị swallow",
            "Khôi phục graph evidence thật cho benchmark",
        ),
        (
            "P1",
            "AI Engineer",
            "Sửa causal tracing",
            "DO_NEXT",
            "Review TraceLab trước sửa generate_candidates; neighbourhood discovery không phải causal flow.",
            "Temporal path contract; independent edge gold cho recall",
            "Outgoing-before-incoming bị loại",
            "Không trình bày reverse-time path như causal-valid",
        ),
        (
            "P1",
            "Data Scientist",
            "Train Logistic/LightGBM",
            "BLOCKED",
            "Run ASSESS_ONLY; chưa có split/label availability evidence được phê duyệt.",
            "Approved split, label timing, frozen feature/source hashes",
            "Admitted train/validation/calibration/test; sealed test và báo P@100/recall",
            "Tạo baseline đo được thay vì metric leakage",
        ),
        (
            "P2",
            "Data Scientist",
            "Đánh giá nhu cầu mô hình nâng cao ngoài phạm vi hiện tại",
            "NOT_JUSTIFIED",
            "Chưa có tabular residual evidence hoặc independent trace truth.",
            "Independent data protocol, tabular error clusters; edge truth riêng",
            "Chứng minh gain trên admitted comparison",
            "Tránh complexity trước data validity",
        ),
        (
            "P1",
            "AI Engineer",
            "Auto-ingest analyst feedback thành labels",
            "BLOCKED",
            "Feedback/pins không tự là gold; có selection/confirmation bias.",
            "Snapshot association/adjudication/version/reviewer",
            "Approved label revision; pinned evidence không đồng nghĩa suspiciousness",
            "Ngăn feedback contamination",
        ),
        (
            "P2",
            "Data Engineer",
            "Tải toàn bộ AMLBench hoặc dựng infra mới",
            "NOT_JUSTIFIED",
            "Phạm vi local/offline; dữ liệu hiện tại còn evidence gaps chưa giải.",
            "Evidence gap không giải bằng assets local và acquisition được duyệt",
            "Config/provenance/capacity mới trước acquisition",
            "Không phát sinh chi phí/infra không cần thiết",
        ),
    ]
    refs = [f"{sid}/quality.json" for sid in profiles]
    return [
        {
            "priority": p,
            "owner": owner,
            "proposed_change": change,
            "decision": decision,
            "status": "ASSESSED",
            "reason": reason,
            "prerequisite": prerequisite,
            "acceptance_check": check,
            "expected_observable_benefit": benefit,
            "evidence_refs": refs
            if i == 0
            else ["consumption.json"]
            if i in (3, 4, 7)
            else [f"{sid}/analysis.json" for sid in profiles]
            if i == 2
            else [f"{sid}/profile.json" for sid in profiles]
            if i == 1
            else ["source-inventory.json"]
            if i == 8
            else [f"{sid}/eligibility.json" for sid in profiles],
        }
        for i, (p, owner, change, decision, reason, prerequisite, check, benefit) in enumerate(
            proposals
        )
    ]


def training_readiness(output: Path, profiles: dict[str, dict[str, object]]) -> dict[str, object]:
    return {
        "status": "BLOCKED",
        "training_executed": False,
        "release_eligible": False,
        "model_artifact": None,
        "trace_report": None,
        "eligibility_hashes": {
            sid: sha256_file(output / sid / "eligibility.json") for sid in profiles
        },
        "failed_prerequisites": [
            "approved independent split protocol",
            "label availability semantics",
            "independent generator seed/config evidence",
            "independent tri-state trace gold",
            "approved frozen TrainingRunSpec with real source/split/feature hashes",
        ],
        "experiment_contract": {
            "grain": "account-level triage",
            "primary_metric": "precision_at_k",
            "primary_k": 100,
            "features": [
                "in_degree",
                "out_degree",
                "incoming_amount",
                "outgoing_amount",
                "pass_through_ratio",
            ],
            "apis": ["fit_logistic", "fit_lightgbm", "predict_scores"],
            "model_order": ["Logistic", "LightGBM"],
            "seeds": [11, 23, 37, 53, 71],
            "hyperparameter_search": False,
            "split": "train/validation/calibration/test frozen before fit; transforms fit only train, calibrator only calibration",
            "report": [
                "N",
                "positives",
                "effective_k",
                "precision",
                "recall",
                "missed positives",
                "average precision (pr_auc API)",
                "Brier only calibrated probabilities",
                "cohort denominators",
                "runtime",
            ],
            "sealed_test": "no reuse after error-analysis-driven selection",
            "promotion_decision": "seed-stability gate only, not independence",
            "state_guard": "No TRACE_EVALUATED or RESEARCH_RELEASE without real independent trace report",
        },
    }


def render_report(
    output: Path,
    inventory: AssetInventory,
    profiles: dict[str, dict[str, object]],
    consumption: dict[str, object],
    replay: dict[str, object],
    decisions: list[dict[str, object]],
    status: str,
) -> None:
    del inventory
    lines = [
        "# Audit khai thác dataset — bằng chứng local",
        "",
        f"**execution_status: {status} | research_verdict: NO-GO | recommended_action: sửa tính hợp lệ evaluation trước training.**",
        "",
        "Audit hoàn tất không đồng nghĩa benchmark được phép chạy. Không train, không live LLM, không DB, không tải dữ liệu.",
        "",
        "## Tài sản và mức trưởng thành",
        "",
        "| Tài sản | Bằng chứng / mức trưởng thành |",
        "|---|---|",
        "| Data/graph/features | Quality→canonical→PIT graph→account features đã chạy trên toàn bộ ba nguồn nếu availability đủ. |",
        "| Training | APIs có sẵn; baseline config dùng hash mẫu. Không tìm thấy artifact chỉ trong phạm vi inventory; không suy chưa ai train ở máy khác. |",
        "| Persistence | PostgreSQL repositories đã có trong history; không đề xuất xây lại. Audit chỉ dùng in-memory. |",
        "| Corpus/AI | Xem consumption.json: graph hydration và fail-closed smoke, không suy mock status là reasoning quality. |",
        "| TraceLab | Unmerged history ghi trong code-identity.json; không chứng nhận compatibility/correctness hay tự merge. |",
        "",
        "## Dữ kiện dataset",
        "",
        "| Nguồn | Transactions | Nodes | Positives | Duplicate rows giữ nguyên | Positive fraudStep=-1 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for sid, p in profiles.items():
        lines.append(
            f"| {sid} | {p['input_rows']} | {p['node_rows']} | {p['positives']} | {p['duplicate_rows']} | {p['positive_unknown_fraudstep']} |"
        )
    lines += [
        "",
        f"Tổng rows vật lý đã audit: **{sum(_as_int(p['input_rows']) for p in profiles.values()):,}**; không phải giao dịch/khách hàng độc lập.",
        "Mỗi source có profile.json, quality.json, lineage.json và row-map.parquet. Nhãn/init_balance ở restricted output, không nằm trong public projection.",
        "cross-source-overlap.json giữ overlap trước namespace; namespace chỉ ngăn collision, không tạo independence.",
        "Mixed metadata 1.803 và labels 1.804 được giữ nguyên và đối chiếu trong profile, không auto-relabel.",
        "",
        "## Tính hợp lệ nhãn và split",
        "",
        "| Nguồn | Gate cutoff100/embargo0 | Entity overlap |",
        "|---|---|---:|",
    ]
    for sid in profiles:
        gate = json.loads((output / sid / "eligibility.json").read_text(encoding="utf-8"))[
            "split_evidence"
        ]
        lines.append(f"| {sid} | {gate['verdict']} | {gate['entity_overlap_count']} |")
    lines += [
        "",
        "Nhãn là eventual synthetic account involvement, không phải transaction/path gold hoặc thời điểm label availability.",
        "Entity overlap vi phạm contract hiện tại; không chứng minh mọi seen-account temporal policy đều bất khả thi. Không chọn lại split theo metric.",
        "",
        "## EDA và cơ hội",
        "",
        "Các bảng graph-profile, feature-profile, temporal-profile, diagnostic-signals, cohort-opportunities, rankings/error/PSI được ghi riêng theo source.",
        "Degree là transaction-edge degree; distinct counterparties là signal khác. Window10/30 tính theo ticks, không theo giờ/ngày ngân hàng.",
        "Rankings là descriptive retrieval baseline trên synthetic labels; không phải quy tắc AML sản phẩm và không có Brier/calibration giả.",
        "Các snapshot dùng toàn bộ account cohort, gồm isolate; full-period labels trong slices không phải early prediction.",
        "PSI fit trên cutoff75; coverage ngoài support phải được báo, không auto-retrain ở PSI>=0.1.",
    ]
    for sid in profiles:
        analysis_path = output / sid / "analysis.json"
        if analysis_path.is_file():
            analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
            lines += [
                "",
                f"### {sid}",
                "",
                f"Evidence: [{sid}/analysis.json]({sid}/analysis.json).",
            ]
            ranks = (analysis.get("ranking") or {}).get("signals", {})
            if ranks:
                ranked = sorted(
                    ((name, budgets["100"]) for name, budgets in ranks.items() if "100" in budgets),
                    key=lambda item: (-(item[1]["precision"] or 0), item[0]),
                )
                lines += [
                    "",
                    "Toàn bộ signals tại K=100 (K=50/200 trong ranking.json):",
                    "",
                    "| Signal | N | Positives | effective K | Selected + | Precision | Recall | Missed + | Enrichment |",
                    "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
                ]

                def metric(value: object) -> str:
                    return (
                        "N/A"
                        if value is None
                        else f"{value:.6g}"
                        if isinstance(value, float)
                        else str(value)
                    )

                for name, r in ranked:
                    lines.append(
                        "| "
                        + name
                        + " | "
                        + " | ".join(
                            metric(r.get(k))
                            for k in (
                                "n",
                                "positives",
                                "effective_k",
                                "selected_positives",
                                "precision",
                                "recall",
                                "missed_positives",
                                "enrichment",
                            )
                        )
                        + " |"
                    )
            feature = analysis.get("feature-profile", {})
            lines += [
                "",
                "Feature profile và redundancy:",
                "",
                "```json",
                json.dumps(
                    {k: v for k, v in feature.items() if k != "features"},
                    ensure_ascii=False,
                    indent=2,
                ),
                "```",
            ]
            errors = analysis.get("error-analysis") or {}
            lines += [
                "",
                "Error clusters (synthetic labels, không phải adjudication):",
                json.dumps(errors.get("cluster_counts", {}), ensure_ascii=False),
            ]
            psi = analysis.get("psi-drift", {}).get("features", {})
            lines += [
                "",
                "| PSI feature | Coverage | Tail fraction | PSI | Reason |",
                "|---|---:|---:|---:|---|",
            ]
            for name, p in psi.items():
                lines.append(
                    f"| {name} | {p.get('range_coverage')} | {p.get('tail_fraction')} | {p.get('psi')} | {p.get('reason')} |"
                )
    corpus_raw = consumption.get("corpus")
    corpus = corpus_raw if isinstance(corpus_raw, dict) else {}
    smoke_raw = consumption.get("dataset_to_case_smoke")
    smoke = smoke_raw if isinstance(smoke_raw, dict) else {}
    lines += [
        "",
        "### Consumer evidence",
        f"Corpus declared edges={corpus.get('declared_edges')}; loaded={corpus.get('loaded_edges')}; verdict={corpus.get('graph_corpus_verdict')}.",
        f"Case fixtures={smoke.get('total_cases_generated')}; evidence={smoke.get('total_evidence_generated')}.",
        "",
        "| Source | Prefix | Status | Accounts | Mismatches | Online seconds | Events/s |",
        "|---|---:|---|---:|---:|---:|---:|",
    ]
    replay_sources = replay.get("sources")
    if isinstance(replay_sources, dict):
        for sid, source in replay_sources.items():
            if not isinstance(source, dict):
                continue
            prefixes = source.get("prefixes")
            if not isinstance(prefixes, list):
                continue
            for prefix in prefixes:
                if not isinstance(prefix, dict):
                    continue
                perf_raw = prefix.get("performance")
                perf = perf_raw if isinstance(perf_raw, dict) else {}
                lines.append(
                    f"| {sid} | {prefix.get('prefix')} | {prefix.get('status')} | {prefix.get('involved_accounts_count')} | {prefix.get('mismatches_count')} | {perf.get('online_elapsed_seconds')} | {perf.get('throughput_events_per_second')} |"
                )
    lines += [
        "",
        "## Consumption và scaling",
        "",
        "Chi tiết tái lập: [consumption.json](consumption.json), [replay.json](replay.json), [resource.json](resource.json).",
        "Case fixtures là bounded incident neighbourhood depth≤2/max20 edges, không phải causal laundering path.",
        "Evidence chỉ mô tả amount/time quan sát; không dùng labels/fraudStep/risk giả. Identity confidence chỉ là exact synthetic ID equality.",
        "Fail-closed AI_UNAVAILABLE/INSUFFICIENT_EVIDENCE là boundary check, không phải reasoning-quality score.",
        "Semantic review là draft; không tự duyệt gold. Live AI NOT_RUN.",
        "Replay kiểm tra toàn bộ accounts trong từng prefix100/1000/5000, không claim throughput toàn356k hay trained-model serving parity.",
        "",
        "## Quyết định xếp thứ tự",
        "",
        "| Ưu tiên | Owner | Hành động | Quyết định | Điều kiện / acceptance |",
        "|---|---|---|---|---|",
    ]
    for d in decisions:
        lines.append(
            f"| {d['priority']} | {d['owner']} | {d['proposed_change']} | {d['decision']} | {d['acceptance_check']} |"
        )
    lines += [
        "",
        "## Bằng chứng và giới hạn",
        "",
        "inventory.json được ghi cuối làm completion marker, chứa SHA-256 mọi artifact khác, không hash vòng chính nó. Exclusive-create không phải crash-atomic.",
        "source-inventory.json phân biệt observed_at và retrieved_at=null; license declaration không thay acquisition/generator provenance.",
        "Source hashes, config hash, git SHA, dirty flag và source-file hashes ghi trong envelopes/code-identity.json.",
        "Parquet và row-level examples là restricted local outputs, bị gitignore; không tự commit/upload.",
        "Không có independent trace truth, production feedback hoặc domain labels để suy hiệu quả AML tại ngân hàng Việt Nam.",
        "",
        "## Vòng lặp bàn giao",
        "",
        "Dữ liệu/error mới → source/label revision mới → eligibility → descriptive baseline → hypothesis → admitted experiment nếu đủ điều kiện → frozen evaluation → decision.",
        "Không overwrite revision cũ; run tiếp phải có output ID do người thực thi cung cấp. Không scheduler/crawler/auto-retrain.",
    ]
    with (output / "report.md").open("x", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")


def run_audit(config_path: Path, output_dir: Path) -> int:
    try:
        config_path = repo_path(config_path)
        output = repo_path(output_dir)
        if output.exists():
            raise FileExistsError("output directory already exists; no writes performed")
        config = AuditConfig.model_validate_json(config_path.read_text(encoding="utf-8"))
        identity = code_identity()
        assets = asset_inventory(config)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"audit configuration/output error: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    output.mkdir(parents=True, exist_ok=False)
    common = {
        "schema_version": config.schema_version,
        "run_id": output.name,
        "git_sha": identity["git_sha"],
        "config_sha256": sha256_file(config_path),
        "source_hashes": {s["source_id"]: s.get("actual_sha256") for s in assets["sources"]},
        "status": "COMPLETE",
        "reason": None,
        "limitations": LIMITATIONS,
    }

    def emit(name: str, data: dict[str, object]) -> None:
        _write_json(output / name, {**common, **data})

    try:
        emit("code-identity.json", identity)
        members_by_source: dict[str, dict[str, bytes]] = {}
        blocked: dict[str, dict[str, str]] = {}
        for source in config.sources:
            try:
                members_by_source[source.source_id] = read_members(source)
            except Exception as error:  # noqa: BLE001
                blocked[source.source_id] = {
                    "status": "BLOCKED",
                    "reason": f"{type(error).__name__}: {error}",
                }
        from fincrime.data.capacity import capacity_decision

        member_bytes = sum(len(b) for m in members_by_source.values() for b in m.values())
        capacity = capacity_decision(
            disk_free_bytes=shutil.disk_usage(ROOT).free,
            archive_bytes=0,
            extraction_bytes=0,
            processed_bytes=5 * member_bytes,
            temporary_bytes=2 * member_bytes,
            safety_headroom_bytes=1024**3,
        )
        emit(
            "resource.json",
            {
                **capacity.model_dump(mode="json"),
                "selected_member_bytes": member_bytes,
                "memory": None,
                "memory_status": "UNMEASURED",
                "device": "CPU",
            },
        )
        results: dict[str, SourceAuditResult] = {}
        if capacity.status == "READY":
            for source in config.sources:
                if source.source_id not in members_by_source:
                    continue
                try:
                    result = profile_source(
                        source,
                        config,
                        members_by_source.pop(source.source_id),
                        output / source.source_id,
                        common,
                    )
                    results[source.source_id] = result
                    emit(
                        f"{source.source_id}/eligibility.json",
                        eligibility_for(
                            source.source_id,
                            result["public"],
                            result["typed"],
                            result["labels"],
                            config,
                        ),
                    )
                except Exception as error:  # noqa: BLE001
                    blocked[source.source_id] = {
                        "status": "BLOCKED",
                        "reason": f"{type(error).__name__}: {error}",
                    }
        else:
            for source in config.sources:
                blocked[source.source_id] = {"status": "BLOCKED", "reason": "SKIPPED_BY_RESOURCE"}
        emit(
            "source-status.json",
            {
                "sources": {
                    s.source_id: blocked.get(s.source_id, {"status": "COMPLETE", "reason": None})
                    for s in config.sources
                }
            },
        )
        for source_record in assets["sources"]:
            source_record["audit"] = blocked.get(
                source_record["source_id"], {"status": "COMPLETE", "reason": None}
            )
        emit("source-inventory.json", dict(assets))
        emit("cross-source-overlap.json", cross_source_overlap(results))
        settings = config.model_dump(mode="json")
        settings.update(output_dir=str(output), repo_root=str(ROOT))
        lanes_failed: dict[str, str] = {}
        for sid, result in results.items():
            try:
                from research.dataset_analysis import analyze_source

                analysis = analyze_source(result["public"], result["nodes"], sid, settings)
                if not analysis.get("verification_passed", False):
                    lanes_failed[f"analysis:{sid}"] = "analysis invariant verification failed"
                emit(f"{sid}/analysis.json", analysis)
                for name, table in analysis.items():
                    if isinstance(table, (dict, list)) and re.fullmatch(r"[a-zA-Z0-9_-]+", name):
                        emit(f"{sid}/{name.replace('_', '-')}.json", {"data": table})
            except Exception as error:  # noqa: BLE001
                lanes_failed[f"analysis:{sid}"] = f"{type(error).__name__}: {error}"
        source_paths = {sid: result["output"] for sid, result in results.items()}
        try:
            from research.dataset_consumption import audit_consumption

            consumption = audit_consumption(settings, source_paths)
            if not consumption.get("verification_passed", False):
                lanes_failed["consumption"] = "consumption verification failed"
        except Exception as error:  # noqa: BLE001
            err_reason = f"{type(error).__name__}: {error}"
            consumption = {"status": "BLOCKED", "reason": err_reason}
            lanes_failed["consumption"] = err_reason
        emit("consumption.json", consumption)
        try:
            from research.dataset_replay import audit_replay

            replay = audit_replay(settings, source_paths)
            if not replay.get("verification_passed", False):
                lanes_failed["replay"] = "replay verification failed"
        except Exception as error:  # noqa: BLE001
            err_reason = f"{type(error).__name__}: {error}"
            replay = {"status": "BLOCKED", "reason": err_reason}
            lanes_failed["replay"] = err_reason
        emit("replay.json", replay)
        profiles = {sid: r["profile"] for sid, r in results.items()}
        readiness = training_readiness(output, profiles)
        emit("training-readiness.json", readiness)
        decisions = decision_records(profiles)
        emit("decisions.json", {"decisions": decisions})
        status = (
            "COMPLETE"
            if not blocked and not lanes_failed and len(results) == len(config.sources)
            else "INCOMPLETE"
        )
        render_report(output, assets, profiles, consumption, replay, decisions, status)
        hashes = {
            p.relative_to(output).as_posix(): sha256_file(p)
            for p in sorted(output.rglob("*"))
            if p.is_file()
        }
        emit(
            "inventory.json",
            {
                "status": status,
                "execution_status": status,
                "research_verdict": "NO-GO",
                "recommended_action": "repair evaluation integrity before admitted training",
                "blocked_sources": blocked,
                "failed_lanes": lanes_failed,
                "artifacts": hashes,
                "training_executed": False,
                "release_eligible": False,
                "model_artifact": None,
            },
        )
        print(
            json.dumps(
                {
                    "output": str(output_dir),
                    "execution_status": status,
                    "research_verdict": "NO-GO",
                    "sources_completed": len(results),
                    "failed_lanes": lanes_failed,
                    "blocked_sources": blocked,
                }
            )
        )
        return 0 if status == "COMPLETE" else 2
    except Exception as error:  # noqa: BLE001
        print(
            f"audit execution error (no completion marker): {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    return run_audit(args.config, args.output)


if __name__ == "__main__":
    raise SystemExit(main())
