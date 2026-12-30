from dataclasses import replace
from datetime import timedelta

import pytest

from fincrime.cases.attribution import attribute
from research.attribution_eval import CUT, entry, evaluate
from research.ledger_truth import scenarios

M = 1_000_000
credit = entry("in", "A", "hub", 10 * M, 1)
debit = entry("out", "hub", "C", 50 * M, 2)


def calc(balance=45 * M, incoming=(credit,), outgoing=(debit,), **kwargs):
    return attribute(
        incoming=incoming, outgoing=outgoing, cutoff=CUT, balance_vnd=balance, **kwargs
    )


@pytest.mark.parametrize(("balance", "low", "high"), [(90, 0, 10), (45, 5, 10), (40, 10, 10)])
def test_bounds(balance, low, high):
    result = calc(balance * M)
    assert result.status == "bounded"
    assert (result.lower_vnd, result.upper_vnd) == (low * M, high * M)
    assert result.width_vnd == (high - low) * M
    assert result.assumptions and result.reason


def test_missing_and_conflicting_balance():
    before = calc(None)
    assert before.status == "conditional"
    assert (before.lower_vnd, before.upper_vnd) == (0, 10 * M)
    assert before.next_evidence and before.width_vnd - calc().width_vnd == 5 * M
    conflict = calc(30 * M)
    assert conflict.status == "shortfall"
    assert conflict.lower_vnd is conflict.upper_vnd is None
    assert conflict.shortfall_vnd == 10 * M


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({"target": "A"}, "unsupported_network"),
        ({"source": "C"}, "unsupported_network"),
        ({"id": "in"}, "duplicate"),
        ({"posted_at": credit.posted_at, "event_time": credit.event_time}, "ambiguous_order"),
        ({"posted_at": None, "status": "blocked"}, "blocked"),
        ({"posted_at": None, "status": "pending"}, "pending"),
        ({"status": "refund"}, "refund"),
        ({"status": "reversal"}, "reversal"),
        ({"amount_vnd": 0}, "invalid_amount"),
        ({"amount_vnd": 1.5}, "invalid_amount"),
        ({"available_at": CUT + timedelta(seconds=1)}, "late"),
        ({"available_at": credit.available_at}, "invalid_time"),
        ({"currency": "USD"}, "currency_mismatch"),
    ],
)
def test_refused_postings(changes, status):
    result = calc(outgoing=(replace(debit, **changes),))
    assert result.status == status
    assert result.lower_vnd is result.upper_vnd is result.width_vnd is None
    assert result.reason and result.next_evidence and not result.branches


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({"ledger_complete": False}, "incomplete"),
        ({"no_credit": False}, "credit_unverified"),
        ({"no_intervening": False}, "intervening"),
        ({"balance": -1}, "invalid_balance"),
        ({"balance": True}, "invalid_balance"),
        ({"incoming": ()}, "incomplete"),
        (
            {"incoming": (replace(credit, event_time=CUT, posted_at=CUT, available_at=CUT),)},
            "wrong_order",
        ),
    ],
)
def test_missing_preconditions(changes, status):
    result = calc(**changes)
    assert result.status == status and result.next_evidence
    assert result.lower_vnd is result.upper_vnd is None


def test_joint_constraint():
    other = entry("second", "hub", "D", 5 * M, 3)
    result = calc(outgoing=(other, debit))
    assert result.upper_vnd == result.lower_vnd == 10 * M
    assert not result.permits({"out": 10 * M, "second": 5 * M})
    assert not result.permits({"out": 10 * M})
    assert not result.permits({"out": 4 * M, "second": 6 * M})
    assert result.permits({"out": 6 * M, "second": 4 * M})


def test_exhaustive():
    metrics = evaluate()
    assert metrics["coverage"] == 1
    assert metrics["errors"] == 0
    assert 0 < metrics["refusal_rate"] < 1


def test_independent_scenarios():
    measured = {}
    for case in scenarios():
        postings, opening = case.observed()
        result = attribute(
            incoming=tuple(tx for tx in postings if tx.target == "hub"),
            outgoing=tuple(tx for tx in postings if tx.source == "hub"),
            balance_vnd=opening,
            cutoff=case.cutoff,
            ledger_complete={"t1", "t2", "t3"} <= {tx.id for tx in postings},
        )
        measured[case.name] = result
        if case.name == "same-time":
            assert result.status == "ambiguous_order" and result.width_vnd is None
        elif case.name == "late-source":
            assert result.status == "incomplete" and result.width_vnd is None
        else:
            assert result.permits(case.attributed_vnd)
    assert measured["collection"] == measured["forwarding"]
    assert measured["missing-opening"].status == "conditional"


def test_snapshot_json():
    result = calc(
        incoming=(entry("first", "A", "hub", 7 * M, 0), entry("second", "B", "hub", 3 * M, 1))
    )
    data = result.model_dump(mode="json")
    assert data["width_vnd"] == 5 * M
    assert data["branches"] == [{"posting_id": "out", "lower_vnd": 5 * M, "upper_vnd": 10 * M}]
