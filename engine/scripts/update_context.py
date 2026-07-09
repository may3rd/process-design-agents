#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from validate_context import validate_context_data
from workflow_state import PHASE_ORDER


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def set_nested(d: dict[str, Any], path: str, value: Any) -> None:
    parts = path.split('.')
    cur = d
    for part in parts[:-1]:
        nxt = cur.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[part] = nxt
        cur = nxt
    cur[parts[-1]] = value


def parse_value(raw: str) -> Any:
    lowered = raw.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if lowered == "null":
        return None
    try:
        return json.loads(raw)
    except Exception:
        return raw


def normalize_phases(phases: list[Any]) -> list[Any]:
    phase_order_with_aliases = {phase: idx for idx, phase in enumerate(PHASE_ORDER)}
    phase_order_with_aliases["08_safety"] = phase_order_with_aliases.get("08_safety_review", len(PHASE_ORDER))

    known = [p for p in phases if p in phase_order_with_aliases]
    unknown = [p for p in phases if p not in phase_order_with_aliases]
    known_sorted = sorted(dict.fromkeys(known), key=lambda p: phase_order_with_aliases[p])
    unknown_kept = list(dict.fromkeys(unknown))
    return known_sorted + unknown_kept


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("project_dir")
    ap.add_argument("--status")
    ap.add_argument("--current-phase")
    ap.add_argument("--current-agent")
    ap.add_argument("--selected-concept")
    ap.add_argument("--dry-run", choices=["true", "false"])
    ap.add_argument("--execution-mode")
    ap.add_argument("--gate", action="append", default=[], help="gate path assignment, e.g. gate1=approved or gate_state.gate2=awaiting_user")
    ap.add_argument("--set", action="append", default=[], help="nested assignment, e.g. notes=[] or budget_status=OVER_BUDGET")
    ap.add_argument("--append-phase", action="append", default=[])
    ap.add_argument("--append-note", action="append", default=[])
    args = ap.parse_args()

    project_dir = Path(args.project_dir)
    shared = project_dir / "_shared"
    shared.mkdir(parents=True, exist_ok=True)
    ctx_path = shared / "context.json"

    original_text = ctx_path.read_text(encoding="utf-8") if ctx_path.exists() else None

    if ctx_path.exists():
        ctx = json.loads(ctx_path.read_text())
    else:
        ctx = {
            "project_name": project_dir.name,
            "project_dir": str(project_dir),
            "created_at": iso_now(),
            "updated_at": iso_now(),
            "status": "active",
            "phases_completed": [],
            "current_phase": None,
            "current_agent": "process-orchestrator",
            "execution_mode": "multi-agent",
            "dry_run": False,
            "gate_state": {"gate1": "pending", "gate2": "not_applicable"},
            "selected_concept": None,
            "notes": [],
        }

    if args.status:
        ctx["status"] = args.status
    if args.current_phase:
        ctx["current_phase"] = args.current_phase
    if args.current_agent:
        ctx["current_agent"] = args.current_agent
    if args.selected_concept:
        ctx["selected_concept"] = args.selected_concept
    if args.dry_run:
        ctx["dry_run"] = args.dry_run == "true"
    if args.execution_mode:
        ctx["execution_mode"] = args.execution_mode

    phases_completed = ctx.setdefault("phases_completed", [])
    for phase in args.append_phase:
        if phase not in phases_completed:
            phases_completed.append(phase)
    ctx["phases_completed"] = normalize_phases(phases_completed)

    notes = ctx.setdefault("notes", [])
    for note in args.append_note:
        notes.append(note)

    for item in args.gate:
        if "=" not in item:
            raise SystemExit(f"Invalid --gate assignment: {item}")
        key, raw = item.split("=", 1)
        path = key if key.startswith("gate_state.") else f"gate_state.{key}"
        set_nested(ctx, path, parse_value(raw))

    for item in args.set:
        if "=" not in item:
            raise SystemExit(f"Invalid --set assignment: {item}")
        key, raw = item.split("=", 1)
        set_nested(ctx, key, parse_value(raw))

    ctx["updated_at"] = iso_now()
    new_text = json.dumps(ctx, ensure_ascii=False, indent=2) + "\n"
    # Atomic write: write to a temp file in the same directory, then os.replace().
    # This guarantees ctx_path is never left in a partially-written state.
    tmp_fd, tmp_path = tempfile.mkstemp(
        dir=ctx_path.parent,
        prefix=".ctx_write_",
        suffix=".tmp",
    )
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as fh:
            fh.write(new_text)
        os.replace(tmp_path, ctx_path)  # atomic on POSIX; overwrites ctx_path
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise

    messages = validate_context_data(ctx)
    errors = [m for m in messages if m.get("level") == "error"]
    if errors:
        if original_text is None:
            ctx_path.unlink(missing_ok=True)
        else:
            ctx_path.write_text(original_text, encoding="utf-8")
        print(json.dumps({
            "ok": False,
            "context": str(ctx_path),
            "errors": errors,
            "rolled_back": True,
        }, ensure_ascii=False, indent=2))
        return 1

    print(json.dumps({"ok": True, "context": str(ctx_path), "updated": ctx, "validation_messages": messages}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
