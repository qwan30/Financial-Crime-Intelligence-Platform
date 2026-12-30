from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path

from fincrime.feasibility.resources import collect_resource_profile


def _existing_directory(value: str) -> Path:
    workspace = Path(value)
    if not workspace.is_dir():
        raise argparse.ArgumentTypeError("workspace must be an existing directory")
    return workspace


def _redact_database_url(database_url: str) -> str:
    if "@" not in database_url:
        return database_url
    from sqlalchemy.engine import make_url

    return make_url(database_url).render_as_string(hide_password=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    resource = subparsers.add_parser("resource-profile")
    resource.add_argument("--workspace", type=_existing_directory, default=Path.cwd())

    run = subparsers.add_parser("write-run-artifact")
    run.add_argument("--path", type=Path, required=True)
    run.add_argument("--run-id", required=True)

    pilot = subparsers.add_parser("pilot-admission")
    pilot.add_argument("--workspace", type=_existing_directory, default=Path.cwd())
    pilot.add_argument("--source-id", default="amlbench-slice")
    pilot.add_argument("--archive-bytes", type=int, required=True)
    pilot.add_argument("--extraction-bytes", type=int, required=True)
    pilot.add_argument("--processed-bytes", type=int, required=True)
    pilot.add_argument("--temporary-bytes", type=int, required=True)
    pilot.add_argument("--headroom-bytes", type=int, required=True)

    drill = subparsers.add_parser("backup-restore-drill")
    drill.add_argument("--source", type=Path, required=True)
    drill.add_argument("--backup", type=Path, required=True)
    drill.add_argument("--restore", type=Path, required=True)

    gate = subparsers.add_parser("validation-gate")
    gate.add_argument("--overlap-receipt", type=Path, required=True)
    gate.add_argument("--eligibility-receipt", type=Path, required=True)

    from fincrime.tracing.snapshots import validate_contained_path

    import_p = subparsers.add_parser("trace-import-amlsim")
    import_p.add_argument("--archive", type=validate_contained_path, required=True)
    import_p.add_argument("--manifest", type=validate_contained_path, required=True)
    import_p.add_argument("--output", type=validate_contained_path, required=True)
    import_p.add_argument("--observation-start", required=True)
    import_p.add_argument("--tick-seconds", type=int, required=True)

    trace_p = subparsers.add_parser("trace")
    trace_p.add_argument("--artifact", type=validate_contained_path, required=True)
    trace_p.add_argument("--lineage", type=validate_contained_path, required=True)
    trace_p.add_argument("--cutoff", required=True)
    trace_p.add_argument("--account", default=None)
    trace_p.add_argument("--transaction", default=None)
    trace_p.add_argument("--direction", choices=["forward", "backward", "both"], required=True)
    trace_p.add_argument("--window-start", required=True)
    trace_p.add_argument("--window-end", required=True)
    trace_p.add_argument("--max-gap-seconds", type=int, default=None)
    trace_p.add_argument("--max-hops", type=int, default=4)
    trace_p.add_argument("--max-edges", type=int, default=100)
    trace_p.add_argument("--output", type=validate_contained_path, default=None)

    default_db_url = os.getenv("DATABASE_URL") or "sqlite:///data/fincrime_local.db"

    seed_alerts_p = subparsers.add_parser("seed-alert-cases")
    seed_alerts_p.add_argument(
        "--archive",
        type=Path,
        default=Path("data/raw/amlsim/sample/20K_fanin200.tgz"),
    )
    seed_alerts_p.add_argument("--database-url", default=default_db_url)
    seed_alerts_p.add_argument("--top-k", type=int, default=5)
    seed_alerts_p.add_argument("--cutoff-tick", type=int, default=100)
    seed_alerts_p.add_argument("--max-rows", type=int, default=15000)

    intake = subparsers.add_parser("import-source-alert")
    intake.add_argument("--input", type=Path, required=True)
    intake.add_argument("--database-url", default=default_db_url)

    args = parser.parse_args()

    if args.command == "import-source-alert":
        from pydantic import ValidationError
        from sqlalchemy.exc import SQLAlchemyError

        from fincrime.agent.tools import ReferentialIntegrityError
        from fincrime.cases.service import CaseConflict
        from fincrime.cases.source_alert import SourceAlert, import_alert
        from fincrime.tracing.models import TraceLabError

        try:
            alert = SourceAlert.model_validate_json(args.input.read_bytes())
            receipt = import_alert(alert, args.database_url)
        except ValidationError as exc:
            parser.error(
                str(exc.errors(include_input=False, include_context=False, include_url=False))
            )
        except (ValueError, CaseConflict, TraceLabError, ReferentialIntegrityError) as exc:
            parser.error(str(exc))
        except (OSError, SQLAlchemyError):
            parser.error("Unable to read alert or persist case")
        print(receipt.model_dump_json(indent=2))
        return 0

    if args.command == "resource-profile":
        print(collect_resource_profile(args.workspace).model_dump_json(indent=2))
        return 0
    if args.command == "write-run-artifact":
        from fincrime.training.runner import write_run_artifact

        write_run_artifact(args.path, {"run_id": args.run_id})
        return 0
    if args.command == "pilot-admission":
        from fincrime.data.pilot import pilot_admission

        disk_free = shutil.disk_usage(args.workspace).free
        evidence = pilot_admission(
            source_id=args.source_id,
            disk_free_bytes=disk_free,
            archive_bytes=args.archive_bytes,
            extraction_bytes=args.extraction_bytes,
            processed_bytes=args.processed_bytes,
            temporary_bytes=args.temporary_bytes,
            safety_headroom_bytes=args.headroom_bytes,
        )
        print(evidence.model_dump_json(indent=2))
        return 0
    if args.command == "backup-restore-drill":
        from fincrime.data.backup import assert_reconciled, run_backup_restore_drill

        backup_receipt = run_backup_restore_drill(args.source, args.backup, args.restore)
        assert_reconciled(backup_receipt)
        print(backup_receipt.model_dump_json(indent=2))
        return 0
    if args.command == "validation-gate":
        from fincrime.validation_gates import assess_independent_validation_gate

        gate_receipt = assess_independent_validation_gate(
            args.overlap_receipt,
            args.eligibility_receipt,
        )
        print(gate_receipt.model_dump_json(indent=2))
        return 0 if gate_receipt.status == "PASS" else 1
    if args.command == "trace-import-amlsim":
        from fincrime.tracing.cli import handle_trace_import_amlsim

        return handle_trace_import_amlsim(args)
    if args.command == "trace":
        from fincrime.tracing.cli import handle_trace

        return handle_trace(args)
    if args.command == "seed-alert-cases":
        from fincrime.cases.alert_bridge import seed_cases_from_amlsim_archive

        summaries = seed_cases_from_amlsim_archive(
            args.archive,
            database_url=args.database_url,
            cutoff_tick=args.cutoff_tick,
            max_rows=args.max_rows,
            top_k=args.top_k,
        )
        payload = {
            "database_url": _redact_database_url(args.database_url),
            "seeded_count": len(summaries),
            "cases": [json.loads(summary.model_dump_json()) for summary in summaries],
        }
        print(json.dumps(payload, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
