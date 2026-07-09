#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from workflow_state import gate_resume_agent, gate_resume_phase

ROOT = Path(__file__).resolve().parents[1]
APPLY_GATE = ROOT / "scripts" / "apply_gate_decision.py"
START_PHASE = ROOT / "scripts" / "start_phase.py"
UPDATE_CONTEXT = ROOT / "scripts" / "update_context.py"
VALIDATE_CONTEXT = ROOT / "scripts" / "validate_context.py"


def run_step(cmd: list[str]) -> int:
    print(f"$ {' '.join(cmd)}")
    return subprocess.run(cmd, check=False).returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="Apply a gate decision and resume the next safe workflow step.")
    ap.add_argument("project_dir")
    ap.add_argument("gate", choices=["gate1", "gate2"])
    ap.add_argument("decision")
    ap.add_argument("--notes", help="Optional note to append to the decision file")
    ap.add_argument("--selected-concept", help="Optional concept text for Gate 1 OVERRIDE/APPROVE")
    ap.add_argument("--next-phase", help="Optional override for the phase to start after approval/proceed")
    ap.add_argument("--next-agent", help="Optional override for the agent to log on phase start")
    ap.add_argument("--no-start", action="store_true", help="Apply the decision only, do not start a next phase")
    ap.add_argument("--rework-phase", help="For REDESIGN / REDUCE_SCOPE, move context to this phase")
    ap.add_argument("--rework-status", default="active", help="Context status to set when using --rework-phase")
    args = ap.parse_args()

    project_dir = Path(args.project_dir)
    decision_upper = args.decision.upper()

    ctx_path = project_dir / "_shared" / "context.json"
    validate_ctx_cmd = [sys.executable, str(VALIDATE_CONTEXT), str(project_dir)]
    rc = run_step(validate_ctx_cmd)
    if rc != 0:
        return rc

    apply_cmd = [sys.executable, str(APPLY_GATE), str(project_dir), args.gate, args.decision]
    if args.notes:
        apply_cmd.extend(["--notes", args.notes])
    if args.selected_concept:
        apply_cmd.extend(["--selected-concept", args.selected_concept])

    if args.gate == "gate1" and (decision_upper == "APPROVE" or decision_upper.startswith("OVERRIDE")):
        apply_cmd.extend(["--current-phase", args.next_phase or gate_resume_phase("gate1")])
    elif args.gate == "gate2" and decision_upper == "PROCEED":
        apply_cmd.extend(["--current-phase", args.next_phase or gate_resume_phase("gate2")])
    elif args.rework_phase:
        apply_cmd.extend(["--current-phase", args.rework_phase])

    rc = run_step(apply_cmd)
    if rc != 0:
        return rc

    if args.no_start:
        return 0

    if args.gate == "gate1" and (decision_upper == "APPROVE" or decision_upper.startswith("OVERRIDE")):
        next_phase = args.next_phase or gate_resume_phase("gate1")
        next_agent = args.next_agent or gate_resume_agent("gate1")
        start_cmd = [sys.executable, str(START_PHASE), str(project_dir), next_phase, next_agent]
        if args.notes:
            start_cmd.extend(["--note", f"Resumed after {args.gate} {args.decision}"])
        return run_step(start_cmd)

    if args.gate == "gate2" and decision_upper == "PROCEED":
        next_phase = args.next_phase or gate_resume_phase("gate2")
        next_agent = args.next_agent or gate_resume_agent("gate2")
        start_cmd = [sys.executable, str(START_PHASE), str(project_dir), next_phase, next_agent]
        if args.notes:
            start_cmd.extend(["--note", f"Resumed after {args.gate} {args.decision}"])
        return run_step(start_cmd)

    if args.gate == "gate1" and decision_upper.startswith("REJECT") and args.rework_phase:
        update_cmd = [
            sys.executable,
            str(UPDATE_CONTEXT),
            str(project_dir),
            "--current-phase",
            args.rework_phase,
            "--current-agent",
            "process-orchestrator",
            "--status",
            args.rework_status,
        ]
        return run_step(update_cmd)

    if args.gate == "gate2" and (decision_upper.startswith("REDESIGN") or decision_upper.startswith("REDUCE SCOPE") or decision_upper.startswith("REDUCE_SCOPE")):
        if args.rework_phase:
            update_cmd = [
                sys.executable,
                str(UPDATE_CONTEXT),
                str(project_dir),
                "--current-phase",
                args.rework_phase,
                "--current-agent",
                "process-orchestrator",
                "--status",
                args.rework_status,
            ]
            return run_step(update_cmd)
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
