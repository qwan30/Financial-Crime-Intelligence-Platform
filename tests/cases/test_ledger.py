from datetime import timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from fincrime.cases.ledger import Ledger, Posting, pilot_ledger, search
from fincrime.cases.source_alert import SourceAlert, SourceTransfer
from research.ledger_truth import scenarios


def test_source_and_visibility():
    ledger = pilot_ledger()
    alert = SourceAlert.model_validate_json(Path("configs/pilot-alert.json").read_bytes())
    assert tuple(
        t.model_dump(include=set(SourceTransfer.model_fields)) for t in ledger.transactions[:4]
    ) == tuple(t.model_dump() for t in alert.transactions)
    assert [t.id for t in ledger.visible(alert.cutoff)] == ["t1", "t2", "t3", "t5"]
    assert ledger.balances(alert.cutoff)["hub"] == 5_000_000
    assert ledger.balances(alert.cutoff + timedelta(minutes=1))["hub"] == 7_000_000
    assert not search(ledger, "t4", alert.cutoff)
    assert {c.account_id for c in search(ledger, "t1", alert.cutoff)} == {"A", "hub"}
    assert search(ledger, " HUB ", alert.cutoff)[0].entity_id == "entity-hub"


def test_candidates_and_conflicts():
    ledger = pilot_ledger()
    cutoff = ledger.opening_at + timedelta(hours=2)
    (person,) = search(ledger, "entity-A", cutoff)
    assert person.sources == ("onboarding", "registry")
    for query, reason, accounts in (
        ("alias-shared", "shared_alias", {"A", "B"}),
        ("device-shared", "shared_device", {"A", "C"}),
    ):
        candidates = search(ledger, query, cutoff)
        assert {c.account_id for c in candidates} == accounts
        assert all(reason in c.conflicts for c in candidates)
    extra = tuple(
        ledger.identities[0].model_copy(update={"entity_id": entity, **change})
        for entity, change in (
            ("expired", {"valid_until": cutoff}),
            ("future", {"valid_from": cutoff + timedelta(seconds=1)}),
            ("hidden", {"available_at": cutoff + timedelta(seconds=1)}),
            ("foreign", {"organization": "other"}),
            ("alternative", {"source": "other-source"}),
        )
    )
    ledger = ledger.model_copy(update={"identities": ledger.identities + extra})
    choices = search(ledger, "A", cutoff)
    assert {c.entity_id for c in choices} == {"entity-A", "alternative"}
    assert all(c.conflicts == ("conflicting_owner",) for c in choices)
    assert not search(ledger, "foreign", cutoff)


@pytest.mark.parametrize("status", ["refund", "reversal"])
def test_returns(status):
    ledger = pilot_ledger()
    when = ledger.opening_at + timedelta(hours=3)
    row = {
        "id": "return",
        "source": "E",
        "target": "C",
        "amount_vnd": 20_000_000,
        "event_time": when,
        "posted_at": when,
        "available_at": when,
        "status": status,
    }
    with pytest.raises(ValidationError, match="original reference"):
        Posting.model_validate(row)
    tx = Posting.model_validate({**row, "original_id": "t5"})

    def append(*items):
        return Ledger.model_validate(
            {**ledger.model_dump(), "transactions": ledger.transactions + items}
        )

    assert append(tx).balances(when)["E"] == 0
    with pytest.raises(ValidationError, match="Invalid return"):
        append(tx.model_copy(update={"original_id": "t1"}))
    with pytest.raises(ValidationError, match="Excess return"):
        append(tx, tx.model_copy(update={"id": "twice"}))


@pytest.mark.parametrize(
    "change",
    [
        {"amount_vnd": True},
        {"amount_vnd": 1.5},
        {"amount_vnd": 0},
        {"currency": "USD"},
        {"status": "blocked"},
        {"posted_at": None},
        {"available_at": "2025-01-01T00:00:00Z"},
    ],
)
def test_invalid_postings(change):
    with pytest.raises(ValidationError):
        Posting.model_validate({**pilot_ledger().transactions[0].model_dump(), **change})


def test_ledger_rejects_invalid_book():
    ledger = pilot_ledger()
    with pytest.raises(ValidationError, match="Overdraft"):
        Ledger.model_validate(
            {**ledger.model_dump(), "opening_vnd": {**ledger.opening_vnd, "hub": 30_000_000}}
        )
    with pytest.raises(ValidationError, match="Duplicate"):
        Ledger.model_validate({**ledger.model_dump(), "transactions": ledger.transactions * 2})


def test_oracle_independent_of_source_and_conservation():
    collection, forwarding, *_ = scenarios()
    assert collection.ledger == forwarding.ledger
    assert collection.observed() == forwarding.observed()
    assert collection.labels != forwarding.labels
    assert collection.attributed_vnd != forwarding.attributed_vnd
    for scenario in scenarios():
        postings, opening = scenario.observed()
        assert (opening is None) == (scenario.name == "missing-opening")
        assert ("t2" not in {t.id for t in postings}) == (scenario.name == "late-source")
        assert {label.level for label in scenario.labels} == {
            "account",
            "transaction",
            "relevance",
            "review",
        }
        assert all(
            label.source and label.available_at > scenario.cutoff for label in scenario.labels
        )
        book = scenario.ledger
        balances = book.opening_vnd.copy()
        initial = sum(balances.values())
        tagged = 0
        for tx in sorted(book.transactions, key=lambda tx: tx.posted_at or tx.event_time):
            if tx.status in ("blocked", "pending"):
                continue
            balances[tx.source] -= tx.amount_vnd
            balances[tx.target] += tx.amount_vnd
            assert min(balances.values()) >= 0 and sum(balances.values()) == initial
            if tx.id in ("t1", "t2"):
                tagged += tx.amount_vnd
            if tx.source == "hub":
                amount = scenario.attributed_vnd[tx.id]
                assert 0 <= amount <= tx.amount_vnd
                tagged -= amount
            assert 0 <= tagged <= balances["hub"]
        assert book.balances(scenario.cutoff + timedelta(days=1)) == balances


def test_shared_identifiers_are_scoped_to_reason_and_kind():
    ledger = pilot_ledger()
    first, second = ledger.identities[:2]
    second = second.model_copy(update={"alias": "A"})
    ledger = ledger.model_copy(update={"identities": (first, second)})
    a, b = search(ledger, "A", ledger.opening_at)
    assert not a.conflicts
    assert b.conflicts == ("weak_identifier",)
    first = first.model_copy(
        update={"alias": "A", "kind": "organization", "entity_id": second.entity_id}
    )
    ledger = ledger.model_copy(update={"identities": (first, second)})
    assert all("shared_alias" in c.conflicts for c in search(ledger, "A", ledger.opening_at))


def test_same_posting_time_is_balanced_as_one_batch():
    data = pilot_ledger().model_dump()
    t1, t2, t3 = data["transactions"][:3]
    t1.update(posted_at=t3["posted_at"], available_at=t3["available_at"])
    for order in ((t2, t1, t3), (t2, t3, t1)):
        ledger = Ledger.model_validate({**data, "transactions": order})
        assert ledger.balances(t3["available_at"])["hub"] == 5_000_000
    t1.update(posted_at=t3["posted_at"] + timedelta(seconds=1))
    with pytest.raises(ValidationError, match="Overdraft"):
        Ledger.model_validate({**data, "transactions": (t2, t1, t3)})
