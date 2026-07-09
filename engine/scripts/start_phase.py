#!/usr/bin/env python3
"""
start_phase.py

Validates phase entry prerequisites, optionally clears stale outputs on retry,
updates context, and logs the phase start — all in one ordered step.

Usage:
    # Normal start
    python3 scripts/start_phase.py "{PROJECT_DIR}" {PHASE} {AGENT} \
        --session-key "{SESSION_KEY}" --timeout {TIMEOUT}

    # Retry after failure (clears stale outputs automatically)
    python3 scripts/start_phase.py "{PROJECT_DIR}" {PHASE} {AGENT} \
        --retry --retry-note "CoolProp missing, added to .venv" \
        --session-key "{SESSION_KEY}" --timeout {TIMEOUT}
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALIDATE_ENTRY = ROOT / "scripts" / "validate_phase_entry.py"
UPDATE_CONTEXT = ROOT / "scripts" / "update_context.py"
LOG_EXECUTION = ROOT / "scripts" / "log_execution_event.py"
VALIDATE_CONTEXT = ROOT / "scripts" / "validate_context.py"
CIRCUIT_BREAKER = ROOT / "scripts" / "check_circuit_breaker.py"

# Phase → output directory mapping (what to wipe on retry)
PHASE_OUTPUT_DIRS: dict[str, str] = {
    "00_requirements":    "00_requirements",
    "01_concept":        "01_concept",
    "02_components":     "02_components",
    "03_design_basis":   "03_design_basis",
    "04_flowsheet":      "04_flowsheet",
    "05_equipment_catalog": "05_equipment_catalog",
    "06_stream_properties": "06_stream_properties",
    "07_sizing":         "07_sizing",
    "08_relief":         "08_safety",        # relief files live in 08_safety/
    "08_safety_review":  "08_safety",        # safety_review files also in 08_safety/
    "09_cost":           "09_cost",
    # "final" has no pre-output dir to clear
}


def run_step(cmd: list[str]) -> int:
    print(f"$ {' '.join(cmd)}")
    return subprocess.run(cmd, check=False).returncode


def get_logged_events(project_dir: Path, phase: str) -> set[str]:
    """Return the set of event statuses recorded for this phase in the execution log."""
    log_path = project_dir / "_shared" / "execution_log.jsonl"
    if not log_path.exists():
        return set()
    statuses: set[str] = set()
    phase_aliases = {"08_relief": "08_safety", "08_safety_review": "08_safety_review"}
    candidates = [phase, phase_aliases.get(phase, phase)]
    for line in log_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            import json
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("phase") in candidates:
            statuses.add(rec.get("status", ""))
    return statuses


def clear_phase_outputs(project_dir: Path, phase: str) -> list[str]:
    """
    Remove all files in the phase output directory (but not the directory itself).
    Returns a list of deleted file basenames.
    """
    dir_name = PHASE_OUTPUT_DIRS.get(phase)
    if not dir_name:
        return []
    phase_dir = project_dir / dir_name
    if not phase_dir.exists():
        return []
    deleted: list[str] = []
    for item in phase_dir.iterdir():
        try:
            if item.is_file():
                item.unlink()
                deleted.append(item.name)
            elif item.is_dir():
                shutil.rmtree(item)
                deleted.append(item.name + "/")
        except Exception as exc:
            print(f"  Warning: could not delete {item}: {exc}", file=sys.stderr)
    return deleted


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Validate a phase entry, optionally clear stale outputs, "
                    "update context, and log the start — in one ordered step."
    )
    ap.add_argument("project_dir")
    ap.add_argument("phase")
    ap.add_argument("agent_id")
    ap.add_argument("--status", default="active",
                    help="Context status to set after successful phase start")
    ap.add_argument("--note", default=None,
                    help="Optional note for the started log entry")
    ap.add_argument("--retry", action="store_true",
                    help="Log a retrying event; also clear stale phase outputs before restarting")
    ap.add_argument("--retry-note", default=None,
                    help="Optional note for the retrying event")
    ap.add_argument("--session-key", default=None,
                    help="Session key of the spawned sub-agent (for orphan detection)")
    ap.add_argument("--timeout", type=int, default=None,
                    help="Timeout in seconds for this phase")
    ap.add_argument("--force", action="store_true",
                    help="Force-start even if the phase was already completed "
                         "(clears outputs before restarting — use with caution)")
    args = ap.parse_args()

    project_dir = Path(args.project_dir)

    # ── 1. Validate context ────────────────────────────────────────────────
    validate_ctx_cmd = [sys.executable, str(VALIDATE_CONTEXT), str(project_dir)]
    rc = run_step(validate_ctx_cmd)
    if rc != 0:
        return rc

    # ── 2. Check prior execution log state BEFORE validating entry ───────────
    #    This lets us refuse re-starts early without hitting phase-order checks
    logged_events = get_logged_events(project_dir, args.phase)
    already_completed = "completed" in logged_events
    already_started = "started" in logged_events or "closeout_pending" in logged_events

    if already_completed and not args.force:
        print("Refusing to start phase that is already COMPLETED. "
              "Use --force to override (this will clear outputs before restarting).")
        return 1

    if already_started and not args.force and not args.retry:
        print("Refusing to re-start a phase that is already STARTED. "
              "Use --retry (which clears stale outputs) or --force to override.")
        return 1

    # ── 3. Circuit breaker — block retry after repeated failures ──────────────
    if args.retry and CIRCUIT_BREAKER.exists():
        cb_proc = subprocess.run(
            [sys.executable, str(CIRCUIT_BREAKER), str(project_dir),
             "--phase", args.phase],
            capture_output=True, text=True, check=False, timeout=30,
        )
        try:
            cb_data = json.loads(cb_proc.stdout)
        except Exception:
            cb_data = {}
        if not cb_data.get("ok", True):
            open_phases = cb_data.get("open", [])
            counts = cb_data.get("counts", {})
            threshold = cb_data.get("threshold", 3)
            print()
            print(f"🔴 CIRCUIT OPEN for {args.phase}")
            print(f"   Failure count: {counts.get(args.phase, 0)} (threshold: {threshold})")
            print(f"   This phase has failed too many times. User intervention is required.")
            print(f"   To override, the user must run:")
            print(f"   python3 scripts/check_circuit_breaker.py \"{project_dir}\" --report")
            print(f"   Or remove the failure log entries for this phase before retrying.")
            return 1
    
    # ── 4. Clear stale outputs (retry / force only) ─────────────────────────
    if (args.retry or args.force) and (already_started or already_completed):
        deleted = clear_phase_outputs(project_dir, args.phase)
        if deleted:
            print(f"Cleared {len(deleted)} stale output(s) for phase {args.phase}:")
            for name in deleted:
                suffix = " (dir)" if name.endswith("/") else ""
                print(f"  - {name}{suffix}")
        else:
            print(f"No stale outputs found for phase {args.phase}.")

    # ── 4. Validate phase entry prerequisites ───────────────────────────────
    validate_cmd = [
        sys.executable, str(VALIDATE_ENTRY),
        str(project_dir), args.phase,
    ]
    rc = run_step(validate_cmd)
    if rc != 0:
        return rc

    # ── 5. Update context ──────────────────────────────────────────────────
    update_cmd = [
        sys.executable, str(UPDATE_CONTEXT),
        str(project_dir),
        "--current-phase", args.phase,
        "--current-agent", "process-orchestrator",
        "--status", args.status,
    ]
    rc = run_step(update_cmd)
    if rc != 0:
        return rc

    # ── 6. Log retrying event ───────────────────────────────────────────────
    if args.retry:
        retry_cmd = [
            sys.executable, str(LOG_EXECUTION),
            str(project_dir), args.phase, args.agent_id, "retrying",
        ]
        if args.retry_note:
            retry_cmd.extend(["--note", args.retry_note])
        rc = run_step(retry_cmd)
        if rc != 0:
            return rc

    # ── 7. Log started event ────────────────────────────────────────────────
    start_cmd = [
        sys.executable, str(LOG_EXECUTION),
        str(project_dir), args.phase, args.agent_id, "started",
    ]
    if args.note:
        start_cmd.extend(["--note", args.note])
    if args.session_key:
        start_cmd.extend(["--session-key", args.session_key])
    if args.timeout:
        start_cmd.extend(["--timeout", str(args.timeout)])
    return run_step(start_cmd)


if __name__ == "__main__":
    raise SystemExit(main())
