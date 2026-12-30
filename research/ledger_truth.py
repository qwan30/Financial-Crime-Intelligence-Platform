"""Independent synthetic outcomes for evaluation only."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from fincrime.cases.ledger import Ledger, Posting, pilot_ledger


@dataclass(frozen=True)
class Label:
    level: Literal["account", "transaction", "relevance", "review"]
    subject_id: str
    value: str
    available_at: datetime
    source: str = "synthetic-oracle-v1"


@dataclass(frozen=True)
class Scenario:
    name: str
    ledger: Ledger
    cutoff: datetime
    labels: tuple[Label, ...]
    attributed_vnd: dict[str, int]
    missing_sources: tuple[str, ...] = ()

    def observed(self) -> tuple[tuple[Posting, ...], int | None]:
        opening = (
            None if "opening_balance" in self.missing_sources else self.ledger.opening_vnd["hub"]
        )
        return self.ledger.visible(self.cutoff), opening


def scenarios() -> tuple[Scenario, ...]:
    base = pilot_ledger()
    cutoff = base.opening_at + timedelta(minutes=125)
    known = cutoff + timedelta(days=2)
    result = []
    for name, balance, attributed in (
        ("collection", 45, 5),
        ("forwarding", 45, 10),
        ("high-balance", 90, 0),
        ("tight-balance", 40, 10),
        ("late-source", 45, 8),
        ("same-time", 45, 7),
        ("missing-opening", 45, 6),
        ("branch", 45, 7),
    ):
        t1, t2, t3, *rest = base.transactions
        truth = {"t3": attributed * 1_000_000}
        if name == "late-source":
            t2 = t2.model_copy(update={"available_at": cutoff + timedelta(minutes=1)})
        if name == "same-time":
            t2 = t2.model_copy(
                update={
                    "event_time": t3.event_time,
                    "posted_at": t3.posted_at,
                    "available_at": t3.available_at,
                }
            )
        if name == "branch":
            t3 = t3.model_copy(update={"amount_vnd": 30_000_000})
            time = t3.event_time + timedelta(minutes=2)
            rest.insert(
                0,
                Posting(
                    id="t8",
                    source="hub",
                    target="E",
                    amount_vnd=20_000_000,
                    event_time=time,
                    posted_at=time,
                    available_at=time + timedelta(minutes=1),
                    status="posted",
                ),
            )
            truth = {"t3": 4_000_000, "t8": 3_000_000}
        ledger = Ledger.model_validate(
            {
                **base.model_dump(),
                "opening_vnd": {**base.opening_vnd, "hub": balance * 1_000_000},
                "transactions": (t1, t2, t3, *rest),
            }
        )
        benign = name == "collection"
        labels = (
            Label("account", "hub", "collector" if benign else "forwarder", known),
            Label("transaction", "t3", "settlement" if benign else "onward", known),
            Label("relevance", "t3", "relevant", known),
            Label(
                "review", "fan-in-07", "benign" if benign else "escalate", known + timedelta(days=1)
            ),
        )
        result.append(
            Scenario(
                name,
                ledger,
                cutoff,
                labels,
                truth,
                ("opening_balance",) if name == "missing-opening" else (),
            )
        )
    return tuple(result)
