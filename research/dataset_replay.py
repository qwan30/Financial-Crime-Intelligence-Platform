"""Dataset replay and streaming parity audit (Step 6).

Evaluates OnlineGraphAccumulator against offline build_graph + account_features
across configured prefix lengths in isolated subprocesses with strict timeouts.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import subprocess
import sys
import time
import tracemalloc
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import polars as pl

from fincrime.features.point_in_time import account_features
from fincrime.graph.build import build_graph
from fincrime.graph.events import TransactionEvent
from fincrime.streaming.scoring import OnlineGraphAccumulator

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PREFIX_ROWS: tuple[int, ...] = (100, 1000, 5000)
DEFAULT_TIMEOUT_SECONDS: int = 60

LIMITATIONS: list[str] = [
    "OnlineGraphAccumulator maintains immutable nested tuples, creating risk of cumulative copy overhead at scale.",
    "Prefix replay evaluates up to configured upper bound (stream_prefix_rows); actual executed prefixes documented in evidence.",
    "Memory measurements reflect Python heap allocations via tracemalloc during feature extraction after Parquet load, not operating system RSS or process memory ceiling.",
    "Streaming parity on sample prefixes does not constitute trained-model serving parity or production streaming certification.",
]


def run_worker(parquet_path: Path, prefix: int, source_id: str) -> dict[str, Any]:
    """Execute replay parity comparison and probes on a single prefix inside worker subprocess."""
    if not parquet_path.is_file():
        return {
            "status": "FILE_NOT_FOUND",
            "source_id": source_id,
            "prefix": prefix,
            "parquet_path": str(parquet_path),
            "error": f"Parquet file not found: {parquet_path}",
            "parity_matched": False,
            "timeout": False,
        }

    df = pl.read_parquet(parquet_path)
    total_rows = df.height
    sorted_df = df.sort(["event_time", "edge_id"])
    prefix_df = sorted_df.head(prefix)
    effective_prefix = prefix_df.height

    tracemalloc.start()
    t_start = time.perf_counter()

    events: list[TransactionEvent] = []
    for row in prefix_df.iter_rows(named=True):
        et = row["event_time"]
        if et.tzinfo is None:
            et = et.replace(tzinfo=UTC)
        else:
            et = et.astimezone(UTC)
        events.append(
            TransactionEvent(
                edge_id=str(row["edge_id"]),
                source_id=str(row["source_id"]),
                target_id=str(row["target_id"]),
                amount=float(row["amount"]),
                event_time=et,
            )
        )

    t_acc_start = time.perf_counter()
    acc = OnlineGraphAccumulator.empty()
    for ev in events:
        acc = acc.ingest(ev)
    online_elapsed = time.perf_counter() - t_acc_start

    cutoff = max(ev.event_time for ev in events) if events else datetime(2000, 1, 1, tzinfo=UTC)
    graph = build_graph(events, cutoff=cutoff)

    involved_accounts = sorted({ev.source_id for ev in events} | {ev.target_id for ev in events})
    mismatches: list[dict[str, Any]] = []
    for acc_id in involved_accounts:
        online_feat = acc.extract_features(acc_id)
        offline_feat = account_features(graph, acc_id)

        field_diffs: dict[str, Any] = {}
        if online_feat.account_id != offline_feat.account_id:
            field_diffs["account_id"] = {
                "online": online_feat.account_id,
                "offline": offline_feat.account_id,
            }
        if online_feat.in_degree != offline_feat.in_degree:
            field_diffs["in_degree"] = {
                "online": online_feat.in_degree,
                "offline": offline_feat.in_degree,
            }
        if online_feat.out_degree != offline_feat.out_degree:
            field_diffs["out_degree"] = {
                "online": online_feat.out_degree,
                "offline": offline_feat.out_degree,
            }
        if online_feat.incoming_amount.hex() != offline_feat.incoming_amount.hex():
            field_diffs["incoming_amount"] = {
                "online_hex": online_feat.incoming_amount.hex(),
                "offline_hex": offline_feat.incoming_amount.hex(),
                "online_val": online_feat.incoming_amount,
                "offline_val": offline_feat.incoming_amount,
            }
        if online_feat.outgoing_amount.hex() != offline_feat.outgoing_amount.hex():
            field_diffs["outgoing_amount"] = {
                "online_hex": online_feat.outgoing_amount.hex(),
                "offline_hex": offline_feat.outgoing_amount.hex(),
                "online_val": online_feat.outgoing_amount,
                "offline_val": offline_feat.outgoing_amount,
            }
        if online_feat.pass_through_ratio.hex() != offline_feat.pass_through_ratio.hex():
            field_diffs["pass_through_ratio"] = {
                "online_hex": online_feat.pass_through_ratio.hex(),
                "offline_hex": offline_feat.pass_through_ratio.hex(),
                "online_val": online_feat.pass_through_ratio,
                "offline_val": offline_feat.pass_through_ratio,
            }

        if field_diffs:
            mismatches.append({"account_id": acc_id, "fields": field_diffs})

    dup_acc_rejected = False
    dup_acc_msg: str | None = None
    dup_graph_rejected = False
    dup_graph_msg: str | None = None
    ooo_rejected = False
    ooo_msg: str | None = None
    probe_mode = "prefix_events"

    if len(events) >= 2:
        ev0 = events[0]
        ev1 = events[1]
        try:
            acc.ingest(ev0)
        except ValueError as exc:
            dup_acc_rejected = "Duplicate edge_id" in str(exc)
            dup_acc_msg = str(exc)

        try:
            build_graph([ev0, ev0], cutoff=cutoff)
        except ValueError as exc:
            dup_graph_rejected = "Duplicate edge_id" in str(exc)
            dup_graph_msg = str(exc)

        try:
            probe_acc = OnlineGraphAccumulator.empty().ingest(ev1)
            probe_acc.ingest(ev0)
        except ValueError as exc:
            ooo_rejected = "Non-monotonic stream order" in str(exc)
            ooo_msg = str(exc)

    elif len(events) == 1:
        ev0 = events[0]
        try:
            acc.ingest(ev0)
        except ValueError as exc:
            dup_acc_rejected = "Duplicate edge_id" in str(exc)
            dup_acc_msg = str(exc)

        try:
            build_graph([ev0, ev0], cutoff=cutoff)
        except ValueError as exc:
            dup_graph_rejected = "Duplicate edge_id" in str(exc)
            dup_graph_msg = str(exc)

        try:
            earlier_ev = TransactionEvent(
                edge_id=f"{ev0.edge_id}_probe_ooo",
                source_id=ev0.source_id,
                target_id=ev0.target_id,
                amount=ev0.amount,
                event_time=ev0.event_time - timedelta(seconds=1),
            )
            acc.ingest(earlier_ev)
        except ValueError as exc:
            ooo_rejected = "Non-monotonic stream order" in str(exc)
            ooo_msg = str(exc)

    else:
        probe_mode = "synthetic_two_event_probe"
        synth_t0 = datetime(2000, 1, 1, tzinfo=UTC)
        s_ev0 = TransactionEvent(
            edge_id="synth_probe_0",
            source_id="synth_a",
            target_id="synth_b",
            amount=10.0,
            event_time=synth_t0,
        )
        s_ev1 = TransactionEvent(
            edge_id="synth_probe_1",
            source_id="synth_a",
            target_id="synth_b",
            amount=20.0,
            event_time=synth_t0 + timedelta(seconds=1),
        )
        try:
            s_acc = OnlineGraphAccumulator.empty().ingest(s_ev0)
            s_acc.ingest(s_ev0)
        except ValueError as exc:
            dup_acc_rejected = "Duplicate edge_id" in str(exc)
            dup_acc_msg = str(exc)

        try:
            build_graph([s_ev0, s_ev0], cutoff=synth_t0 + timedelta(seconds=1))
        except ValueError as exc:
            dup_graph_rejected = "Duplicate edge_id" in str(exc)
            dup_graph_msg = str(exc)

        try:
            s_ooo_acc = OnlineGraphAccumulator.empty().ingest(s_ev1)
            s_ooo_acc.ingest(s_ev0)
        except ValueError as exc:
            ooo_rejected = "Non-monotonic stream order" in str(exc)
            ooo_msg = str(exc)

    total_elapsed = time.perf_counter() - t_start
    _, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    parity_matched = len(mismatches) == 0
    probes_passed = bool(dup_acc_rejected and dup_graph_rejected and ooo_rejected)
    throughput = (len(events) / online_elapsed) if online_elapsed > 0 else None

    return {
        "status": "COMPLETED",
        "source_id": source_id,
        "prefix": prefix,
        "effective_prefix": effective_prefix,
        "total_source_rows": total_rows,
        "involved_accounts_count": len(involved_accounts),
        "parity_matched": parity_matched,
        "mismatches_count": len(mismatches),
        "mismatches": mismatches[:10],
        "probes": {
            "passed": probes_passed,
            "probe_mode": probe_mode,
            "duplicate_edge_accumulator_rejected": dup_acc_rejected,
            "duplicate_edge_accumulator_message": dup_acc_msg,
            "duplicate_edge_build_graph_rejected": dup_graph_rejected,
            "duplicate_edge_build_graph_message": dup_graph_msg,
            "out_of_order_stream_rejected": ooo_rejected,
            "out_of_order_stream_message": ooo_msg,
        },
        "performance": {
            "online_elapsed_seconds": round(online_elapsed, 6),
            "total_elapsed_seconds": round(total_elapsed, 6),
            "throughput_events_per_second": round(throughput, 2)
            if throughput is not None
            else None,
            "memory_peak_bytes": peak_mem,
            "memory_status": "MEASURED",
            "memory_unmeasured_reason": None,
            "measurement_scope": "tracemalloc_heap_allocations_during_replay_after_parquet_load",
            "instrumentation_overhead": "tracemalloc adds memory and CPU tracing overhead during replay",
            "memory_limitation": (
                "Reflects Python heap allocations tracked by tracemalloc during online/offline feature extraction; "
                "does not measure operating system resident set size (RSS), parquet file loading memory, "
                "or total process memory ceiling."
            ),
        },
        "timeout": False,
        "exception": None,
    }


def _resolve_parquet_path(source_dir: Path) -> Path:
    """Resolve source output directory to public-transactions.parquet path."""
    if not isinstance(source_dir, Path):
        source_dir = Path(source_dir)
    return source_dir / "public-transactions.parquet"


def audit_replay(config: dict[str, object], source_artifacts: dict[str, Path]) -> dict[str, object]:
    """Audit streaming replay parity, probe error rejections, and profile scaling limits."""
    raw_prefixes = config.get("stream_prefix_rows", DEFAULT_PREFIX_ROWS)
    if isinstance(raw_prefixes, (list, tuple)):
        stream_prefix_rows = tuple(sorted({int(p) for p in raw_prefixes if int(p) > 0}))
    else:
        stream_prefix_rows = DEFAULT_PREFIX_ROWS

    raw_timeout = config.get("stream_timeout_seconds", DEFAULT_TIMEOUT_SECONDS)
    stream_timeout_seconds = (
        int(raw_timeout) if isinstance(raw_timeout, (int, float, str)) else DEFAULT_TIMEOUT_SECONDS
    )

    sources_results: dict[str, dict[str, Any]] = {}
    all_probes_passed = True
    any_timeout = False
    any_crash = False
    total_prefixes_tested = 0
    total_prefixes_passed = 0
    total_prefixes_timed_out = 0
    total_prefixes_skipped = 0
    total_mismatches = 0

    worker_script = str(Path(__file__).resolve())
    src_dir = str((ROOT / "src").resolve())
    root_dir = str(ROOT.resolve())

    for source_id in sorted(source_artifacts.keys()):
        source_dir = source_artifacts[source_id]
        parquet_path = _resolve_parquet_path(source_dir)

        if not parquet_path.is_file():
            sources_results[source_id] = {
                "source_id": source_id,
                "parquet_path": str(parquet_path),
                "status": "MISSING_PARQUET",
                "error": f"public-transactions.parquet not found at {parquet_path}",
                "parity_all_matched": False,
                "parity_status": "FAILED",
                "probes_all_passed": False,
                "probes_status": "FAILED",
                "timeouts_observed": False,
                "timed_out_at_prefix": None,
                "prefixes": [],
            }
            any_crash = True
            continue

        prefix_results: list[dict[str, Any]] = []
        timed_out_at_prefix: int | None = None

        for prefix in stream_prefix_rows:
            if timed_out_at_prefix is not None:
                skipped_entry: dict[str, Any] = {
                    "status": "SKIPPED_DUE_TO_PREVIOUS_TIMEOUT",
                    "source_id": source_id,
                    "prefix": prefix,
                    "skipped": True,
                    "timeout": False,
                    "parity_matched": None,
                    "reason": (
                        f"Skipped prefix {prefix} because prefix {timed_out_at_prefix} "
                        f"timed out at {stream_timeout_seconds}s limit."
                    ),
                    "probes": None,
                    "performance": None,
                }
                prefix_results.append(skipped_entry)
                total_prefixes_skipped += 1
                continue

            worker_env = os.environ.copy()
            existing_pp = worker_env.get("PYTHONPATH", "")
            worker_env["PYTHONPATH"] = os.pathsep.join(
                [src_dir, root_dir] + ([existing_pp] if existing_pp else [])
            )
            worker_env["PYTHONDONTWRITEBYTECODE"] = "1"

            cmd = [
                sys.executable,
                worker_script,
                "--worker",
                "--parquet-path",
                str(parquet_path),
                "--prefix",
                str(prefix),
                "--source-id",
                source_id,
            ]

            t_proc_start = time.perf_counter()
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    cwd=str(ROOT),
                    env=worker_env,
                )
                stdout, stderr = proc.communicate(timeout=stream_timeout_seconds)
            except subprocess.TimeoutExpired:
                proc.kill()
                with contextlib.suppress(subprocess.TimeoutExpired, OSError):
                    proc.communicate(timeout=5)

                actual_timeout_elapsed = time.perf_counter() - t_proc_start
                timed_out_at_prefix = prefix
                any_timeout = True
                total_prefixes_timed_out += 1

                timeout_entry: dict[str, Any] = {
                    "status": "TIMEOUT",
                    "source_id": source_id,
                    "prefix": prefix,
                    "skipped": False,
                    "timeout": True,
                    "parity_matched": None,
                    "timeout_limit_seconds": stream_timeout_seconds,
                    "elapsed_seconds": round(actual_timeout_elapsed, 6),
                    "probes": None,
                    "performance": {
                        "online_elapsed_seconds": None,
                        "total_elapsed_seconds": round(actual_timeout_elapsed, 6),
                        "throughput_events_per_second": None,
                        "memory_peak_bytes": None,
                        "memory_status": "UNMEASURED",
                        "memory_unmeasured_reason": "Process timed out before completion",
                        "measurement_scope": "tracemalloc_heap_allocations_during_replay_after_parquet_load",
                    },
                    "reason": (
                        f"Execution exceeded stream_timeout_seconds={stream_timeout_seconds}s "
                        f"(measured {actual_timeout_elapsed:.2f}s); terminated worker subprocess."
                    ),
                }
                prefix_results.append(timeout_entry)
                continue

            data: dict[str, Any] | None = None
            try:
                data = json.loads(stdout.strip())
            except json.JSONDecodeError:
                data = None

            if proc.returncode != 0 or data is None or data.get("status") != "COMPLETED":
                any_crash = True
                failed_entry: dict[str, Any] = {
                    "status": "FAILED",
                    "source_id": source_id,
                    "prefix": prefix,
                    "skipped": False,
                    "timeout": False,
                    "returncode": proc.returncode,
                    "stderr": stderr.strip(),
                    "stdout_raw": stdout.strip(),
                    "parity_matched": False,
                    "probes": None,
                    "performance": None,
                    "error": data.get("error")
                    if data
                    else "Subprocess failed or output invalid JSON",
                }
                prefix_results.append(failed_entry)
                continue

            total_prefixes_tested += 1
            if data.get("parity_matched") is True:
                total_prefixes_passed += 1
            else:
                total_mismatches += int(data.get("mismatches_count", 0))

            probes_data = data.get("probes") or {}
            if probes_data.get("passed") is not True:
                all_probes_passed = False

            prefix_results.append(data)

        first_completed = next((p for p in prefix_results if p.get("status") == "COMPLETED"), None)
        total_source_rows = first_completed.get("total_source_rows") if first_completed else None
        completed_prefixes = [p for p in prefix_results if p.get("status") == "COMPLETED"]

        if not completed_prefixes:
            source_parity_all: bool | None = None
            source_parity_status = "NOT_EVALUABLE"
            source_probes_all: bool | None = None
            source_probes_status = "NOT_EVALUABLE"
        else:
            source_parity_all = all(p.get("parity_matched") is True for p in completed_prefixes)
            source_parity_status = "EVALUATED"
            source_probes_all = all(
                (p.get("probes") or {}).get("passed") is True for p in completed_prefixes
            )
            source_probes_status = "EVALUATED"

        sources_results[source_id] = {
            "source_id": source_id,
            "parquet_path": str(parquet_path),
            "total_source_rows": total_source_rows,
            "timeouts_observed": timed_out_at_prefix is not None,
            "timed_out_at_prefix": timed_out_at_prefix,
            "parity_all_matched": source_parity_all,
            "parity_status": source_parity_status,
            "probes_all_passed": source_probes_all,
            "probes_status": source_probes_status,
            "prefixes": prefix_results,
        }

    if total_prefixes_tested == 0 or len(sources_results) == 0:
        summary_parity_matched: bool | None = None
        summary_parity_status = "NOT_EVALUABLE"
        summary_probes_passed: bool | None = None
        summary_probes_status = "NOT_EVALUABLE"
        verification_passed = False
        overall_status = "NOT_EVALUABLE"
    else:
        summary_parity_matched = bool(total_prefixes_passed == total_prefixes_tested)
        summary_parity_status = "EVALUATED"
        summary_probes_passed = bool(all_probes_passed)
        summary_probes_status = "EVALUATED"
        verification_passed = bool(
            total_prefixes_passed == total_prefixes_tested
            and all_probes_passed
            and not any_timeout
            and not any_crash
            and total_mismatches == 0
        )
        overall_status = "COMPLETED" if verification_passed else "FAILED"

    return {
        "schema_version": "dataset-audit.v1",
        "audit_lane": "replay_parity_and_scaling",
        "status": overall_status,
        "verification_passed": verification_passed,
        "stream_prefix_rows": stream_prefix_rows,
        "stream_timeout_seconds": stream_timeout_seconds,
        "full_corpus_throughput_claim": None,
        "full_corpus_throughput_claim_reason": (
            "UNMEASURED; prefix replay evaluates configured prefixes only and does not measure "
            "full 356k dataset scale or long-running streaming drift."
        ),
        "sources": sources_results,
        "summary": {
            "sources_tested": len(sources_results),
            "prefixes_configured": len(stream_prefix_rows),
            "prefixes_executed": total_prefixes_tested,
            "prefixes_passed_parity": total_prefixes_passed,
            "prefixes_timed_out": total_prefixes_timed_out,
            "prefixes_skipped": total_prefixes_skipped,
            "mismatches_count": total_mismatches,
            "all_probes_passed": summary_probes_passed,
            "probes_status": summary_probes_status,
            "all_parity_matched": summary_parity_matched,
            "parity_status": summary_parity_status,
            "timeouts_observed": any_timeout,
        },
        "limitations": LIMITATIONS,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Dataset replay worker and audit.")
    parser.add_argument("--worker", action="store_true", help="Run in worker mode")
    parser.add_argument("--parquet-path", type=str, help="Path to public-transactions.parquet")
    parser.add_argument("--prefix", type=int, default=100, help="Prefix length")
    parser.add_argument("--source-id", type=str, default="source", help="Source identifier")
    args = parser.parse_args()

    if args.worker:
        if not args.parquet_path:
            sys.stderr.write("Missing --parquet-path\n")
            return 1
        try:
            result = run_worker(Path(args.parquet_path), args.prefix, args.source_id)
            sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            return 0 if result.get("status") == "COMPLETED" else 1
        except Exception as exc:  # noqa: BLE001
            import traceback

            err_result = {
                "status": "ERROR",
                "source_id": args.source_id,
                "prefix": args.prefix,
                "exception": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(),
                "parity_matched": False,
                "timeout": False,
            }
            sys.stdout.write(json.dumps(err_result, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            return 1

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
