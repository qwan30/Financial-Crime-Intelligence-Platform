"""Exact conditional bounds for a single VND account with credits before debits."""

from datetime import datetime
from typing import Protocol

from pydantic import BaseModel, ConfigDict


class Posting(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def source(self) -> str: ...
    @property
    def target(self) -> str: ...
    @property
    def amount_vnd(self) -> int: ...
    @property
    def currency(self) -> str: ...
    @property
    def event_time(self) -> datetime: ...
    @property
    def posted_at(self) -> datetime | None: ...
    @property
    def available_at(self) -> datetime: ...
    @property
    def status(self) -> str: ...


class Branch(BaseModel):
    model_config = ConfigDict(frozen=True)
    posting_id: str
    lower_vnd: int
    upper_vnd: int


class Attribution(BaseModel):
    model_config = ConfigDict(frozen=True)
    status: str
    reason: str
    next_evidence: str
    assumptions: tuple[str, ...] = ()
    lower_vnd: int | None = None
    upper_vnd: int | None = None
    shortfall_vnd: int | None = None
    branches: tuple[Branch, ...] = ()

    width_vnd: int | None = None

    def permits(self, allocation: dict[str, int]) -> bool:
        """Branch extrema are marginal. The total must satisfy both joint bounds."""
        if self.lower_vnd is None or self.upper_vnd is None:
            return False
        return (
            allocation.keys() == {b.posting_id for b in self.branches}
            and all(type(x) is int for x in allocation.values())
            and all(b.lower_vnd <= allocation[b.posting_id] <= b.upper_vnd for b in self.branches)
            and self.lower_vnd <= sum(allocation.values()) <= self.upper_vnd
        )


def _reject(status: str, reason: str, evidence: str) -> Attribution:
    return Attribution(status=status, reason=reason, next_evidence=evidence)


def attribute(
    *,
    incoming: tuple[Posting, ...],
    outgoing: tuple[Posting, ...],
    balance_vnd: int | None,
    cutoff: datetime,
    ledger_complete: bool = True,
    no_credit: bool = True,
    no_intervening: bool = True,
) -> Attribution:
    """Caller attests ledger conditions and supplies opening funds known by cutoff."""
    rows = incoming + outgoing
    if cutoff.utcoffset() is None or any(
        t.utcoffset() is None
        for p in rows
        for t in (p.event_time, p.available_at, p.posted_at)
        if t is not None
    ):
        return _reject("invalid_time", "Missing time zone.", "Verify ledger UTC offsets.")
    if any(p.available_at > cutoff for p in rows):
        return _reject("late", "Evidence unavailable at cutoff.", "Reconcile at a later cutoff.")
    if not incoming or not outgoing or ledger_complete is not True:
        return _reject(
            "incomplete", "Incomplete posting window.", "Check missing credits and debits."
        )
    if no_credit is not True:
        return _reject("credit_unverified", "Credit may fund debits.", "Verify overdraft terms.")
    if no_intervening is not True:
        return _reject(
            "intervening", "Other postings may change funds.", "Reconcile the full window."
        )
    if balance_vnd is not None and (type(balance_vnd) is not int or balance_vnd < 0):
        return _reject("invalid_balance", "Invalid opening funds.", "Verify spendable VND balance.")
    if len({p.id for p in rows}) != len(rows):
        return _reject("duplicate", "Repeated posting ID.", "Deduplicate against source records.")
    if any(p.currency != "VND" for p in rows):
        return _reject("currency_mismatch", "Only VND is supported.", "Verify settlement units.")
    for p in rows:
        if p.status == "blocked":
            return _reject("blocked", "Blocked order did not settle.", "Check settled debits.")
        if p.status == "pending":
            return _reject("pending", "Settlement pending.", "Obtain final posting status.")
        if p.status in ("refund", "reversal"):
            return _reject(
                p.status, f"Unsupported {p.status}.", "Reconcile the original and offset."
            )
        if p.status != "posted" or p.posted_at is None:
            return _reject("unposted", "Posting unconfirmed.", "Obtain final ledger timestamps.")
        if not p.event_time <= p.posted_at <= p.available_at:
            return _reject(
                "invalid_time", "Inconsistent timestamps.", "Verify settlement timeline."
            )
        if type(p.amount_vnd) is not int or p.amount_vnd <= 0:
            return _reject(
                "invalid_amount", "Expected positive integer VND.", "Verify posting units."
            )
    hub = incoming[0].target
    if (
        any(p.target != hub or p.source == hub for p in incoming)
        or any(p.source != hub or p.target == hub for p in outgoing)
        or {p.source for p in incoming} & {p.target for p in outgoing}
    ):
        return _reject(
            "unsupported_network",
            "Only acyclic single-hub flows supported.",
            "Reconcile cycles and intermediate accounts separately.",
        )
    times = [p.posted_at for p in rows if p.posted_at is not None]
    if len(set(times)) != len(times):
        return _reject("ambiguous_order", "Equal posting times.", "Obtain ledger sequence numbers.")
    if max(times[: len(incoming)]) > min(times[len(incoming) :]):
        return _reject(
            "wrong_order", "Debit before final inflow.", "Check earlier available funds."
        )
    source = sum(p.amount_vnd for p in incoming)
    spent = sum(p.amount_vnd for p in outgoing)
    if balance_vnd is not None and spent > balance_vnd + source:
        return Attribution(
            status="shortfall",
            shortfall_vnd=spent - balance_vnd - source,
            reason="Debits exceed documented funds.",
            next_evidence="Reconcile missing funding or incorrect balance.",
        )

    def minimum(amount: int) -> int:
        return 0 if balance_vnd is None else max(0, amount - balance_vnd)

    unknown = balance_vnd is None
    return Attribution(
        status="conditional" if unknown else "bounded",
        lower_vnd=minimum(spent),
        upper_vnd=min(source, spent),
        width_vnd=min(source, spent) - minimum(spent),
        reason=(
            "Opening funds unknown. Only a conditional envelope is possible. " if unknown else ""
        )
        + "Bounds constrain the total across all branches. Branch maxima cannot be added. "
        "No inference of unlawful origin.",
        assumptions=(
            "Complete VND ledger",
            "No credit or intervening entries",
            "All inflows posted before debits",
            "Opening funds sufficient to reconcile debits"
            if unknown
            else "Verified available opening funds",
        ),
        next_evidence=(
            "Obtain opening balance to constrain alternative funding and the lower bound."
            if unknown
            else "Obtain settlement references to verify individual allocations."
        ),
        branches=tuple(
            Branch(
                posting_id=p.id,
                lower_vnd=minimum(p.amount_vnd),
                upper_vnd=min(source, p.amount_vnd),
            )
            for p in sorted(outgoing, key=lambda p: p.id)
        ),
    )
