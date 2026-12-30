"""Enumerate all integer allocations for a small two-debit VND ledger."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import product
from statistics import mean

from fincrime.cases.attribution import attribute

CUT = datetime(2026, 5, 1, 12, tzinfo=UTC)


@dataclass(frozen=True)
class Entry:
    id: str
    source: str
    target: str
    amount_vnd: int
    event_time: datetime
    posted_at: datetime | None
    available_at: datetime
    currency: str = "VND"
    status: str = "posted"


def entry(key: str, src: str, dst: str, amount: int, minute: int) -> Entry:
    time = CUT - timedelta(hours=1) + timedelta(minutes=minute)
    return Entry(key, src, dst, amount, time, time, time)


def evaluate() -> dict[str, float]:
    cases = refused = errors = truth = covered = 0
    widths: list[int] = []
    for source, opening, left, right in product(range(1, 7), range(9), range(1, 6), range(1, 6)):
        cases += 1
        result = attribute(
            incoming=(entry("s", "A", "hub", source, 1),),
            outgoing=(entry("l", "hub", "B", left, 2), entry("r", "hub", "C", right, 3)),
            balance_vnd=opening,
            cutoff=CUT,
        )
        candidates = list(product(range(left + 1), range(right + 1)))
        feasible = {
            (x, y)
            for x, y in candidates
            if source - x - y >= 0 and opening - (left - x) - (right - y) >= 0
        }
        predicted = {(x, y) for x, y in candidates if result.permits({"l": x, "r": y})}
        errors += predicted != feasible
        truth += len(feasible)
        covered += len(predicted & feasible)
        if result.width_vnd is None:
            refused += 1
            errors += result.status != "shortfall" or bool(feasible)
        else:
            widths.append(result.width_vnd)
            totals = [x + y for x, y in feasible]
            errors += not totals or (result.lower_vnd, result.upper_vnd) != (
                min(totals),
                max(totals),
            )
    return {
        "cases": cases,
        "allocations": truth,
        "coverage": covered / truth,
        "errors": errors,
        "refused": refused,
        "refusal_rate": refused / cases,
        "mean_width_vnd": mean(widths),
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), sort_keys=True))
