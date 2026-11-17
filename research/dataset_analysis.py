"""Descriptive graph, feature, temporal, diagnostic, cohort, ranking, error, and drift analysis.

Offline, CPU-only analysis of canonical transactions and account labels.
No predictive claims, no model training, no external network or provider calls.
"""

from __future__ import annotations

import math
import warnings
from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, TypedDict

import networkx as nx  # type: ignore[import-untyped]
import numpy as np
import polars as pl
from scipy import stats  # type: ignore[import-untyped]

from fincrime.data.labels import account_labels
from fincrime.features.point_in_time import AccountFeatures, account_features
from fincrime.graph.build import build_graph
from fincrime.graph.events import TransactionEvent
from fincrime.monitoring.drift import calculate_psi, fit_psi_bins


class DistributionSummary(TypedDict):
    count: int
    valid_count: int
    null_count: int
    zero_count: int
    min: float | None
    max: float | None
    mean: float | None
    std: float | None
    quantiles: dict[str, float | None]


class DescriptiveRanking(TypedDict):
    requested_k: int
    effective_k: int
    n: int
    positives: int
    selected_positives: int
    missed_positives: int
    precision: float | None
    recall: float | None
    prevalence: float | None
    enrichment: float | None
    reason: str | None
    ranked_account_ids: list[str]


def _cfg_int(config: dict[str, object], key: str, default: int) -> int:
    val = config.get(key, default)
    if isinstance(val, (int, float, str)):
        return int(val)
    raise TypeError(f"Expected int-convertible config[{key!r}], got {type(val).__name__}")


def _cfg_int_list(config: dict[str, object], key: str, default: tuple[int, ...]) -> list[int]:
    val = config.get(key, default)
    if isinstance(val, Sequence) and not isinstance(val, (str, bytes)):
        return [int(item) for item in val if isinstance(item, (int, float, str))]
    raise TypeError(f"Expected sequence config[{key!r}], got {type(val).__name__}")


def distribution_summary(values: Sequence[float | int | None]) -> DistributionSummary:
    """Compute exact, deterministic summary metrics and linear-interpolation quantiles."""
    valid = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    null_count = len(values) - len(valid)
    if not valid:
        return {
            "count": len(values),
            "valid_count": 0,
            "null_count": null_count,
            "zero_count": 0,
            "min": None,
            "max": None,
            "mean": None,
            "std": None,
            "quantiles": {str(q): None for q in (0, 0.25, 0.5, 0.75, 0.95, 0.99, 1.0)},
        }
    valid.sort()
    n_val = len(valid)
    mean_val = float(sum(valid) / n_val)
    var_val = float(sum((x - mean_val) ** 2 for x in valid) / n_val) if n_val > 1 else 0.0
    zero_count = sum(1 for x in valid if x == 0.0)

    def _quantile(q: float) -> float:
        if n_val == 1:
            return valid[0]
        pos = q * (n_val - 1)
        base = int(pos)
        rest = pos - base
        if base >= n_val - 1:
            return valid[-1]
        return float(valid[base] + rest * (valid[base + 1] - valid[base]))

    return {
        "count": len(values),
        "valid_count": n_val,
        "null_count": null_count,
        "zero_count": zero_count,
        "min": valid[0],
        "max": valid[-1],
        "mean": mean_val,
        "std": math.sqrt(var_val),
        "quantiles": {str(q): _quantile(q) for q in (0, 0.25, 0.5, 0.75, 0.95, 0.99, 1.0)},
    }


def descriptive_ranking(
    account_ids: Sequence[str],
    labels: Sequence[int | bool | str | None] | None,
    scores: Sequence[float | int | None],
    k: int,
) -> DescriptiveRanking:
    """Compute descriptive retrieval baseline ranking metrics at alert budget K.

    Deterministic tie-breaking: scores descending, then canonical account ID ascending.
    If N == 0 or positives == 0, returns null for denominators requiring positive counts.
    """
    if k <= 0:
        raise ValueError(f"k must be strictly positive, got {k}")
    if labels is None:
        raise ValueError("Invalid labels: labels sequence must not be None")
    if len(labels) != len(account_ids) or len(scores) != len(account_ids):
        raise ValueError(
            f"Mismatched sequence lengths: account_ids={len(account_ids)}, "
            f"labels={len(labels)}, scores={len(scores)}"
        )

    n = len(account_ids)
    requested_k = int(k)
    effective_k = min(requested_k, n)

    if n == 0:
        return {
            "requested_k": requested_k,
            "effective_k": 0,
            "n": 0,
            "positives": 0,
            "selected_positives": 0,
            "missed_positives": 0,
            "precision": None,
            "recall": None,
            "prevalence": None,
            "enrichment": None,
            "reason": "N=0; empty population",
            "ranked_account_ids": [],
        }

    int_labels: list[int] = []
    for lbl in labels:
        if lbl is True or lbl == 1 or lbl == "1":
            int_labels.append(1)
        elif lbl is False or lbl == 0 or lbl == "0":
            int_labels.append(0)
        else:
            raise ValueError(f"Invalid label value in sequence: {lbl!r}")

    def _sort_key(idx: int) -> tuple[float, str]:
        s = scores[idx]
        s_val = float("-inf") if (s is None or not math.isfinite(float(s))) else float(s)
        return (-s_val, str(account_ids[idx]))

    sorted_indices = sorted(range(n), key=_sort_key)
    ranked_account_ids = [str(account_ids[i]) for i in sorted_indices]

    total_positives = sum(int_labels)
    top_indices = sorted_indices[:effective_k]
    selected_positives = sum(int_labels[i] for i in top_indices)
    missed_positives = total_positives - selected_positives

    prevalence = (total_positives / n) if n > 0 else None
    precision = (selected_positives / effective_k) if effective_k > 0 else None
    recall = (selected_positives / total_positives) if total_positives > 0 else None
    enrichment = (
        (precision / prevalence)
        if (prevalence is not None and prevalence > 0 and precision is not None)
        else None
    )

    reason: str | None = None
    if total_positives == 0:
        reason = "positives=0; zero positive labels in population"

    return {
        "requested_k": requested_k,
        "effective_k": effective_k,
        "n": n,
        "positives": total_positives,
        "selected_positives": selected_positives,
        "missed_positives": missed_positives,
        "precision": precision,
        "recall": recall,
        "prevalence": prevalence,
        "enrichment": enrichment,
        "reason": reason,
        "ranked_account_ids": ranked_account_ids[:effective_k],
    }


def _validate_and_parse_labels(
    nodes: pl.DataFrame | None, source_id: str
) -> tuple[bool, str | None, dict[str, int], dict[str, str | None], dict[str, float | None]]:
    """Validate node population and labels independently via account_labels, blank/null ID checks, and conflicts."""
    if nodes is None or nodes.height == 0:
        return False, "nodes frame missing or empty", {}, {}, {}

    if "nodeid" not in nodes.columns:
        return False, "nodeid column missing in nodes frame", {}, {}, {}

    node_str = nodes["nodeid"].cast(pl.String, strict=False)
    if node_str.null_count() > 0 or (node_str.str.strip_chars() == "").any():
        return False, "null or blank identifier in nodes frame", {}, {}, {}

    if nodes["nodeid"].n_unique() != nodes.height:
        return False, "duplicate node IDs in nodes frame", {}, {}, {}

    try:
        parsed_labels = account_labels(nodes)
        conflicts = (
            parsed_labels.group_by("account_id")
            .agg(
                pl.col("is_fraud").n_unique().alias("labels"),
                pl.col("label_provenance").n_unique().alias("times"),
            )
            .filter((pl.col("labels") > 1) | (pl.col("times") > 1))
        )
        if conflicts.height > 0:
            return False, f"contradictory repeated node labels: {conflicts.height}", {}, {}, {}
    except (ValueError, pl.exceptions.PolarsError) as err:
        return False, str(err), {}, {}, {}

    raw_nodeids = nodes["nodeid"].cast(pl.String).to_list()
    raw_step = (
        nodes["fraudStep"].cast(pl.String).to_list()
        if "fraudStep" in nodes.columns
        else [None] * len(raw_nodeids)
    )
    raw_bal = (
        nodes["init_balance"].to_list()
        if "init_balance" in nodes.columns
        else [None] * len(raw_nodeids)
    )

    label_map: dict[str, int] = {}
    for row in parsed_labels.iter_rows(named=True):
        label_map[f"{source_id}:{row['account_id']}"] = int(row["is_fraud"])

    fraud_step_map: dict[str, str | None] = {}
    init_balance_map: dict[str, float | None] = {}

    for nid, s_val, b_val in zip(raw_nodeids, raw_step, raw_bal):
        can_id = f"{source_id}:{nid}"
        if s_val is None or str(s_val).strip() == "" or str(s_val).lower() in ("none", "null"):
            fraud_step_map[can_id] = None
        else:
            fraud_step_map[can_id] = str(s_val)

        if b_val is None:
            init_balance_map[can_id] = None
        else:
            try:
                bal_f = float(b_val)
                init_balance_map[can_id] = bal_f if math.isfinite(bal_f) else None
            except (ValueError, TypeError):
                init_balance_map[can_id] = None

    return True, None, label_map, fraud_step_map, init_balance_map


def analyze_source(
    public_frame: pl.DataFrame,
    nodes: pl.DataFrame,
    source_id: str,
    config: dict[str, object],
) -> dict[str, object]:
    """Execute complete Step 4 EDA, feature profiling, diagnostic signals, cohorts, ranking, error analysis, and PSI drift.

    Parameters
    ----------
    public_frame: pl.DataFrame
        Canonical public transactions (edge_id, source_id, target_id, amount, event_time).
    nodes: pl.DataFrame
        Raw nodes restricted frame (nodeid, isFraud, fraudStep, init_balance).
    source_id: str
        Identifier of the transaction source.
    config: dict[str, object]
        Audit configuration dictionary.
    """
    obs_start_raw = config.get("observation_start", "2000-01-01T00:00:00Z")
    if isinstance(obs_start_raw, str):
        obs_start = datetime.fromisoformat(obs_start_raw)
    elif isinstance(obs_start_raw, datetime):
        obs_start = obs_start_raw
    else:
        obs_start = datetime(2000, 1, 1, tzinfo=UTC)
    if obs_start.tzinfo is None:
        obs_start = obs_start.replace(tzinfo=UTC)

    tick_seconds = _cfg_int(config, "tick_seconds", 1)
    snapshot_ticks = _cfg_int_list(config, "snapshot_ticks", (25, 50, 75, 100, 125, 149))
    window_ticks = _cfg_int_list(config, "window_ticks", (10, 30))
    primary_budget = _cfg_int(config, "primary_alert_budget", 100)
    diagnostic_budgets = _cfg_int_list(config, "diagnostic_alert_budgets", (50, 100, 200))

    if nodes is not None and nodes.height > 0 and "nodeid" in nodes.columns:
        node_str = nodes["nodeid"].cast(pl.String, strict=False)
        if (
            node_str.null_count() == 0
            and not (node_str.str.strip_chars() == "").any()
            and nodes["nodeid"].n_unique() == nodes.height
        ):
            account_ids = [f"{source_id}:{nid}" for nid in node_str.to_list()]
        else:
            endpoints = (
                set(public_frame["source_id"].to_list()) | set(public_frame["target_id"].to_list())
                if public_frame.height > 0
                else set()
            )
            account_ids = sorted(endpoints)
    else:
        endpoints = (
            set(public_frame["source_id"].to_list()) | set(public_frame["target_id"].to_list())
            if public_frame.height > 0
            else set()
        )
        account_ids = sorted(endpoints)

    n_universe = len(account_ids)

    labels_valid, label_reason, label_map, fraud_step_map, init_balance_map = (
        _validate_and_parse_labels(nodes, source_id)
    )

    events: list[TransactionEvent] = []
    if public_frame.height > 0:
        edge_ids = public_frame["edge_id"].to_list()
        src_ids = public_frame["source_id"].to_list()
        tgt_ids = public_frame["target_id"].to_list()
        amounts = public_frame["amount"].cast(pl.Float64).to_list()
        event_times = public_frame["event_time"].to_list()
        for eid, sid, tid, amt, et in zip(edge_ids, src_ids, tgt_ids, amounts, event_times):
            events.append(
                TransactionEvent(
                    edge_id=eid,
                    source_id=sid,
                    target_id=tid,
                    amount=amt,
                    event_time=et,
                )
            )

    features_by_cutoff: dict[int, dict[str, AccountFeatures]] = {}
    graph_profile_cutoffs: dict[str, dict[str, Any]] = {}
    snapshots: list[dict[str, object]] = []
    prev_active_set: set[str] = set()
    final_graph: nx.MultiDiGraph | None = None
    final_in_cps: list[int] = [0] * n_universe
    final_out_cps: list[int] = [0] * n_universe
    final_total_cps: list[int] = [0] * n_universe

    for tick in snapshot_ticks:
        cutoff_dt = obs_start + timedelta(seconds=tick * tick_seconds)
        graph = build_graph(events, cutoff_dt)

        feat_map: dict[str, AccountFeatures] = {}
        for aid in account_ids:
            feat_map[aid] = account_features(graph, aid)
        features_by_cutoff[tick] = feat_map

        num_nodes = int(graph.number_of_nodes())
        num_edges = int(graph.number_of_edges())
        active_nodes = num_nodes
        isolated_nodes = n_universe - active_nodes
        active_set = set(graph.nodes())

        self_loops = int(nx.number_of_selfloops(graph))

        pair_counts: dict[tuple[str, str], int] = defaultdict(int)
        for u, v in graph.edges():
            pair_counts[(u, v)] += 1

        directed_pairs = set(pair_counts.keys())
        repeated_pairs = sum(1 for cnt in pair_counts.values() if cnt > 1)
        multi_edges = sum(cnt - 1 for cnt in pair_counts.values() if cnt > 1)

        reciprocal_pairs_count = sum(
            1 for (u, v) in directed_pairs if u != v and (v, u) in directed_pairs
        )
        non_self_directed_pairs = [p for p in directed_pairs if p[0] != p[1]]

        if non_self_directed_pairs:
            reciprocity_val: float | None = float(
                reciprocal_pairs_count / len(non_self_directed_pairs)
            )
            reciprocity_reason: str | None = None
        else:
            reciprocity_val = None
            reciprocity_reason = "no non-self directed pairs to compute reciprocity"

        wccs = [len(c) for c in nx.weakly_connected_components(graph)] if num_nodes > 0 else []
        sccs = [len(c) for c in nx.strongly_connected_components(graph)] if num_nodes > 0 else []

        in_degrees = [feat_map[aid].in_degree for aid in account_ids]
        out_degrees = [feat_map[aid].out_degree for aid in account_ids]
        total_degrees = [in_degrees[i] + out_degrees[i] for i in range(n_universe)]

        in_cps = [len(set(graph.predecessors(aid))) if aid in graph else 0 for aid in account_ids]
        out_cps = [len(set(graph.successors(aid))) if aid in graph else 0 for aid in account_ids]
        total_cps = [
            len(set(graph.predecessors(aid)) | set(graph.successors(aid))) if aid in graph else 0
            for aid in account_ids
        ]

        if tick == snapshot_ticks[-1]:
            final_in_cps = in_cps
            final_out_cps = out_cps
            final_total_cps = total_cps

        graph_profile_cutoffs[str(tick)] = {
            "cutoff_tick": tick,
            "cutoff_iso": cutoff_dt.isoformat(),
            "nodes": num_nodes,
            "edges": num_edges,
            "active_nodes": active_nodes,
            "isolated_nodes": isolated_nodes,
            "universe_size": n_universe,
            "self_loop_counts": self_loops,
            "directed_pairs_count": len(directed_pairs),
            "repeated_pair_counts": repeated_pairs,
            "multi_edge_counts": multi_edges,
            "reciprocity_directed_pairs": reciprocity_val,
            "reciprocity_reason": reciprocity_reason,
            "reciprocated_pairs_count": reciprocal_pairs_count,
            "weak_components_count": len(wccs),
            "max_weak_component_size": max(wccs) if wccs else 0,
            "weak_component_sizes_summary": distribution_summary(wccs),
            "strong_components_count": len(sccs),
            "max_strong_component_size": max(sccs) if sccs else 0,
            "strong_component_sizes_summary": distribution_summary(sccs),
            "degree_distributions": {
                "in_degree": distribution_summary(in_degrees),
                "out_degree": distribution_summary(out_degrees),
                "total_degree": distribution_summary(total_degrees),
            },
            "distinct_counterparties": {
                "incoming": distribution_summary(in_cps),
                "outgoing": distribution_summary(out_cps),
                "total": distribution_summary(total_cps),
            },
        }

        newly_active = len(active_set - prev_active_set)
        prev_active_set = active_set

        active_cnt = len(active_set)
        isolated_cnt = n_universe - active_cnt
        active_frac = (active_cnt / n_universe) if n_universe > 0 else None
        isolated_frac = (isolated_cnt / n_universe) if n_universe > 0 else None

        label_slice: dict[str, object] | None = None
        if labels_valid:
            act_pos = sum(1 for aid in active_set if label_map.get(aid, 0) == 1)
            act_neg = sum(1 for aid in active_set if label_map.get(aid, 0) == 0)
            iso_pos = sum(
                1 for aid in account_ids if aid not in active_set and label_map.get(aid, 0) == 1
            )
            iso_neg = sum(
                1 for aid in account_ids if aid not in active_set and label_map.get(aid, 0) == 0
            )
            label_slice = {
                "active_positives": act_pos,
                "active_negatives": act_neg,
                "isolated_positives": iso_pos,
                "isolated_negatives": iso_neg,
                "active_positive_prevalence": (act_pos / active_cnt) if active_cnt > 0 else None,
                "isolated_positive_prevalence": (iso_pos / isolated_cnt)
                if isolated_cnt > 0
                else None,
                "note": "Descriptive slice only; not early prediction or label availability time.",
            }

        snapshots.append(
            {
                "cutoff_tick": tick,
                "cumulative_transactions": num_edges,
                "cumulative_amount": float(
                    sum(float(d.get("amount", 0.0)) for *_, d in graph.edges(data=True))
                ),
                "active_nodes_count": active_cnt,
                "isolated_nodes_count": isolated_cnt,
                "active_nodes_fraction": active_frac,
                "isolated_nodes_fraction": isolated_frac,
                "newly_active_nodes": newly_active,
                "descriptive_label_slice": label_slice,
            }
        )

        if tick == snapshot_ticks[-1]:
            final_graph = graph

    assert final_graph is not None
    final_tick = snapshot_ticks[-1]
    final_feat_map = features_by_cutoff[final_tick]

    graph_profile: dict[str, object] = {
        "source_id": source_id,
        "snapshot_ticks": snapshot_ticks,
        "cutoffs": graph_profile_cutoffs,
        "final_cutoff_tick": final_tick,
        "final_snapshot": graph_profile_cutoffs[str(final_tick)],
    }

    feature_names = (
        "in_degree",
        "out_degree",
        "incoming_amount",
        "outgoing_amount",
        "pass_through_ratio",
    )
    feature_metrics: dict[str, object] = {}

    for feat_name in feature_names:
        values = [getattr(final_feat_map[aid], feat_name) for aid in account_ids]
        summary = distribution_summary(values)
        zero_cnt = summary["zero_count"]
        zero_frac = (zero_cnt / n_universe) if n_universe > 0 else None

        saturation_cnt: int | None = None
        saturation_frac: float | None = None
        info_loss_cnt: int | None = None
        info_loss_frac: float | None = None

        if feat_name == "pass_through_ratio":
            saturation_cnt = sum(
                1
                for aid in account_ids
                if final_feat_map[aid].incoming_amount > 0
                and final_feat_map[aid].outgoing_amount >= final_feat_map[aid].incoming_amount
            )
            saturation_frac = (saturation_cnt / n_universe) if n_universe > 0 else None
            info_loss_cnt = sum(
                1
                for aid in account_ids
                if final_feat_map[aid].incoming_amount > 0
                and final_feat_map[aid].outgoing_amount > final_feat_map[aid].incoming_amount
            )
            info_loss_frac = (info_loss_cnt / n_universe) if n_universe > 0 else None

        class_conditional: dict[str, object] = {}
        if labels_valid:
            neg_vals = [
                getattr(final_feat_map[aid], feat_name)
                for aid in account_ids
                if label_map[aid] == 0
            ]
            pos_vals = [
                getattr(final_feat_map[aid], feat_name)
                for aid in account_ids
                if label_map[aid] == 1
            ]
            class_conditional["negative_label_0"] = distribution_summary(neg_vals)
            class_conditional["positive_label_1"] = distribution_summary(pos_vals)
        else:
            class_conditional["negative_label_0"] = None
            class_conditional["positive_label_1"] = None
            class_conditional["reason"] = label_reason or "labels invalid or unadmitted"

        feature_metrics[feat_name] = {
            "distribution": summary,
            "zero_count": zero_cnt,
            "zero_fraction": zero_frac,
            "missing_count": 0,
            "saturation_count": saturation_cnt,
            "saturation_fraction": saturation_frac,
            "information_loss_outgoing_gt_incoming_count": info_loss_cnt,
            "information_loss_fraction": info_loss_frac,
            "class_conditional": class_conditional,
        }

    spearman_correlations: dict[str, dict[str, float | None]] = {}
    for f1 in feature_names:
        spearman_correlations[f1] = {}
        v1 = [getattr(final_feat_map[aid], f1) for aid in account_ids]
        is_const_1 = (len(v1) < 2) or (max(v1) == min(v1) if v1 else True)

        for f2 in feature_names:
            if f1 == f2:
                spearman_correlations[f1][f2] = None if is_const_1 else 1.0
            else:
                v2 = [getattr(final_feat_map[aid], f2) for aid in account_ids]
                is_const_2 = (len(v2) < 2) or (max(v2) == min(v2) if v2 else True)
                if is_const_1 or is_const_2:
                    spearman_correlations[f1][f2] = None
                else:
                    try:
                        with warnings.catch_warnings():
                            warnings.simplefilter("ignore")
                            res_sp = stats.spearmanr(v1, v2)
                        val_sp = res_sp.statistic
                        spearman_correlations[f1][f2] = (
                            float(val_sp)
                            if (val_sp is not None and math.isfinite(val_sp))
                            else None
                        )
                    except (ValueError, TypeError, ArithmeticError):
                        spearman_correlations[f1][f2] = None

    feature_profile: dict[str, object] = {
        "source_id": source_id,
        "cutoff_tick": final_tick,
        "account_count": n_universe,
        "features": feature_metrics,
        "spearman_correlations": spearman_correlations,
    }

    tick_activity: list[dict[str, object]] = []
    if public_frame.height > 0:
        pf_with_tick = public_frame.with_columns(
            ((pl.col("event_time") - obs_start).dt.total_seconds() / tick_seconds)
            .cast(pl.Int64)
            .alias("tick")
        )
        tick_stats = (
            pf_with_tick.group_by("tick")
            .agg(
                pl.len().alias("transaction_count"),
                pl.col("amount").sum().alias("amount_sum"),
                pl.col("amount").mean().alias("amount_mean"),
                pl.col("amount").min().alias("amount_min"),
                pl.col("amount").max().alias("amount_max"),
            )
            .sort("tick")
        )
        tick_activity = tick_stats.to_dicts()

    temporal_profile: dict[str, object] = {
        "source_id": source_id,
        "tick_activity": tick_activity,
        "snapshots": snapshots,
    }

    diag_cutoffs: dict[str, dict[str, object]] = {}
    window_signals_at_final: dict[int, dict[str, dict[str, Any]]] = {}

    for tick in snapshot_ticks:
        cutoff_dt = obs_start + timedelta(seconds=tick * tick_seconds)
        cutoff_diag: dict[str, object] = {}

        for window in window_ticks:
            window_start_dt = cutoff_dt - timedelta(seconds=window * tick_seconds)
            if public_frame.height > 0:
                w_df = public_frame.filter(
                    (pl.col("event_time") > window_start_dt) & (pl.col("event_time") <= cutoff_dt)
                )
                in_agg = w_df.group_by("target_id").agg(
                    pl.len().alias("in_count"),
                    pl.col("amount").sum().alias("in_amount"),
                    pl.col("source_id").n_unique().alias("distinct_incoming_cp"),
                )
                out_agg = w_df.group_by("source_id").agg(
                    pl.len().alias("out_count"),
                    pl.col("amount").sum().alias("out_amount"),
                    pl.col("target_id").n_unique().alias("distinct_outgoing_cp"),
                )

                in_counts = dict(zip(in_agg["target_id"].to_list(), in_agg["in_count"].to_list()))
                in_amounts = dict(
                    zip(
                        in_agg["target_id"].to_list(),
                        in_agg["in_amount"].cast(pl.Float64).to_list(),
                    )
                )
                win_in_cps = dict(
                    zip(in_agg["target_id"].to_list(), in_agg["distinct_incoming_cp"].to_list())
                )

                out_counts = dict(
                    zip(out_agg["source_id"].to_list(), out_agg["out_count"].to_list())
                )
                out_amounts = dict(
                    zip(
                        out_agg["source_id"].to_list(),
                        out_agg["out_amount"].cast(pl.Float64).to_list(),
                    )
                )
                win_out_cps = dict(
                    zip(out_agg["source_id"].to_list(), out_agg["distinct_outgoing_cp"].to_list())
                )
            else:
                in_counts, in_amounts, win_in_cps = {}, {}, {}
                out_counts, out_amounts, win_out_cps = {}, {}, {}

            per_account_w: dict[str, dict[str, Any]] = {}
            w_in_counts: list[int] = []
            w_out_counts: list[int] = []
            w_in_amounts: list[float] = []
            w_out_amounts: list[float] = []
            w_in_cps: list[int] = []
            w_out_cps: list[int] = []
            w_ratios: list[float | None] = []

            for aid in account_ids:
                ic = in_counts.get(aid, 0)
                oc = out_counts.get(aid, 0)
                ia = in_amounts.get(aid, 0.0)
                oa = out_amounts.get(aid, 0.0)
                icp = win_in_cps.get(aid, 0)
                ocp = win_out_cps.get(aid, 0)

                if ia > 0:
                    ratio: float | None = float(oa / ia)
                    ratio_reason: str | None = None
                else:
                    ratio = None
                    ratio_reason = "denominator_missing"

                per_account_w[aid] = {
                    "in_count": ic,
                    "out_count": oc,
                    "in_amount": ia,
                    "out_amount": oa,
                    "distinct_incoming_cp": icp,
                    "distinct_outgoing_cp": ocp,
                    "uncapped_ratio": ratio,
                    "uncapped_ratio_reason": ratio_reason,
                }

                w_in_counts.append(ic)
                w_out_counts.append(oc)
                w_in_amounts.append(ia)
                w_out_amounts.append(oa)
                w_in_cps.append(icp)
                w_out_cps.append(ocp)
                w_ratios.append(ratio)

            if tick == final_tick:
                window_signals_at_final[window] = per_account_w

            valid_ratios = [r for r in w_ratios if r is not None]
            denom_missing_cnt = len(w_ratios) - len(valid_ratios)
            denom_missing_frac = (denom_missing_cnt / len(w_ratios)) if w_ratios else None

            cutoff_diag[f"window_{window}"] = {
                "window_ticks": window,
                "in_count": distribution_summary(w_in_counts),
                "out_count": distribution_summary(w_out_counts),
                "in_amount": distribution_summary(w_in_amounts),
                "out_amount": distribution_summary(w_out_amounts),
                "distinct_incoming_counterparties": distribution_summary(w_in_cps),
                "distinct_outgoing_counterparties": distribution_summary(w_out_cps),
                "uncapped_outgoing_incoming_ratio": {
                    "valid_count": len(valid_ratios),
                    "denominator_missing_count": denom_missing_cnt,
                    "denominator_missing_fraction": denom_missing_frac,
                    "distribution": distribution_summary(valid_ratios),
                    "null_reason": "denominator_missing when incoming_amount <= 0",
                },
            }

        diag_cutoffs[str(tick)] = cutoff_diag

    diagnostic_signals: dict[str, object] = {
        "source_id": source_id,
        "window_ticks": window_ticks,
        "cutoffs": diag_cutoffs,
        "final_snapshot": diag_cutoffs[str(final_tick)],
    }

    tot_degrees = [
        final_feat_map[aid].in_degree + final_feat_map[aid].out_degree for aid in account_ids
    ]
    rep_fractions: list[float] = []
    for deg, cp in zip(tot_degrees, final_total_cps):
        if deg == 0:
            rep_fractions.append(0.0)
        else:
            rep_fractions.append(max(0.0, float((deg - cp) / deg)))

    label_time_cohorts: list[dict[str, object]] = []
    if labels_valid:
        known_pos = [
            aid
            for aid in account_ids
            if label_map[aid] == 1 and fraud_step_map.get(aid) not in ("-1", None, "")
        ]
        unknown_pos = [
            aid
            for aid in account_ids
            if label_map[aid] == 1 and fraud_step_map.get(aid) in ("-1", None, "")
        ]
        benign_accs = [aid for aid in account_ids if label_map[aid] == 0]

        for name, group in (
            ("positive_label_time_known", known_pos),
            ("positive_label_time_unknown_step_minus_1", unknown_pos),
            ("benign_accounts", benign_accs),
        ):
            grp_cnt = len(group)
            grp_deg = [
                final_feat_map[aid].in_degree + final_feat_map[aid].out_degree for aid in group
            ]
            grp_in_amt = [final_feat_map[aid].incoming_amount for aid in group]
            grp_out_amt = [final_feat_map[aid].outgoing_amount for aid in group]
            grp_iso = sum(1 for aid in group if aid not in final_graph)
            label_time_cohorts.append(
                {
                    "cohort": name,
                    "account_count": grp_cnt,
                    "fraction_of_universe": (grp_cnt / n_universe) if n_universe > 0 else None,
                    "mean_incoming_amount": (sum(grp_in_amt) / grp_cnt) if grp_cnt > 0 else None,
                    "mean_outgoing_amount": (sum(grp_out_amt) / grp_cnt) if grp_cnt > 0 else None,
                    "mean_total_degree": (sum(grp_deg) / grp_cnt) if grp_cnt > 0 else None,
                    "isolated_count": grp_iso,
                    "isolated_fraction": (grp_iso / grp_cnt) if grp_cnt > 0 else None,
                }
            )

    degree_deciles: list[dict[str, object]] = []
    if n_universe > 0:
        degree_sorted_indices = sorted(
            range(n_universe), key=lambda i: (tot_degrees[i], account_ids[i])
        )
        for d in range(1, 11):
            start_idx = int((d - 1) * n_universe / 10)
            end_idx = int(d * n_universe / 10)
            bucket_indices = degree_sorted_indices[start_idx:end_idx]
            bucket_degs = [tot_degrees[i] for i in bucket_indices]
            b_cnt = len(bucket_indices)
            b_pos = (
                sum(1 for i in bucket_indices if label_map.get(account_ids[i], 0) == 1)
                if labels_valid
                else None
            )
            b_prev = (b_pos / b_cnt) if (labels_valid and b_pos is not None and b_cnt > 0) else None
            degree_deciles.append(
                {
                    "decile": d,
                    "account_count": b_cnt,
                    "degree_min": min(bucket_degs) if bucket_degs else 0,
                    "degree_max": max(bucket_degs) if bucket_degs else 0,
                    "positive_count": b_pos,
                    "prevalence": b_prev,
                }
            )

    amount_deciles: list[dict[str, object]] = []
    if n_universe > 0:
        tot_amounts = [
            final_feat_map[aid].incoming_amount + final_feat_map[aid].outgoing_amount
            for aid in account_ids
        ]
        amount_sorted_indices = sorted(
            range(n_universe), key=lambda i: (tot_amounts[i], account_ids[i])
        )
        for d in range(1, 11):
            start_idx = int((d - 1) * n_universe / 10)
            end_idx = int(d * n_universe / 10)
            bucket_indices = amount_sorted_indices[start_idx:end_idx]
            bucket_amts = [tot_amounts[i] for i in bucket_indices]
            b_cnt = len(bucket_indices)
            b_pos = (
                sum(1 for i in bucket_indices if label_map.get(account_ids[i], 0) == 1)
                if labels_valid
                else None
            )
            b_prev = (b_pos / b_cnt) if (labels_valid and b_pos is not None and b_cnt > 0) else None
            amount_deciles.append(
                {
                    "decile": d,
                    "account_count": b_cnt,
                    "amount_min": min(bucket_amts) if bucket_amts else 0.0,
                    "amount_max": max(bucket_amts) if bucket_amts else 0.0,
                    "positive_count": b_pos,
                    "prevalence": b_prev,
                }
            )

    rep_bins_def: list[tuple[str, Callable[[float], bool]]] = [
        ("0.0 (no repetition)", lambda r: r == 0.0),
        ("(0.0, 0.25]", lambda r: 0.0 < r <= 0.25),
        ("(0.25, 0.50]", lambda r: 0.25 < r <= 0.50),
        ("(0.50, 0.75]", lambda r: 0.50 < r <= 0.75),
        ("(0.75, 1.0]", lambda r: 0.75 < r <= 1.0),
    ]
    repeated_cp_cohorts: list[dict[str, object]] = []
    for label_name, predicate in rep_bins_def:
        b_accs = [aid for aid, r in zip(account_ids, rep_fractions) if predicate(r)]
        b_cnt = len(b_accs)
        b_pos = sum(1 for aid in b_accs if label_map.get(aid, 0) == 1) if labels_valid else None
        b_prev = (b_pos / b_cnt) if (labels_valid and b_pos is not None and b_cnt > 0) else None
        b_mean_deg = (
            sum(final_feat_map[aid].in_degree + final_feat_map[aid].out_degree for aid in b_accs)
            / b_cnt
            if b_cnt > 0
            else None
        )
        repeated_cp_cohorts.append(
            {
                "bin": label_name,
                "account_count": b_cnt,
                "fraction_of_universe": (b_cnt / n_universe) if n_universe > 0 else None,
                "positive_count": b_pos,
                "prevalence": b_prev,
                "mean_total_degree": b_mean_deg,
            }
        )

    active_accs = [aid for aid in account_ids if aid in final_graph]
    isolated_accs = [aid for aid in account_ids if aid not in final_graph]
    isolate_cohorts: list[dict[str, object]] = []
    for name, grp in (("active", active_accs), ("isolated", isolated_accs)):
        g_cnt = len(grp)
        g_pos = sum(1 for aid in grp if label_map.get(aid, 0) == 1) if labels_valid else None
        g_prev = (g_pos / g_cnt) if (labels_valid and g_pos is not None and g_cnt > 0) else None
        g_in = (
            sum(final_feat_map[aid].incoming_amount for aid in grp) / g_cnt if g_cnt > 0 else None
        )
        g_out = (
            sum(final_feat_map[aid].outgoing_amount for aid in grp) / g_cnt if g_cnt > 0 else None
        )
        isolate_cohorts.append(
            {
                "cohort": name,
                "account_count": g_cnt,
                "fraction_of_universe": (g_cnt / n_universe) if n_universe > 0 else None,
                "positive_count": g_pos,
                "prevalence": g_prev,
                "mean_incoming_amount": g_in,
                "mean_outgoing_amount": g_out,
            }
        )

    cohort_opportunities: dict[str, object] = {
        "source_id": source_id,
        "cutoff_tick": final_tick,
        "label_time_provenance": label_time_cohorts,
        "degree_deciles": degree_deciles,
        "amount_deciles": amount_deciles,
        "repeated_counterparty_fraction": repeated_cp_cohorts,
        "isolate_cohorts": isolate_cohorts,
    }

    ranking_table: dict[str, object] | None = None
    if labels_valid:
        all_labels_seq = [label_map[aid] for aid in account_ids]
        budgets_to_eval = sorted({primary_budget, *diagnostic_budgets})

        full_uncapped_ratios = [
            float(final_feat_map[aid].outgoing_amount / final_feat_map[aid].incoming_amount)
            if final_feat_map[aid].incoming_amount > 0
            else None
            for aid in account_ids
        ]

        signals_to_rank: dict[str, Sequence[float | int | None]] = {
            "incoming_amount": [final_feat_map[aid].incoming_amount for aid in account_ids],
            "outgoing_amount": [final_feat_map[aid].outgoing_amount for aid in account_ids],
            "in_degree": [final_feat_map[aid].in_degree for aid in account_ids],
            "out_degree": [final_feat_map[aid].out_degree for aid in account_ids],
            "total_degree": tot_degrees,
            "pass_through_ratio": [final_feat_map[aid].pass_through_ratio for aid in account_ids],
            "distinct_incoming_counterparties": final_in_cps,
            "distinct_outgoing_counterparties": final_out_cps,
            "distinct_total_counterparties": final_total_cps,
            "uncapped_outgoing_incoming_ratio": full_uncapped_ratios,
        }

        for w in window_ticks:
            if w in window_signals_at_final:
                w_acc_dict = window_signals_at_final[w]
                signals_to_rank[f"window_{w}_in_amount"] = [
                    w_acc_dict[aid]["in_amount"] for aid in account_ids
                ]
                signals_to_rank[f"window_{w}_out_amount"] = [
                    w_acc_dict[aid]["out_amount"] for aid in account_ids
                ]
                signals_to_rank[f"window_{w}_in_count"] = [
                    w_acc_dict[aid]["in_count"] for aid in account_ids
                ]
                signals_to_rank[f"window_{w}_out_count"] = [
                    w_acc_dict[aid]["out_count"] for aid in account_ids
                ]
                signals_to_rank[f"window_{w}_distinct_incoming_cp"] = [
                    w_acc_dict[aid]["distinct_incoming_cp"] for aid in account_ids
                ]
                signals_to_rank[f"window_{w}_distinct_outgoing_cp"] = [
                    w_acc_dict[aid]["distinct_outgoing_cp"] for aid in account_ids
                ]
                signals_to_rank[f"window_{w}_uncapped_ratio"] = [
                    w_acc_dict[aid]["uncapped_ratio"] for aid in account_ids
                ]

        signal_rankings: dict[str, dict[str, object]] = {}
        for sig_name, sig_scores in signals_to_rank.items():
            sig_res_by_k: dict[str, object] = {}
            for k_val in budgets_to_eval:
                sig_res_by_k[str(k_val)] = descriptive_ranking(
                    account_ids=account_ids,
                    labels=all_labels_seq,
                    scores=sig_scores,
                    k=k_val,
                )
            signal_rankings[sig_name] = sig_res_by_k

        ranking_table = {
            "source_id": source_id,
            "cutoff_tick": final_tick,
            "population_n": n_universe,
            "positives": sum(all_labels_seq),
            "primary_budget": primary_budget,
            "diagnostic_budgets": diagnostic_budgets,
            "signals": signal_rankings,
            "note": "Descriptive retrieval baseline on heuristic ranks; not an AML production rule set.",
        }

    error_analysis_table: dict[str, object] | None = None
    if labels_valid:
        inc_scores = [final_feat_map[aid].incoming_amount for aid in account_ids]
        inc_ranking_full = descriptive_ranking(
            account_ids=account_ids,
            labels=[label_map[aid] for aid in account_ids],
            scores=inc_scores,
            k=primary_budget,
        )
        selected_ids_set = set(inc_ranking_full["ranked_account_ids"])

        sorted_all_indices = sorted(
            range(n_universe),
            key=lambda i: (-float(inc_scores[i]), str(account_ids[i])),
        )
        rank_lookup = {
            account_ids[idx]: rank_1b for rank_1b, idx in enumerate(sorted_all_indices, 1)
        }

        selected_label_0 = [
            aid for aid in inc_ranking_full["ranked_account_ids"] if label_map[aid] == 0
        ]
        total_selected_l0 = len(selected_label_0)

        missed_label_1 = [
            aid for aid in account_ids if aid not in selected_ids_set and label_map[aid] == 1
        ]
        missed_label_1.sort(key=lambda aid: rank_lookup[aid])
        total_missed_l1 = len(missed_label_1)

        def _format_sample(aid: str) -> dict[str, object]:
            feats = final_feat_map[aid]
            pred_count = len(set(final_graph.predecessors(aid))) if aid in final_graph else 0
            succ_count = len(set(final_graph.successors(aid))) if aid in final_graph else 0
            in_edges = (
                [
                    d.get("key") or key
                    for *_, key, d in final_graph.in_edges(aid, data=True, keys=True)
                ]
                if aid in final_graph
                else []
            )
            out_edges = (
                [
                    d.get("key") or key
                    for *_, key, d in final_graph.out_edges(aid, data=True, keys=True)
                ]
                if aid in final_graph
                else []
            )
            return {
                "account_id": aid,
                "rank": rank_lookup[aid],
                "incoming_amount": feats.incoming_amount,
                "outgoing_amount": feats.outgoing_amount,
                "in_degree": feats.in_degree,
                "out_degree": feats.out_degree,
                "pass_through_ratio": feats.pass_through_ratio,
                "distinct_predecessors": pred_count,
                "distinct_successors": succ_count,
                "is_fraud": label_map.get(aid),
                "fraud_step": fraud_step_map.get(aid),
                "init_balance": init_balance_map.get(aid),
                "incident_incoming_edge_ids": in_edges[:10],
                "incident_outgoing_edge_ids": out_edges[:10],
                "total_incident_edges": len(in_edges) + len(out_edges),
            }

        sample_l0 = [_format_sample(aid) for aid in selected_label_0[:5]]
        sample_l1 = [_format_sample(aid) for aid in missed_label_1[:5]]

        p99_degree = distribution_summary(tot_degrees)["quantiles"]["0.99"]
        p99_threshold = float(p99_degree) if p99_degree is not None else 0.0

        cluster_counts = {
            "label_ambiguity": sum(
                1
                for aid in account_ids
                if label_map.get(aid) == 1 and fraud_step_map.get(aid) in ("-1", None, "")
            ),
            "positive_missing_fraud_step": sum(
                1
                for aid in account_ids
                if label_map.get(aid) == 1 and fraud_step_map.get(aid) in ("-1", None, "")
            ),
            "missing_temporal_provenance": sum(
                1 for aid in account_ids if fraud_step_map.get(aid) in ("-1", None, "")
            ),
            "adjudication_availability_unknown": n_universe,
            "repetitive_transactions": sum(1 for r in rep_fractions if r > 0.0),
            "high_degree_hubs": sum(1 for d in tot_degrees if d >= p99_threshold and d > 0),
            "isolated_accounts": sum(1 for d in tot_degrees if d == 0),
        }

        error_analysis_table = {
            "source_id": source_id,
            "unit": "Comparison against synthetic account label; not actual benign/fraud adjudication.",
            "ranking_signal": "incoming_amount",
            "alert_budget_k": primary_budget,
            "total_accounts": n_universe,
            "total_positives": sum(label_map.values()),
            "total_negatives": n_universe - sum(label_map.values()),
            "selected_label_0_denominator": total_selected_l0,
            "missed_label_1_denominator": total_missed_l1,
            "selected_label_0_samples": sample_l0,
            "missed_label_1_samples": sample_l1,
            "cluster_counts": cluster_counts,
        }

    psi_baseline_tick = 75
    psi_current_tick = final_tick
    feat_75 = features_by_cutoff.get(psi_baseline_tick)
    feat_149 = features_by_cutoff.get(psi_current_tick)

    psi_features: dict[str, object] = {}
    for feat_name in feature_names:
        if feat_75 is None or feat_149 is None or n_universe == 0 or public_frame.height == 0:
            psi_features[feat_name] = {
                "feature": feat_name,
                "baseline_cutoff_tick": psi_baseline_tick,
                "current_cutoff_tick": psi_current_tick,
                "baseline_min": None,
                "baseline_max": None,
                "current_min": None,
                "current_max": None,
                "in_support_count": 0,
                "range_coverage": None,
                "below_support_count": 0,
                "above_support_count": 0,
                "left_tail_fraction": None,
                "right_tail_fraction": None,
                "tail_fraction": None,
                "valid_support": False,
                "psi": None,
                "drift_detected": None,
                "threshold": 0.1,
                "bins": 10,
                "reason": "missing baseline or empty observations; PSI not evaluable",
                "baseline_distribution": distribution_summary([]),
                "current_distribution": distribution_summary([]),
            }
            continue

        base_vals = np.array(
            [getattr(feat_75[aid], feat_name) for aid in account_ids], dtype=np.float64
        )
        curr_vals = np.array(
            [getattr(feat_149[aid], feat_name) for aid in account_ids], dtype=np.float64
        )

        base_min = float(np.min(base_vals))
        base_max = float(np.max(base_vals))
        curr_min = float(np.min(curr_vals))
        curr_max = float(np.max(curr_vals))

        try:
            fitted = fit_psi_bins(base_vals, bins=10)
            edge_min = float(fitted.edges[0])
            edge_max = float(fitted.edges[-1])

            below_support = int(np.sum(curr_vals < edge_min))
            above_support = int(np.sum(curr_vals > edge_max))
            in_support = int(np.sum((curr_vals >= edge_min) & (curr_vals <= edge_max)))
            n_curr = len(curr_vals)

            range_coverage = float(in_support / n_curr) if n_curr > 0 else 0.0
            left_tail_fraction = float(below_support / n_curr) if n_curr > 0 else 0.0
            right_tail_fraction = float(above_support / n_curr) if n_curr > 0 else 0.0
            tail_fraction = float((below_support + above_support) / n_curr) if n_curr > 0 else 0.0

            if range_coverage < 1.0:
                valid_support = False
                psi_val = None
                drift_detected = None
                reason_str = (
                    f"invalid: range coverage {range_coverage:.4%} < 100.0% against fitted edges "
                    f"[{edge_min}, {edge_max}]"
                )
            else:
                psi_res = calculate_psi(fitted, curr_vals, threshold=0.1)
                valid_support = True
                psi_val = float(psi_res.psi)
                drift_detected = bool(psi_res.drift_detected)
                reason_str = "valid: 100% range coverage against fitted edges"

        except (ValueError, TypeError, ArithmeticError) as exc:
            valid_support = False
            psi_val = None
            drift_detected = None
            in_support = 0
            range_coverage = None
            below_support = 0
            above_support = 0
            left_tail_fraction = None
            right_tail_fraction = None
            tail_fraction = None
            reason_str = f"fit_psi_bins failure: {exc}"

        psi_features[feat_name] = {
            "feature": feat_name,
            "baseline_cutoff_tick": psi_baseline_tick,
            "current_cutoff_tick": psi_current_tick,
            "baseline_min": base_min,
            "baseline_max": base_max,
            "current_min": curr_min,
            "current_max": curr_max,
            "in_support_count": in_support,
            "range_coverage": range_coverage,
            "below_support_count": below_support,
            "above_support_count": above_support,
            "left_tail_fraction": left_tail_fraction,
            "right_tail_fraction": right_tail_fraction,
            "tail_fraction": tail_fraction,
            "valid_support": valid_support,
            "psi": psi_val,
            "drift_detected": drift_detected,
            "threshold": 0.1,
            "bins": 10,
            "reason": reason_str,
            "baseline_distribution": distribution_summary(base_vals.tolist()),
            "current_distribution": distribution_summary(curr_vals.tolist()),
        }

    psi_drift_table = {
        "source_id": source_id,
        "baseline_cutoff_tick": psi_baseline_tick,
        "current_cutoff_tick": psi_current_tick,
        "threshold": 0.1,
        "features": psi_features,
        "note": "PSI >= 0.1 does not automatically trigger retraining in this audit.",
    }

    per_account_features: list[dict[str, object]] = []
    for idx, aid in enumerate(account_ids):
        f = final_feat_map[aid]
        pred_cnt = final_in_cps[idx]
        succ_cnt = final_out_cps[idx]
        rec: dict[str, object] = {
            "account_id": aid,
            "in_degree": f.in_degree,
            "out_degree": f.out_degree,
            "total_degree": f.in_degree + f.out_degree,
            "incoming_amount": f.incoming_amount,
            "outgoing_amount": f.outgoing_amount,
            "pass_through_ratio": f.pass_through_ratio,
            "distinct_predecessors": pred_cnt,
            "distinct_successors": succ_cnt,
            "is_isolated": aid not in final_graph,
        }
        if labels_valid:
            rec["is_fraud"] = label_map.get(aid)
            rec["fraud_step"] = fraud_step_map.get(aid)
            rec["init_balance"] = init_balance_map.get(aid)
        per_account_features.append(rec)

    cutoff_edge_counts = [int(graph_profile_cutoffs[str(t)]["edges"]) for t in snapshot_ticks]
    edges_monotonic = all(
        cutoff_edge_counts[i] <= cutoff_edge_counts[i + 1]
        for i in range(len(cutoff_edge_counts) - 1)
    )
    nodes_partition_valid = all(
        int(graph_profile_cutoffs[str(t)]["active_nodes"])
        + int(graph_profile_cutoffs[str(t)]["isolated_nodes"])
        == n_universe
        for t in snapshot_ticks
    )
    final_edges_match = (
        final_graph.number_of_edges() == public_frame.height
        if public_frame.height > 0
        else (final_graph.number_of_edges() == 0)
    )
    verification_passed = bool(
        edges_monotonic
        and nodes_partition_valid
        and final_edges_match
        and (n_universe > 0 or public_frame.height == 0)
    )

    return {
        "graph-profile": graph_profile,
        "feature-profile": feature_profile,
        "temporal-profile": temporal_profile,
        "diagnostic-signals": diagnostic_signals,
        "cohort-opportunities": cohort_opportunities,
        "ranking": ranking_table,
        "error-analysis": error_analysis_table,
        "psi-drift": psi_drift_table,
        "per-account-features": per_account_features,
        "source_id": source_id,
        "account_count": n_universe,
        "verification_passed": verification_passed,
    }
