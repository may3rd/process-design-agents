#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_EXECUTION = ROOT / "scripts" / "log_execution_event.py"
VALIDATE_CLOSEOUT = ROOT / "scripts" / "validate_phase_closeout.py"
UPDATE_CONTEXT = ROOT / "scripts" / "update_context.py"
VALIDATE_CONTEXT = ROOT / "scripts" / "validate_context.py"
CHECK_SESSION_HEALTH = ROOT / "scripts" / "check_session_health.py"
SEMANTIC_VALIDATOR = ROOT / "scripts" / "validate_semantic.py"


def run_step(cmd: list[str]) -> int:
    print(f"$ {' '.join(cmd)}")
    return subprocess.run(cmd, check=False).returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="Record specialist completion, validate closeout, and update context in one ordered step.")
    ap.add_argument("project_dir")
    ap.add_argument("phase")
    ap.add_argument("agent_id")
    ap.add_argument("--outputs", nargs="*", default=[])
    ap.add_argument("--note", default=None)
    ap.add_argument("--status", default="active", help="context status to set after successful closeout")
    ap.add_argument("--next-phase", default=None, help="optional current_phase to set after successful closeout")
    ap.add_argument("--allow-dry-run-shortcut", action="store_true")
    ap.add_argument("--fail-on-warning-code", action="append", default=["CONTEXT_GATE1_STALE", "CONTEXT_GATE2_STALE", "CONTEXT_SELECTED_CONCEPT_MISSING"], help="Treat matching scoped-validator warning code(s) as fatal during closeout")
    ap.add_argument("--skip-semantic", action="store_true", help="Skip semantic completeness validation (use only for intentionally partial dry runs)")
    args = ap.parse_args()

    project_dir = Path(args.project_dir)

    ctx_path = project_dir / "_shared" / "context.json"
    validate_ctx_cmd = [sys.executable, str(VALIDATE_CONTEXT), str(project_dir)]
    rc = run_step(validate_ctx_cmd)
    if rc != 0:
        return rc

    log_cmd = [
        sys.executable,
        str(LOG_EXECUTION),
        str(project_dir),
        args.phase,
        args.agent_id,
        "closeout_pending",
    ]
    if args.outputs:
        log_cmd.extend(["--outputs", *args.outputs])
    if args.note:
        log_cmd.extend(["--note", args.note])

    rc = run_step(log_cmd)
    if rc != 0:
        return rc

    validate_cmd = [
        sys.executable,
        str(VALIDATE_CLOSEOUT),
        str(project_dir),
        args.phase,
    ]
    if args.allow_dry_run_shortcut:
        validate_cmd.append("--allow-dry-run-shortcut")
    for code in args.fail_on_warning_code:
        validate_cmd.extend(["--fail-on-warning-code", code])

    rc = run_step(validate_cmd)
    if rc != 0:
        fail_cmd = [
            sys.executable,
            str(LOG_EXECUTION),
            str(project_dir),
            args.phase,
            args.agent_id,
            "failed",
            "--note",
            "close_phase validation failed",
        ]
        run_step(fail_cmd)
        return rc

    # Orphan session check — die if this phase's session died mid-flight
    if CHECK_SESSION_HEALTH.exists():
        orphan_proc = subprocess.run(
            [sys.executable, str(CHECK_SESSION_HEALTH), str(project_dir), "--check-active", "--json"],
            capture_output=True, text=True, check=False, timeout=60,
        )
        if orphan_proc.returncode != 0:
            import json as _json
            try:
                orphan_data = _json.loads(orphan_proc.stdout)
                orphaned = [
                    r for r in orphan_data.get("orphaned", [])
                    if r.get("phase") == args.phase
                ]
                if orphaned:
                    rec = orphaned[0]
                    print(f"\n❌ ORPHANED SESSION DETECTED for phase {args.phase}")
                    print(f"   session_key: {rec.get('session_key', 'none')}")
                    print(f"   started_at:  {rec.get('started_at', 'unknown')}")
                    print(f"   elapsed:     {rec.get('elapsed', 'unknown')}")
                    print(f"   session_alive: {rec.get('session_alive')}")
                    print(f"\nMark the session as failed and resolve the orphan before retrying.")
                    fail_cmd = [
                        sys.executable, str(LOG_EXECUTION),
                        str(project_dir), args.phase, args.agent_id, "failed",
                        "--note", f"orphaned session {rec.get('session_key','none')} did not complete",
                    ]
                    run_step(fail_cmd)
                    return 1
            except Exception:
                pass  # non-fatal — proceed if we can't determine orphan state

    # Semantic completeness check — die on partial outputs
    if not args.skip_semantic and SEMANTIC_VALIDATOR.exists():
        semantic_cmd = [
            sys.executable,
            str(SEMANTIC_VALIDATOR),
            str(project_dir),
            args.phase,
        ]
        if args.allow_dry_run_shortcut:
            semantic_cmd.append("--allow-dry-run-shortcut")
        rc_sem = run_step(semantic_cmd)
        if rc_sem != 0:
            fail_cmd = [
                sys.executable, str(LOG_EXECUTION),
                str(project_dir), args.phase, args.agent_id, "failed",
                "--note", "semantic validation failed — partial or invalid outputs",
            ]
            run_step(fail_cmd)
            return rc_sem

    completed_cmd = [
        sys.executable,
        str(LOG_EXECUTION),
        str(project_dir),
        args.phase,
        args.agent_id,
        "completed",
    ]
    if args.outputs:
        completed_cmd.extend(["--outputs", *args.outputs])
    if args.note:
        completed_cmd.extend(["--note", args.note])

    rc = run_step(completed_cmd)
    if rc != 0:
        return rc

    current_phase = args.next_phase or args.phase
    update_cmd = [
        sys.executable,
        str(UPDATE_CONTEXT),
        str(project_dir),
        "--current-phase",
        current_phase,
        "--append-phase",
        args.phase,
        "--current-agent",
        "process-orchestrator",
        "--status",
        args.status,
    ]
    return run_step(update_cmd)


if __name__ == "__main__":
    raise SystemExit(main())
