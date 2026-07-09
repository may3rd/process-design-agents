#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

try:
    from jsonschema import Draft202012Validator  # type: ignore
except Exception:
    Draft202012Validator = None

from workflow_state import PHASE_ORDER

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "process_design" / "context.schema.json"

ALLOWED_CURRENT_PHASES = set(PHASE_ORDER) | {"01_concept_gate", "gate2_review", "08_safety", None}
COMPLETED_PHASE_ALIASES = {"08_safety"}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def mini_validate_schema(schema: dict[str, Any], instance: Any) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    required = schema.get("required", [])
    props = schema.get("properties", {})
    if not isinstance(instance, dict):
        return [{"level": "error", "code": "CONTEXT_NOT_OBJECT", "message": "context.json must be a JSON object"}]
    for key in required:
        if key not in instance:
            messages.append({"level": "error", "code": "CONTEXT_REQUIRED", "message": f"Missing required key: {key}"})
    for key, subschema in props.items():
        if key not in instance:
            continue
        value = instance[key]
        allowed = subschema.get("enum")
        if allowed is not None and value not in allowed:
            messages.append({"level": "error", "code": "CONTEXT_ENUM", "message": f"Invalid value for {key}: {value!r}"})
    return messages


def validate_invariants(ctx: dict[str, Any]) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    phases_completed = list(ctx.get("phases_completed") or [])
    gate_state = ctx.get("gate_state") or {}
    current_phase = ctx.get("current_phase")
    status = ctx.get("status")
    selected_concept = ctx.get("selected_concept")

    if current_phase not in ALLOWED_CURRENT_PHASES:
        messages.append({"level": "error", "code": "CONTEXT_PHASE_UNKNOWN", "message": f"Unknown current_phase: {current_phase!r}"})

    seen: set[str] = set()
    for phase in phases_completed:
        if phase in seen:
            messages.append({"level": "error", "code": "CONTEXT_PHASE_DUPLICATE", "message": f"Duplicate phase in phases_completed: {phase}"})
        seen.add(phase)
        if phase not in PHASE_ORDER and phase not in COMPLETED_PHASE_ALIASES:
            messages.append({"level": "error", "code": "CONTEXT_PHASE_INVALID", "message": f"Invalid completed phase: {phase}"})

    order_positions = [PHASE_ORDER.index(p) for p in phases_completed if p in PHASE_ORDER]
    if order_positions != sorted(order_positions):
        messages.append({"level": "warning", "code": "CONTEXT_PHASE_ORDER_NONMONOTONIC", "message": "phases_completed is not in canonical phase order"})

    if gate_state.get("gate1") == "approved" and not selected_concept:
        messages.append({"level": "error", "code": "CONTEXT_SELECTED_CONCEPT_REQUIRED", "message": "selected_concept is required when gate1=approved"})

    if current_phase == "01_concept_gate" and gate_state.get("gate1") != "awaiting_user":
        messages.append({"level": "warning", "code": "CONTEXT_GATE1_PHASE_MISMATCH", "message": "current_phase is 01_concept_gate but gate1 is not awaiting_user"})

    if current_phase == "gate2_review" and gate_state.get("gate2") != "awaiting_user":
        messages.append({"level": "warning", "code": "CONTEXT_GATE2_PHASE_MISMATCH", "message": "current_phase is gate2_review but gate2 is not awaiting_user"})

    if status == "waiting_for_user" and gate_state.get("gate1") != "awaiting_user" and gate_state.get("gate2") != "awaiting_user":
        messages.append({"level": "warning", "code": "CONTEXT_WAITING_WITHOUT_GATE", "message": "status=waiting_for_user but no gate is awaiting_user"})

    if status == "complete" and "final" not in phases_completed:
        messages.append({"level": "warning", "code": "CONTEXT_COMPLETE_WITHOUT_FINAL", "message": "status=complete but final is not in phases_completed"})

    if gate_state.get("gate2") == "approved" and gate_state.get("gate1") != "approved":
        messages.append({"level": "error", "code": "CONTEXT_GATE_APPROVAL_ORDER", "message": "gate2 cannot be approved before gate1 is approved"})

    return messages


def validate_context_data(ctx: Any) -> list[dict[str, str]]:
    schema = load_json(SCHEMA_PATH)
    messages: list[dict[str, str]] = []
    if Draft202012Validator is not None:
        validator = Draft202012Validator(schema)
        for err in sorted(validator.iter_errors(ctx), key=lambda e: list(e.path)):
            path = ".".join(str(p) for p in err.path) or "$"
            messages.append({"level": "error", "code": "CONTEXT_SCHEMA", "message": f"{path}: {err.message}"})
    else:
        messages.extend(mini_validate_schema(schema, ctx))

    if isinstance(ctx, dict):
        messages.extend(validate_invariants(ctx))
    return messages


def validate_context_path(ctx_path: Path) -> tuple[bool, list[dict[str, str]]]:
    if not ctx_path.exists():
        return False, [{"level": "error", "code": "CONTEXT_MISSING", "message": "Missing _shared/context.json"}]
    try:
        ctx = json.loads(ctx_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, [{"level": "error", "code": "CONTEXT_JSON_INVALID", "message": f"Invalid context.json: {exc}"}]
    messages = validate_context_data(ctx)
    errors = [m for m in messages if m.get("level") == "error"]
    return len(errors) == 0, messages


def pre_commit_gate1(ctx: dict[str, Any], selected_concept: str | None) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    if not selected_concept:
        messages.append({"level": "error", "code": "GATE1_APPLY_REQUIRES_CONCEPT", "message": "Gate 1 approval requires a selected_concept"})
        return messages
    trial = dict(ctx)
    trial["gate_state"] = dict(ctx.get("gate_state") or {})
    trial["gate_state"]["gate1"] = "approved"
    trial["selected_concept"] = selected_concept
    messages.extend(validate_context_data(trial))
    return messages


def pre_commit_gate2(ctx: dict[str, Any]) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    gate_state = ctx.get("gate_state") or {}
    if gate_state.get("gate1") != "approved":
        messages.append({"level": "error", "code": "GATE2_REQUIRES_GATE1", "message": "Gate 2 can only be approved after Gate 1 is approved"})
    trial = dict(ctx)
    trial["gate_state"] = dict(gate_state)
    trial["gate_state"]["gate2"] = "approved"
    messages.extend(validate_context_data(trial))
    return messages


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate process-design _shared/context.json structure and invariants.")
    ap.add_argument("project_dir")
    args = ap.parse_args()

    ctx_path = Path(args.project_dir) / "_shared" / "context.json"
    if not ctx_path.exists():
        print(json.dumps({
            "project_dir": str(Path(args.project_dir)),
            "ok": False,
            "messages": [{"level": "error", "code": "CONTEXT_MISSING", "message": "Missing _shared/context.json"}]
        }, indent=2))
        return 1

    try:
        ctx = load_json(ctx_path)
    except Exception as exc:
        print(json.dumps({
            "project_dir": str(Path(args.project_dir)),
            "ok": False,
            "messages": [{"level": "error", "code": "CONTEXT_JSON_INVALID", "message": f"Invalid context.json: {exc}"}]
        }, indent=2))
        return 1

    messages = validate_context_data(ctx)
    ok = not any(m["level"] == "error" for m in messages)
    print(json.dumps({
        "project_dir": str(Path(args.project_dir).resolve()),
        "ok": ok,
        "messages": messages,
    }, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
