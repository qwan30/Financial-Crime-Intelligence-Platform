from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from fincrime.features.point_in_time import account_features
from fincrime.graph.build import build_graph
from fincrime.graph.events import TransactionEvent
from fincrime.streaming.scoring import OnlineGraphAccumulator, compute_offline_features


def test_streaming_state_matches_offline_graph_and_features_exactly() -> None:
    t1 = datetime(2026, 9, 2, 10, 0, 0, tzinfo=UTC)
    t2 = datetime(2026, 9, 2, 10, 5, 0, tzinfo=UTC)
    t3 = datetime(2026, 9, 2, 10, 10, 0, tzinfo=UTC)

    events = [
        TransactionEvent(
            edge_id="e1", source_id="acc_A", target_id="acc_B", amount=1000.0, event_time=t1
        ),
        TransactionEvent(
            edge_id="e2", source_id="acc_B", target_id="acc_C", amount=800.0, event_time=t2
        ),
        TransactionEvent(
            edge_id="e3", source_id="acc_D", target_id="acc_B", amount=500.0, event_time=t3
        ),
    ]

    cutoff = datetime(2026, 9, 2, 10, 15, 0, tzinfo=UTC)

    offline_feats = compute_offline_features(events, target_account="acc_B", cutoff=cutoff)

    acc = OnlineGraphAccumulator.empty()
    for ev in events:
        if ev.event_time <= cutoff:
            acc = acc.ingest(ev)
    online_feats = acc.extract_features(target_account="acc_B")

    assert online_feats.account_id == offline_feats.account_id
    assert online_feats.incoming_amount.hex() == offline_feats.incoming_amount.hex()
    assert online_feats.outgoing_amount.hex() == offline_feats.outgoing_amount.hex()
    assert online_feats.in_degree == offline_feats.in_degree
    assert online_feats.out_degree == offline_feats.out_degree
    assert online_feats.pass_through_ratio.hex() == offline_feats.pass_through_ratio.hex()


def test_duplicate_edge_id_raises_value_error_matching_build_graph() -> None:
    t1 = datetime(2026, 9, 2, 10, 0, 0, tzinfo=UTC)
    t2 = datetime(2026, 9, 2, 10, 5, 0, tzinfo=UTC)

    ev1 = TransactionEvent(
        edge_id="dup_e1", source_id="acc_A", target_id="acc_B", amount=100.0, event_time=t1
    )
    ev2 = TransactionEvent(
        edge_id="dup_e1", source_id="acc_C", target_id="acc_D", amount=200.0, event_time=t2
    )

    acc = OnlineGraphAccumulator.empty().ingest(ev1)
    with pytest.raises(ValueError) as exc_info:
        acc.ingest(ev2)
    assert "Duplicate edge_id" in str(exc_info.value)


def test_non_monotonic_stream_order_rejected() -> None:
    t1 = datetime(2026, 9, 2, 10, 5, 0, tzinfo=UTC)
    t2 = datetime(2026, 9, 2, 10, 0, 0, tzinfo=UTC)

    ev1 = TransactionEvent(
        edge_id="e1", source_id="acc_A", target_id="acc_B", amount=100.0, event_time=t1
    )
    ev2 = TransactionEvent(
        edge_id="e2", source_id="acc_A", target_id="acc_B", amount=200.0, event_time=t2
    )

    acc = OnlineGraphAccumulator.empty().ingest(ev1)
    with pytest.raises(ValueError) as exc_info:
        acc.ingest(ev2)
    assert "Non-monotonic stream order" in str(exc_info.value)


def test_equal_timestamp_different_edge_id_stream_order() -> None:
    t1 = datetime(2026, 9, 2, 10, 0, 0, tzinfo=UTC)

    ev1 = TransactionEvent(
        edge_id="e2", source_id="acc_A", target_id="acc_B", amount=100.0, event_time=t1
    )
    ev2 = TransactionEvent(
        edge_id="e1", source_id="acc_A", target_id="acc_B", amount=200.0, event_time=t1
    )

    acc = OnlineGraphAccumulator.empty().ingest(ev1)
    with pytest.raises(ValueError) as exc_info:
        acc.ingest(ev2)
    assert "Non-monotonic stream order" in str(exc_info.value)


def test_parity_with_interleaved_multi_edges_and_extreme_magnitude_floats() -> None:
    t1 = datetime(2026, 9, 2, 10, 0, 0, tzinfo=UTC)
    t2 = datetime(2026, 9, 2, 10, 1, 0, tzinfo=UTC)
    t3 = datetime(2026, 9, 2, 10, 2, 0, tzinfo=UTC)

    events = [
        TransactionEvent(
            edge_id="e1", source_id="acc_A", target_id="acc_B", amount=1e16, event_time=t1
        ),
        TransactionEvent(
            edge_id="e2", source_id="acc_C", target_id="acc_B", amount=2.0, event_time=t2
        ),
        TransactionEvent(
            edge_id="e3", source_id="acc_A", target_id="acc_B", amount=1.0, event_time=t3
        ),
    ]
    cutoff = datetime(2026, 9, 2, 10, 5, 0, tzinfo=UTC)

    offline_feats = compute_offline_features(events, target_account="acc_B", cutoff=cutoff)

    acc = OnlineGraphAccumulator.empty()
    for ev in events:
        acc = acc.ingest(ev)
    online_feats = acc.extract_features(target_account="acc_B")

    assert online_feats.incoming_amount.hex() == offline_feats.incoming_amount.hex()
    assert online_feats.outgoing_amount.hex() == offline_feats.outgoing_amount.hex()
    assert online_feats.in_degree == offline_feats.in_degree
    assert online_feats.out_degree == offline_feats.out_degree
    assert online_feats.pass_through_ratio.hex() == offline_feats.pass_through_ratio.hex()


def test_absent_account_returns_zeroed_features() -> None:
    t1 = datetime(2026, 9, 2, 10, 0, 0, tzinfo=UTC)
    events = [
        TransactionEvent(
            edge_id="e1", source_id="acc_A", target_id="acc_B", amount=100.0, event_time=t1
        ),
    ]
    cutoff = datetime(2026, 9, 2, 10, 5, 0, tzinfo=UTC)

    offline_feats = compute_offline_features(
        events, target_account="acc_NONEXISTENT", cutoff=cutoff
    )

    acc = OnlineGraphAccumulator.empty().ingest(events[0])
    online_feats = acc.extract_features(target_account="acc_NONEXISTENT")

    assert online_feats.account_id == "acc_NONEXISTENT"
    assert online_feats.in_degree == 0
    assert online_feats.out_degree == 0
    assert online_feats.incoming_amount.hex() == (0.0).hex()
    assert online_feats.outgoing_amount.hex() == (0.0).hex()
    assert online_feats.pass_through_ratio.hex() == (0.0).hex()
    assert online_feats == offline_feats


def test_pass_through_ratio_zero_when_no_incoming() -> None:
    t1 = datetime(2026, 9, 2, 10, 0, 0, tzinfo=UTC)
    events = [
        TransactionEvent(
            edge_id="e1", source_id="acc_A", target_id="acc_B", amount=100.0, event_time=t1
        ),
    ]
    cutoff = datetime(2026, 9, 2, 10, 5, 0, tzinfo=UTC)

    offline_feats = compute_offline_features(events, target_account="acc_A", cutoff=cutoff)

    acc = OnlineGraphAccumulator.empty().ingest(events[0])
    online_feats = acc.extract_features(target_account="acc_A")

    assert online_feats.incoming_amount == 0.0
    assert online_feats.outgoing_amount == 100.0
    assert online_feats.pass_through_ratio == 0.0
    assert online_feats.pass_through_ratio.hex() == offline_feats.pass_through_ratio.hex()


def test_pass_through_ratio_capped_at_one() -> None:
    t1 = datetime(2026, 9, 2, 10, 0, 0, tzinfo=UTC)
    t2 = datetime(2026, 9, 2, 10, 1, 0, tzinfo=UTC)
    events = [
        TransactionEvent(
            edge_id="e1", source_id="acc_A", target_id="acc_B", amount=50.0, event_time=t1
        ),
        TransactionEvent(
            edge_id="e2", source_id="acc_B", target_id="acc_C", amount=200.0, event_time=t2
        ),
    ]
    cutoff = datetime(2026, 9, 2, 10, 5, 0, tzinfo=UTC)

    offline_feats = compute_offline_features(events, target_account="acc_B", cutoff=cutoff)

    acc = OnlineGraphAccumulator.empty()
    for ev in events:
        acc = acc.ingest(ev)
    online_feats = acc.extract_features(target_account="acc_B")

    assert online_feats.incoming_amount == 50.0
    assert online_feats.outgoing_amount == 200.0
    assert online_feats.pass_through_ratio == 1.0
    assert online_feats.pass_through_ratio.hex() == offline_feats.pass_through_ratio.hex()


def test_self_loops_and_multi_edges_parity() -> None:
    t1 = datetime(2026, 9, 2, 10, 0, 0, tzinfo=UTC)
    t2 = datetime(2026, 9, 2, 10, 1, 0, tzinfo=UTC)
    t3 = datetime(2026, 9, 2, 10, 2, 0, tzinfo=UTC)
    t4 = datetime(2026, 9, 2, 10, 3, 0, tzinfo=UTC)

    events = [
        TransactionEvent(
            edge_id="e1", source_id="acc_A", target_id="acc_A", amount=30.0, event_time=t1
        ),
        TransactionEvent(
            edge_id="e2", source_id="acc_B", target_id="acc_A", amount=50.0, event_time=t2
        ),
        TransactionEvent(
            edge_id="e3", source_id="acc_A", target_id="acc_C", amount=40.0, event_time=t3
        ),
        TransactionEvent(
            edge_id="e4", source_id="acc_A", target_id="acc_A", amount=20.0, event_time=t4
        ),
    ]
    cutoff = datetime(2026, 9, 2, 10, 5, 0, tzinfo=UTC)

    offline_feats = compute_offline_features(events, target_account="acc_A", cutoff=cutoff)

    acc = OnlineGraphAccumulator.empty()
    for ev in events:
        acc = acc.ingest(ev)
    online_feats = acc.extract_features(target_account="acc_A")

    assert online_feats.account_id == "acc_A"
    assert online_feats.in_degree == 3
    assert online_feats.out_degree == 3
    assert online_feats.incoming_amount.hex() == offline_feats.incoming_amount.hex()
    assert online_feats.outgoing_amount.hex() == offline_feats.outgoing_amount.hex()
    assert online_feats.pass_through_ratio.hex() == offline_feats.pass_through_ratio.hex()


def test_accumulator_immutability() -> None:
    t1 = datetime(2026, 9, 2, 10, 0, 0, tzinfo=UTC)
    ev = TransactionEvent(
        edge_id="e1", source_id="acc_A", target_id="acc_B", amount=100.0, event_time=t1
    )
    acc = OnlineGraphAccumulator.empty().ingest(ev)

    with pytest.raises(ValidationError):
        acc.seen_edge_ids = ()  # type: ignore[misc]


def test_timezone_normalization_in_stream_order() -> None:
    tz_minus_4 = timezone(timedelta(hours=-4))
    t1 = datetime(2026, 9, 2, 6, 0, 0, tzinfo=tz_minus_4)
    t2 = datetime(2026, 9, 2, 10, 5, 0, tzinfo=UTC)

    ev1 = TransactionEvent(
        edge_id="e1", source_id="acc_A", target_id="acc_B", amount=100.0, event_time=t1
    )
    ev2 = TransactionEvent(
        edge_id="e2", source_id="acc_B", target_id="acc_C", amount=200.0, event_time=t2
    )

    acc = OnlineGraphAccumulator.empty().ingest(ev1).ingest(ev2)
    assert acc.extract_features("acc_B").in_degree == 1
    assert acc.extract_features("acc_B").out_degree == 1


def test_five_thousand_sequential_ingests_throughput_parity_and_immutability() -> None:
    t0 = datetime(2026, 9, 2, 10, 0, 0, tzinfo=UTC)
    magnitudes = (1e15, 0.125, 250.75, 1.0, 99999.5, 0.3, 1e12, 42.1)
    events = [
        TransactionEvent(
            edge_id=f"e_{i:06d}",
            source_id="hub_src" if i % 11 == 0 else f"acc_{i % 400}",
            target_id="hub_tgt" if i % 7 == 0 else f"acc_{(i * 13 + 5) % 400}",
            amount=magnitudes[i % len(magnitudes)] + float(i % 19),
            event_time=t0 + timedelta(seconds=i),
        )
        for i in range(5000)
    ]

    empty_snap = OnlineGraphAccumulator.empty()
    snap_100: OnlineGraphAccumulator | None = None
    snap_1000: OnlineGraphAccumulator | None = None

    acc = empty_snap
    start = time.perf_counter()
    for idx, ev in enumerate(events, start=1):
        acc = acc.ingest(ev)
        if idx == 100:
            snap_100 = acc
        elif idx == 1000:
            snap_1000 = acc
    elapsed = time.perf_counter() - start

    assert elapsed < 2.0, f"5,000 sequential ingests took {elapsed:.3f}s (expected < 2.0s)"
    assert snap_100 is not None
    assert snap_1000 is not None

    assert empty_snap.seen_edge_ids == ()
    assert empty_snap.incoming_neighbor_edges == ()
    assert empty_snap.outgoing_neighbor_edges == ()
    assert empty_snap.last_event_key is None
    assert empty_snap.extract_features("hub_tgt").in_degree == 0

    assert len(snap_100.seen_edge_ids) == 100
    offline_100 = compute_offline_features(events[:100], "hub_tgt", events[99].event_time)
    online_100 = snap_100.extract_features("hub_tgt")
    assert online_100.in_degree == offline_100.in_degree
    assert online_100.incoming_amount.hex() == offline_100.incoming_amount.hex()
    assert online_100.pass_through_ratio.hex() == offline_100.pass_through_ratio.hex()

    assert len(snap_1000.seen_edge_ids) == 1000
    offline_1000 = compute_offline_features(events[:1000], "hub_tgt", events[999].event_time)
    online_1000 = snap_1000.extract_features("hub_tgt")
    assert online_1000.in_degree == offline_1000.in_degree
    assert online_1000.incoming_amount.hex() == offline_1000.incoming_amount.hex()

    cutoff = events[-1].event_time
    for probe_acc_id in ("hub_tgt", "hub_src", "acc_0", "acc_137"):
        off_f = compute_offline_features(events, probe_acc_id, cutoff)
        on_f = acc.extract_features(probe_acc_id)
        assert on_f.in_degree == off_f.in_degree
        assert on_f.out_degree == off_f.out_degree
        assert on_f.incoming_amount.hex() == off_f.incoming_amount.hex()
        assert on_f.outgoing_amount.hex() == off_f.outgoing_amount.hex()
        assert on_f.pass_through_ratio.hex() == off_f.pass_through_ratio.hex()

    graph = build_graph(events, cutoff=cutoff)
    involved = {ev.source_id for ev in events} | {ev.target_id for ev in events}
    for account_id in involved:
        on_feat = acc.extract_features(account_id)
        off_feat = account_features(graph, account_id)
        assert on_feat.in_degree == off_feat.in_degree
        assert on_feat.out_degree == off_feat.out_degree
        assert on_feat.incoming_amount.hex() == off_feat.incoming_amount.hex()
        assert on_feat.outgoing_amount.hex() == off_feat.outgoing_amount.hex()
        assert on_feat.pass_through_ratio.hex() == off_feat.pass_through_ratio.hex()


def test_ingest_many_and_model_roundtrip_compatibility() -> None:
    t0 = datetime(2026, 9, 2, 12, 0, 0, tzinfo=UTC)
    events = [
        TransactionEvent(
            edge_id=f"batch_{i:04d}",
            source_id=f"s_{i % 15}",
            target_id=f"t_{(i * 3) % 15}",
            amount=10.5 * (i + 1),
            event_time=t0 + timedelta(seconds=i),
        )
        for i in range(60)
    ]

    seq_acc = OnlineGraphAccumulator.empty()
    for ev in events[:50]:
        seq_acc = seq_acc.ingest(ev)

    batch_acc = OnlineGraphAccumulator.empty().ingest_many(events[:50])
    assert batch_acc == seq_acc
    assert batch_acc.seen_edge_ids == seq_acc.seen_edge_ids
    assert batch_acc.incoming_neighbor_edges == seq_acc.incoming_neighbor_edges
    assert batch_acc.outgoing_neighbor_edges == seq_acc.outgoing_neighbor_edges
    assert batch_acc.last_event_key == seq_acc.last_event_key
    assert batch_acc.model_dump() == seq_acc.model_dump()

    rehydrated = OnlineGraphAccumulator.model_validate(batch_acc.model_dump())
    assert rehydrated == batch_acc
    continued = rehydrated.ingest_many(events[50:])
    expected_full = seq_acc.ingest_many(events[50:])
    assert continued == expected_full
    assert (
        continued.extract_features("t_3").incoming_amount.hex()
        == expected_full.extract_features("t_3").incoming_amount.hex()
    )
