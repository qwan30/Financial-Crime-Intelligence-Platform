from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from fincrime.contracts.manifests import SplitManifest
from fincrime.data.provenance import NonBlank


@dataclass(frozen=True)
class CaseRecord:
    case_id: str
    typology: str
    generator_seed: int
    entity_ids: frozenset[str]
    edge_ids: frozenset[str]


class OverlapReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    entity_overlap: tuple[str, ...]
    edge_overlap: tuple[str, ...]
    generator_seed_overlap: tuple[int, ...]
    pairwise_entity_overlap: tuple[str, ...] = ()
    pairwise_edge_overlap: tuple[str, ...] = ()
    pairwise_generator_seed_overlap: tuple[str, ...] = ()
    case_id_overlap: tuple[str, ...] = ()


def audit_split_overlap(
    records: Mapping[str, CaseRecord], manifest: SplitManifest
) -> OverlapReport:
    """Audit train cases against all non-train tracks for leakage and overlap."""
    train_ids = manifest.train_case_ids
    non_train_ids = (
        manifest.validation_case_ids
        + manifest.calibration_case_ids
        + manifest.temporal_test_case_ids
        + manifest.heldout_typology_case_ids
        + manifest.unseen_generator_case_ids
    )

    for case_id in (*train_ids, *non_train_ids):
        if case_id not in records:
            raise KeyError(
                f"Case record '{case_id}' specified in manifest was not found in records"
            )
        record = records[case_id]
        if record.case_id != case_id:
            raise ValueError(
                f"Manifest case ID '{case_id}' does not match CaseRecord.case_id '{record.case_id}'"
            )

    train_records = [records[cid] for cid in train_ids]
    non_train_records = [records[cid] for cid in non_train_ids]

    tracks = {
        "train": [records[cid] for cid in train_ids],
        "validation": [records[cid] for cid in manifest.validation_case_ids],
        "calibration": [records[cid] for cid in manifest.calibration_case_ids],
        "temporal_test": [records[cid] for cid in manifest.temporal_test_case_ids],
        "heldout_typology": [records[cid] for cid in manifest.heldout_typology_case_ids],
        "unseen_generator": [records[cid] for cid in manifest.unseen_generator_case_ids],
    }

    train_entities = (
        set().union(*(item.entity_ids for item in train_records)) if train_records else set()
    )
    non_train_entities = (
        set().union(*(item.entity_ids for item in non_train_records))
        if non_train_records
        else set()
    )

    train_edges = (
        set().union(*(item.edge_ids for item in train_records)) if train_records else set()
    )
    non_train_edges = (
        set().union(*(item.edge_ids for item in non_train_records)) if non_train_records else set()
    )

    train_seeds = {item.generator_seed for item in train_records}
    non_train_seeds = {item.generator_seed for item in non_train_records}

    pairwise_entity_overlap: list[str] = []
    pairwise_edge_overlap: list[str] = []
    pairwise_generator_seed_overlap: list[str] = []
    case_id_overlap: list[str] = []
    track_items = tuple(tracks.items())
    for index, (left_name, left_records) in enumerate(track_items):
        left_entities = set().union(*(item.entity_ids for item in left_records)) if left_records else set()
        left_edges = set().union(*(item.edge_ids for item in left_records)) if left_records else set()
        left_seeds = {item.generator_seed for item in left_records}
        for right_name, right_records in track_items[index + 1 :]:
            shared_case_ids = {item.case_id for item in left_records} & {
                item.case_id for item in right_records
            }
            case_id_overlap.extend(
                f"{left_name}|{right_name}|{value}" for value in sorted(shared_case_ids)
            )
            right_entities = set().union(*(item.entity_ids for item in right_records)) if right_records else set()
            right_edges = set().union(*(item.edge_ids for item in right_records)) if right_records else set()
            right_seeds = {item.generator_seed for item in right_records}
            pairwise_entity_overlap.extend(
                f"{left_name}|{right_name}|{value}" for value in sorted(left_entities & right_entities)
            )
            pairwise_edge_overlap.extend(
                f"{left_name}|{right_name}|{value}" for value in sorted(left_edges & right_edges)
            )
            pairwise_generator_seed_overlap.extend(
                f"{left_name}|{right_name}|{value}" for value in sorted(left_seeds & right_seeds)
            )

    return OverlapReport(
        entity_overlap=tuple(sorted(train_entities & non_train_entities)),
        edge_overlap=tuple(sorted(train_edges & non_train_edges)),
        generator_seed_overlap=tuple(sorted(train_seeds & non_train_seeds)),
        pairwise_entity_overlap=tuple(pairwise_entity_overlap),
        pairwise_edge_overlap=tuple(pairwise_edge_overlap),
        pairwise_generator_seed_overlap=tuple(pairwise_generator_seed_overlap),
        case_id_overlap=tuple(case_id_overlap),
    )


def assert_split_safe(report: OverlapReport) -> None:
    """Assert that an overlap report contains no entity, edge, or seed leakage."""
    if report.entity_overlap:
        raise ValueError(f"entity overlap: {report.entity_overlap}")
    if report.edge_overlap:
        raise ValueError(f"edge overlap: {report.edge_overlap}")
    if report.generator_seed_overlap:
        raise ValueError(f"generator seed overlap: {report.generator_seed_overlap}")
    if report.pairwise_entity_overlap:
        raise ValueError(f"pairwise entity overlap: {report.pairwise_entity_overlap}")
    if report.pairwise_edge_overlap:
        raise ValueError(f"pairwise edge overlap: {report.pairwise_edge_overlap}")
    if report.pairwise_generator_seed_overlap:
        raise ValueError(
            f"pairwise generator seed overlap: {report.pairwise_generator_seed_overlap}"
        )
    if report.case_id_overlap:
        raise ValueError(f"case ID overlap: {report.case_id_overlap}")


class SplitVerdict(StrEnum):
    SAFE = "SAFE"
    NOT_EVALUABLE = "NOT_EVALUABLE"
    BLOCKED_DATA = "BLOCKED_DATA"


class SplitEvidence(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source_id: NonBlank
    verdict: SplitVerdict
    cutoff_tick: int
    embargo_ticks: int = Field(ge=0)
    entity_overlap: tuple[str, ...] = ()
    edge_overlap: tuple[str, ...] = ()
    embargo_violations: tuple[int, ...] = ()


def audit_temporal_evidence(
    source_id: str,
    ticks: Iterable[int],
    cutoff_tick: int,
    embargo_ticks: int,
    train_entity_ids: Collection[str],
    test_entity_ids: Collection[str],
    train_edge_ids: Collection[str],
    test_edge_ids: Collection[str],
) -> SplitEvidence:
    """Audit temporal split evidence for missing ticks, entity/edge overlap, and embargo violations."""
    if embargo_ticks < 0:
        raise ValueError(f"embargo_ticks must be non-negative, got {embargo_ticks}")

    ticks_tuple = tuple(ticks)
    entity_overlap = tuple(sorted(set(train_entity_ids) & set(test_entity_ids)))
    edge_overlap = tuple(sorted(set(train_edge_ids) & set(test_edge_ids)))
    embargo_violations = tuple(
        sorted(t for t in ticks_tuple if cutoff_tick < t <= cutoff_tick + embargo_ticks)
    )

    has_pre_cutoff = any(t <= cutoff_tick for t in ticks_tuple)
    has_post_cutoff = any(t > cutoff_tick for t in ticks_tuple)
    has_evidence = (
        has_pre_cutoff
        and has_post_cutoff
        and bool(train_entity_ids)
        and bool(test_entity_ids)
        and bool(train_edge_ids)
        and bool(test_edge_ids)
    )

    if not has_evidence:
        verdict = SplitVerdict.NOT_EVALUABLE
    elif entity_overlap or edge_overlap or embargo_violations:
        verdict = SplitVerdict.BLOCKED_DATA
    else:
        verdict = SplitVerdict.SAFE

    return SplitEvidence(
        source_id=source_id,
        verdict=verdict,
        cutoff_tick=cutoff_tick,
        embargo_ticks=embargo_ticks,
        entity_overlap=entity_overlap,
        edge_overlap=edge_overlap,
        embargo_violations=embargo_violations,
    )
