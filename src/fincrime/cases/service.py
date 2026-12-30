from __future__ import annotations

import threading
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Protocol

from fincrime.cases.models import (
    AdjudicationStatus,
    AnalystFeedbackEvent,
    CaseSnapshot,
)
from fincrime.evidence.models import canonical_json_bytes
from fincrime.evidence.store import EvidenceStore


class CaseConflict(Exception):
    pass


class FeedbackConflict(Exception):
    pass


class SelfReviewError(Exception):
    pass


def prepare_feedback(
    event: AnalystFeedbackEvent,
    case: CaseSnapshot,
    existing: AnalystFeedbackEvent | None,
    history: Iterable[AnalystFeedbackEvent],
    *,
    require_review: bool,
    server_timestamp: bool,
) -> AnalystFeedbackEvent:
    if event.snapshot_hash != case.snapshot_hash:
        raise FeedbackConflict("The case snapshot changed before feedback was saved.")
    if existing is not None:
        if server_timestamp:
            event = event.model_copy(update={"created_at": existing.created_at})
        if canonical_json_bytes(existing.model_dump()) != canonical_json_bytes(event.model_dump()):
            raise FeedbackConflict(
                f"Feedback event '{event.event_id}' already exists with differing canonical bytes."
            )
        return existing
    if server_timestamp:
        event = event.model_copy(update={"created_at": datetime.now(UTC)})
    if require_review and event.adjudication_status != AdjudicationStatus.PENDING:
        current = [item for item in history if item.snapshot_hash == case.snapshot_hash]
        latest = min(
            current, key=lambda item: (-item.created_at.timestamp(), item.event_id), default=None
        )
        if latest is None or latest.adjudication_status != AdjudicationStatus.PENDING:
            raise FeedbackConflict("A pending decision on this snapshot is required.")
        if latest.analyst_id == event.analyst_id:
            raise SelfReviewError("An analyst cannot review their own decision.")
        if latest.disposition != event.disposition:
            raise FeedbackConflict("The disposition must match the pending decision.")
        if event.created_at <= latest.created_at:
            raise FeedbackConflict("The review must follow the pending decision.")
    return event


class CaseNotFound(Exception):
    pass


class CaseRepository(Protocol):
    def create(self, case: CaseSnapshot) -> CaseSnapshot: ...
    def get(self, case_id: str) -> CaseSnapshot: ...
    def append_feedback(
        self,
        event: AnalystFeedbackEvent,
        *,
        require_review: bool = False,
        server_timestamp: bool = False,
    ) -> AnalystFeedbackEvent: ...
    def list_cases(
        self, *, limit: int = 100, offset: int = 0
    ) -> tuple[list[CaseSnapshot], int]: ...
    def list_feedback(self, case_id: str) -> list[AnalystFeedbackEvent]: ...


class InMemoryCaseRepository:
    def __init__(self) -> None:
        self._cases: dict[str, CaseSnapshot] = {}
        self._case_bytes: dict[str, bytes] = {}
        self._feedback: dict[str, AnalystFeedbackEvent] = {}
        self._lock = threading.Lock()

    def create(self, case: CaseSnapshot) -> CaseSnapshot:
        case_bytes = canonical_json_bytes(case.model_dump(mode="python", by_alias=False))
        with self._lock:
            if case.case_id in self._cases:
                if self._case_bytes[case.case_id] == case_bytes:
                    return self._cases[case.case_id]
                raise CaseConflict(
                    f"Case '{case.case_id}' already exists with differing canonical bytes."
                )
            self._cases[case.case_id] = case
            self._case_bytes[case.case_id] = case_bytes
            return case

    def get(self, case_id: str) -> CaseSnapshot:
        with self._lock:
            if case_id not in self._cases:
                raise CaseNotFound(f"Case '{case_id}' not found.")
            return self._cases[case_id]

    def append_feedback(
        self,
        event: AnalystFeedbackEvent,
        *,
        require_review: bool = False,
        server_timestamp: bool = False,
    ) -> AnalystFeedbackEvent:
        with self._lock:
            if event.case_id not in self._cases:
                raise CaseNotFound(f"Case '{event.case_id}' not found.")
            saved = prepare_feedback(
                event,
                self._cases[event.case_id],
                self._feedback.get(event.event_id),
                (item for item in self._feedback.values() if item.case_id == event.case_id),
                require_review=require_review,
                server_timestamp=server_timestamp,
            )
            self._feedback[event.event_id] = saved
            return saved

    def list_cases(self, *, limit: int = 100, offset: int = 0) -> tuple[list[CaseSnapshot], int]:
        if limit < 1:
            raise ValueError(f"limit must be >= 1, got {limit}")
        if offset < 0:
            raise ValueError(f"offset must be >= 0, got {offset}")
        with self._lock:
            ordered = list(self._cases.values())
        ordered.sort(key=lambda c: c.case_id)
        ordered.sort(key=lambda c: c.created_at, reverse=True)
        return ordered[offset : offset + limit], len(ordered)

    def list_feedback(self, case_id: str) -> list[AnalystFeedbackEvent]:
        with self._lock:
            if case_id not in self._cases:
                raise CaseNotFound(f"Case '{case_id}' not found.")
            events = [fb for fb in self._feedback.values() if fb.case_id == case_id]
        events.sort(key=lambda e: e.event_id)
        events.sort(key=lambda e: e.created_at, reverse=True)
        return events


class CaseService:
    def __init__(
        self,
        evidence_store: EvidenceStore | None = None,
        repository: CaseRepository | None = None,
    ) -> None:
        self._evidence_store = evidence_store or EvidenceStore()
        self._repo = repository or InMemoryCaseRepository()

    def create(
        self, case: CaseSnapshot, evidence_store: EvidenceStore | None = None
    ) -> CaseSnapshot:
        store = evidence_store or self._evidence_store
        for eid in case.evidence_ids:
            store.get(eid)

        return self._repo.create(case)

    def get(self, case_id: str) -> CaseSnapshot:
        return self._repo.get(case_id)

    def append_feedback(
        self,
        event: AnalystFeedbackEvent,
        *,
        require_review: bool = False,
        server_timestamp: bool = False,
    ) -> AnalystFeedbackEvent:
        return self._repo.append_feedback(
            event, require_review=require_review, server_timestamp=server_timestamp
        )

    def list_cases(self, *, limit: int = 100, offset: int = 0) -> tuple[list[CaseSnapshot], int]:
        return self._repo.list_cases(limit=limit, offset=offset)

    def list_feedback(self, case_id: str) -> list[AnalystFeedbackEvent]:
        return self._repo.list_feedback(case_id)
