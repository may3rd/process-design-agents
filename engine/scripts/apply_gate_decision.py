#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
UPDATE_CONTEXT = ROOT / "scripts" / "update_context.py"
VALIDATE_CONTEXT = ROOT / "scripts" / "validate_context.py"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.rstrip() + "\n", encoding="utf-8")


def run_update_context(project_dir: Path, args: list[str]) -> int:
    cmd = [sys.executable, str(UPDATE_CONTEXT), str(project_dir), *args]
    print(f"$ {' '.join(cmd)}")
    return subprocess.run(cmd, check=False).returncode


def project_label(project_dir: Path) -> str:
    ctx_path = project_dir / "_shared" / "context.json"
    if ctx_path.exists():
        try:
            ctx = load_json(ctx_path)
            label = str(ctx.get("project_name") or "").strip()
            if label:
                return label
        except Exception:
            pass
    return project_dir.name


def current_context(project_dir: Path) -> dict[str, Any]:
    ctx_path = project_dir / "_shared" / "context.json"
    if ctx_path.exists():
        try:
            ctx = load_json(ctx_path)
            ctx["_ctx_path"] = str(ctx_path)
            return ctx
        except Exception:
            return {"_ctx_path": str(ctx_path)}
    return {}


def validate_context_path(ctx_path: Path) -> tuple[bool, list[dict[str, Any]]]:
    if not ctx_path.exists():
        return False, [{"level": "error", "code": "CONTEXT_MISSING", "message": "Missing _shared/context.json"}]
    result = subprocess.run(
        [sys.executable, str(VALIDATE_CONTEXT), str(ctx_path.parent)],
        capture_output=True, text=True, check=False,
    )
    try:
        data = json.loads(result.stdout)
        messages = data.get("messages", [])
        errors = [m for m in messages if m.get("level") == "error"]
        return data.get("ok", False) and len(errors) == 0, messages
    except Exception:
        return False, [{"level": "error", "code": "VALIDATOR_ERROR", "message": result.stdout or result.stderr}]


def pre_commit_gate1(ctx: dict[str, Any], selected_concept: str) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    if not selected_concept:
        errors.append({"level": "error", "code": "GATE1_APPLY_REQUIRES_CONCEPT", "message": "Gate 1 approval requires a selected_concept"})
        return errors
    trial = dict(ctx)
    trial["gate_state"] = dict(ctx.get("gate_state") or {})
    trial["gate_state"]["gate1"] = "approved"
    trial["selected_concept"] = selected_concept
    ctx_path = Path(ctx.get("_ctx_path", "_shared/context.json"))  # type: ignore
    ok, messages = validate_context_path(ctx_path)
    if not ok:
        for m in messages:
            if m.get("level") == "error":
                errors.append(m)
    return errors


def pre_commit_gate2(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    gate_state = ctx.get("gate_state") or {}
    if gate_state.get("gate1") != "approved":
        errors.append({"level": "error", "code": "GATE2_REQUIRES_GATE1", "message": "Gate 2 can only be approved after Gate 1 is approved"})
    trial = dict(ctx)
    trial["gate_state"] = dict(gate_state)
    trial["gate_state"]["gate2"] = "approved"
    ctx_path = Path(ctx.get("_ctx_path", "_shared/context.json"))  # type: ignore
    ok, messages = validate_context_path(ctx_path)
    if not ok:
        for m in messages:
            if m.get("level") == "error":
                errors.append(m)
    return errors


def gate1_selected_concept(project_dir: Path, explicit: str | None = None) -> str | None:
    if explicit:
        return explicit
    concept_json = project_dir / "01_concept" / "concept_research.json"
    if not concept_json.exists():
        return None
    try:
        data = load_json(concept_json)
    except Exception:
        return None
    return ((data.get("approval_summary") or {}).get("recommendation") or None)


def apply_gate1(project_dir: Path, decision: str, notes: str | None, selected_concept: str | None, current_phase: str | None) -> int:
    decision_upper = decision.upper()
    selected = gate1_selected_concept(project_dir, selected_concept)
    approval_path = project_dir / "01_concept" / "concept_approval.md"
    label = project_label(project_dir)

    if decision_upper == "APPROVE":
        if not selected:
            raise SystemExit("Gate 1 APPROVE requires a selected concept, but none was found in concept_research.json")
        ctx = current_context(project_dir)
        errors = pre_commit_gate1(ctx, selected)
        if errors:
            print(json.dumps({"ok": False, "pre_commit_errors": errors}, ensure_ascii=False, indent=2))
            return 1
        content = f"""# Gate 1 Concept Approval

## Project
{label}

## Decision
APPROVE

## Approved Concept
{selected}

## Decision Basis
Approved by user/orchestrator gate handler.

## Notes
- Decision timestamp: {utc_now()}
{('- ' + notes) if notes else '- No additional notes provided.'}
"""
        write_text(approval_path, content)
        rc = run_update_context(project_dir, [
            "--gate", "gate1=approved",
            "--selected-concept", selected,
            "--current-phase", current_phase or "02_components",
            "--status", "active",
        ])
        return rc

    if decision_upper.startswith("OVERRIDE"):
        if not selected:
            raise SystemExit("Gate 1 OVERRIDE requires --selected-concept or a recoverable concept recommendation")
        ctx = current_context(project_dir)
        errors = pre_commit_gate1(ctx, selected)
        if errors:
            print(json.dumps({"ok": False, "pre_commit_errors": errors}, ensure_ascii=False, indent=2))
            return 1
        content = f"""# Gate 1 Concept Approval

## Project
{label}

## Decision
{decision_upper}

## Approved Concept
{selected}

## Decision Basis
User override applied by gate handler.

## Notes
- Decision timestamp: {utc_now()}
{('- ' + notes) if notes else '- Override recorded without extra notes.'}
"""
        write_text(approval_path, content)
        rc = run_update_context(project_dir, [
            "--gate", "gate1=approved",
            "--selected-concept", selected,
            "--current-phase", current_phase or "02_components",
            "--status", "active",
        ])
        return rc

    if decision_upper.startswith("REJECT"):
        content = f"""# Gate 1 Concept Approval

## Project
{label}

## Decision
REJECT

## Decision Basis
Concept package rejected for rework.

## Notes
- Decision timestamp: {utc_now()}
{('- ' + notes) if notes else '- Rework requested without extra notes.'}
"""
        write_text(approval_path, content)
        rc = run_update_context(project_dir, [
            "--gate", "gate1=rework_requested",
            "--current-phase", current_phase or "01_concept_gate",
            "--status", "waiting_for_user",
        ])
        return rc

    raise SystemExit(f"Unsupported Gate 1 decision: {decision}")


def apply_gate2(project_dir: Path, decision: str, notes: str | None, current_phase: str | None) -> int:
    decision_upper = decision.upper()
    approval_path = project_dir / "_shared" / "gate2_approval.md"
    label = project_label(project_dir)

    if decision_upper == "PROCEED":
        ctx = current_context(project_dir)
        errors = pre_commit_gate2(ctx)
        if errors:
            print(json.dumps({"ok": False, "pre_commit_errors": errors}, ensure_ascii=False, indent=2))
            return 1
        content = f"""# Gate 2 Approval

## Project
{label}

## Decision
PROCEED

## Decision Basis
Approved by user/orchestrator gate handler to continue to final synthesis.

## Notes
- Decision timestamp: {utc_now()}
{('- ' + notes) if notes else '- Proceeding with current safety/cost posture.'}
"""
        write_text(approval_path, content)
        return run_update_context(project_dir, [
            "--gate", "gate2=approved",
            "--current-phase", current_phase or "final",
            "--status", "active",
        ])

    if decision_upper.startswith("REDESIGN") or decision_upper.startswith("REDUCE SCOPE") or decision_upper.startswith("REDUCE_SCOPE"):
        content = f"""# Gate 2 Approval

## Project
{label}

## Decision
{decision_upper}

## Decision Basis
Gate 2 requires rework before final synthesis.

## Notes
- Decision timestamp: {utc_now()}
{('- ' + notes) if notes else '- Rework requested without extra notes.'}
"""
        write_text(approval_path, content)
        return run_update_context(project_dir, [
            "--gate", "gate2=rework_requested",
            "--current-phase", current_phase or "gate2_review",
            "--status", "waiting_for_user",
        ])

    raise SystemExit(f"Unsupported Gate 2 decision: {decision}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Apply a Gate 1 or Gate 2 decision and keep approval files/context in sync.")
    ap.add_argument("project_dir")
    ap.add_argument("gate", choices=["gate1", "gate2"])
    ap.add_argument("decision", help="APPROVE / OVERRIDE / REJECT for gate1, PROCEED / REDESIGN / REDUCE_SCOPE for gate2")
    ap.add_argument("--notes", help="Optional note to append to the decision file")
    ap.add_argument("--selected-concept", help="Optional concept text for Gate 1 OVERRIDE/APPROVE")
    ap.add_argument("--current-phase", help="Optional current_phase override to write into context")
    args = ap.parse_args()

    project_dir = Path(args.project_dir)
    if args.gate == "gate1":
        return apply_gate1(project_dir, args.decision, args.notes, args.selected_concept, args.current_phase)
    return apply_gate2(project_dir, args.decision, args.notes, args.current_phase)


if __name__ == "__main__":
    raise SystemExit(main())
