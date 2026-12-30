from datetime import datetime, timedelta, timezone
from itertools import groupby
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")]
Balance = Annotated[int, Field(strict=True, ge=0, le=2**53 - 1)]


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Posting(Record):
    id: Identifier
    source: Identifier
    target: Identifier
    amount_vnd: int = Field(strict=True, gt=0, le=2**53 - 1)
    event_time: AwareDatetime
    posted_at: AwareDatetime | None
    available_at: AwareDatetime
    status: Literal["posted", "blocked", "pending", "refund", "reversal"]
    currency: Literal["VND"] = "VND"
    original_id: Identifier | None = None

    @model_validator(mode="after")
    def validate_order(self) -> Self:
        if self.source == self.target:
            raise ValueError("Self transfer")
        if (self.status in ("blocked", "pending")) != (self.posted_at is None):
            raise ValueError("Posting status mismatch")
        if not self.event_time <= (self.posted_at or self.event_time) <= self.available_at:
            raise ValueError("Invalid posting chronology")
        if (self.status in ("refund", "reversal")) != (self.original_id is not None):
            raise ValueError("Invalid original reference")
        return self


class Identity(Record):
    organization: Identifier
    account_id: Identifier
    entity_id: Identifier
    kind: Literal["person", "organization"]
    source: Identifier
    valid_from: AwareDatetime
    valid_until: AwareDatetime | None = None
    available_at: AwareDatetime
    alias: Identifier
    device: Identifier | None = None

    @model_validator(mode="after")
    def validate_period(self) -> Self:
        if self.valid_until is not None and self.valid_until <= self.valid_from:
            raise ValueError("Empty identity validity period")
        return self


class Ledger(Record):
    organization: Literal["demo"] = "demo"
    source_id: Identifier = "synthetic-vnd"
    version: int = Field(strict=True, ge=1)
    opening_vnd: dict[Identifier, Balance]
    opening_at: AwareDatetime
    transactions: tuple[Posting, ...]
    identities: tuple[Identity, ...]

    @model_validator(mode="after")
    def validate_book(self) -> Self:
        originals: dict[str, Posting] = {}
        returned: dict[str, int] = {}
        balances = self.opening_vnd.copy()

        def posting_time(tx: Posting) -> datetime:
            return tx.posted_at or tx.event_time

        posted = sorted(self.transactions, key=posting_time)
        for _, batch in groupby(posted, key=posting_time):
            debited: set[str] = set()
            for tx in batch:
                if tx.id in originals or tx.event_time < self.opening_at:
                    raise ValueError("Duplicate ID or event before opening")
                if tx.source not in balances or tx.target not in balances:
                    raise ValueError("Unknown account")
                if tx.original_id is not None:
                    orig = originals.get(tx.original_id)
                    if (
                        orig is None
                        or orig.status != "posted"
                        or orig.posted_at is None
                        or orig.posted_at >= tx.event_time
                        or (orig.source, orig.target) != (tx.target, tx.source)
                        or (tx.status == "reversal" and tx.amount_vnd != orig.amount_vnd)
                    ):
                        raise ValueError("Invalid return")
                    returned[orig.id] = returned.get(orig.id, 0) + tx.amount_vnd
                    if returned[orig.id] > orig.amount_vnd:
                        raise ValueError("Excess return")
                originals[tx.id] = tx
                if tx.posted_at is not None:
                    balances[tx.source] -= tx.amount_vnd
                    balances[tx.target] += tx.amount_vnd
                    debited.add(tx.source)
            if any(balances[account] < 0 for account in debited):
                raise ValueError("Overdraft")
        return self

    def visible(self, cutoff: datetime) -> tuple[Posting, ...]:
        if cutoff < self.opening_at:
            raise ValueError("Cutoff before opening")
        return tuple(
            t for t in self.transactions if t.posted_at is not None and t.available_at <= cutoff
        )

    def balances(self, cutoff: datetime) -> dict[str, int]:
        """Reconstruct only balances observable at cutoff, excluding pending holds."""
        result = self.opening_vnd.copy()
        for tx in self.visible(cutoff):
            result[tx.source] -= tx.amount_vnd
            result[tx.target] += tx.amount_vnd
        if min(result.values(), default=0) < 0:
            raise ValueError("Incomplete visible ledger")
        return result


class Candidate(Record):
    account_id: Identifier
    entity_id: Identifier
    kind: Literal["person", "organization"]
    reasons: tuple[str, ...]
    sources: tuple[str, ...]
    conflicts: tuple[str, ...]


def search(ledger: Ledger, query: str, cutoff: datetime) -> tuple[Candidate, ...]:
    needle = query.strip().casefold()
    endpoints = {
        a for t in ledger.visible(cutoff) if t.id.casefold() == needle for a in (t.source, t.target)
    }
    records = [
        r
        for r in ledger.identities
        if r.organization == ledger.organization
        and r.account_id in ledger.opening_vnd
        and r.available_at <= cutoff
        and r.valid_from <= cutoff
        and (r.valid_until is None or cutoff < r.valid_until)
    ]
    matches: dict[tuple[str, str, Literal["person", "organization"]], list[tuple[str, str]]] = {}
    identifiers: dict[str, set[tuple[str, str]]] = {}
    for r in records:
        reasons = [
            name
            for name, value in (
                ("account_id", r.account_id),
                ("entity_id", r.entity_id),
                ("alias", r.alias),
                ("device", r.device),
            )
            if value and value.casefold() == needle
        ]
        if r.account_id in endpoints:
            reasons.append("transaction")
        for reason in reasons:
            identifiers.setdefault(reason, set()).add((r.entity_id, r.kind))
            matches.setdefault((r.account_id, r.entity_id, r.kind), []).append((reason, r.source))
    result = []
    for (account, entity, kind), evidence in sorted(matches.items()):
        conflicts = set()
        if any(
            r.account_id == account and (r.entity_id, r.kind) != (entity, kind) for r in records
        ):
            conflicts.add("conflicting_owner")
        for reason, _ in evidence:
            if reason in ("device", "alias"):
                conflicts.add("weak_identifier")
                if len(identifiers[reason]) > 1:
                    conflicts.add("shared_" + reason)
        result.append(
            Candidate(
                account_id=account,
                entity_id=entity,
                kind=kind,
                reasons=tuple(sorted({reason for reason, _ in evidence})),
                sources=tuple(sorted({source for _, source in evidence})),
                conflicts=tuple(sorted(conflicts)),
            )
        )
    return tuple(result)


def pilot_ledger() -> Ledger:
    opening = datetime(2026, 5, 1, 8, tzinfo=timezone(timedelta(hours=7)))
    accounts = {"A": 7_000_000, "B": 3_000_000, "hub": 45_000_000, "C": 0, "D": 2_000_000, "E": 0}
    events = (
        ("t1", "A", "hub", 7, 60, 61),
        ("t2", "B", "hub", 3, 75, 76),
        ("t3", "hub", "C", 50, 80, 81),
        ("t4", "D", "hub", 2, 90, 126),
        ("t5", "C", "E", 20, 100, 101),
        ("t6", "hub", "E", 1, 105, 106),
        ("t7", "C", "D", 2, 110, 111),
    )
    transactions = []
    for id_, source, target, millions, minute, available in events:
        event = opening + timedelta(minutes=minute)
        transactions.append(
            Posting(
                id=id_,
                source=source,
                target=target,
                amount_vnd=millions * 1_000_000,
                event_time=event,
                posted_at=None if id_ in ("t6", "t7") else event,
                available_at=opening + timedelta(minutes=available),
                status="blocked" if id_ == "t6" else "pending" if id_ == "t7" else "posted",
            )
        )
    records = [
        Identity(
            organization="demo",
            account_id=account,
            entity_id="entity-" + account,
            kind="organization" if account == "hub" else "person",
            source="registry",
            alias="alias-shared" if account in ("A", "B") else "alias-" + account,
            device="device-shared" if account in ("A", "C") else None,
            valid_from=opening,
            available_at=opening,
        )
        for account in accounts
    ]
    records.append(records[0].model_copy(update={"source": "onboarding"}))
    return Ledger(
        version=1,
        opening_at=opening,
        opening_vnd=accounts,
        transactions=tuple(transactions),
        identities=tuple(records),
    )
