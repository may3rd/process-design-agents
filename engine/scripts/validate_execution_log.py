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

from workflow_state import PHASE_AGENT, PHASE_ORDER

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "process_design" / "execution_log_record.schema.json"
ALIAS_PHASE_AGENT = {"08_safety": "relief-sizing-specialist"}
OPENING_STATUSES = {"started", "retrying", "shortcut", "closeout_pending"}
TERMINAL_STATUSES = {"completed", "failed"}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def iter_records(path: Path) -> list[tuple[int, str, dict[str, Any] | None]]:
    rows = []
    for idx, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = raw.strip()
        if not stripped:
            rows.append((idx, raw, None))
            continue
        try:
            rows.append((idx, raw, json.loads(stripped)))
        except Exception:
            rows.append((idx, raw, None))
    return rows


def expected_agent_for_phase(phase: str) -> str | None:
    if phase in PHASE_AGENT:
        return PHASE_AGENT[phase]
    return ALIAS_PHASE_AGENT.get(phase)


def validate_record_schema(rec: dict[str, Any], validator: Any | None) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    if validator is not None:
        for err in sorted(validator.iter_errors(rec), key=lambda e: list(e.path)):
            path = ".".join(str(p) for p in err.path) or "$"
            messages.append({"level": "error", "code": "LOG_SCHEMA", "message": f"{path}: {err.message}"})
    else:
        for key in ["phase", "agent_id", "status", "timestamp"]:
            if key not in rec:
                messages.append({"level": "error", "code": "LOG_REQUIRED", "message": f"Missing required key: {key}"})
    return messages


def validate_sequence(rows: list[tuple[int, str, dict[str, Any] | None]]) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    last_status: dict[tuple[str, str], str] = {}

    for line_no, raw, rec in rows:
        if rec is None:
            if raw.strip():
                messages.append({"level": "error", "code": "LOG_JSON_INVALID", "message": "Invalid JSON line", "line": line_no})
            continue

        phase = str(rec.get("phase") or "")
        agent = str(rec.get("agent_id") or "")
        status = str(rec.get("status") or "")
        key = (phase, agent)

        expected_agent = expected_agent_for_phase(phase)
        if expected_agent and expected_agent != agent:
            messages.append({
                "level": "warning",
                "code": "LOG_AGENT_PHASE_MISMATCH",
                "message": f"Phase {phase} is usually owned by {expected_agent}, not {agent}",
                "line": line_no,
            })

        prev = last_status.get(key)
        if status == "completed":
            if prev not in {"started", "retrying", "closeout_pending", "shortcut", None}:
                messages.append({
                    "level": "warning",
                    "code": "LOG_COMPLETED_AFTER_UNEXPECTED_STATUS",
                    "message": f"completed followed unexpected prior status {prev!r}",
                    "line": line_no,
                })
            if "outputs" not in rec:
                messages.append({
                    "level": "warning",
                    "code": "LOG_COMPLETED_WITHOUT_OUTPUTS",
                    "message": "completed record has no outputs",
                    "line": line_no,
                })

        if status == "closeout_pending" and prev not in {"started", "retrying", "shortcut", None}:
            messages.append({
                "level": "warning",
                "code": "LOG_CLOSEOUT_PENDING_AFTER_UNEXPECTED_STATUS",
                "message": f"closeout_pending followed unexpected prior status {prev!r}",
                "line": line_no,
            })

        if status == "started" and prev == "started":
            messages.append({
                "level": "warning",
                "code": "LOG_DOUBLE_STARTED",
                "message": "started logged twice in a row for the same phase/agent",
                "line": line_no,
            })

        if status in TERMINAL_STATUSES and prev in TERMINAL_STATUSES:
            messages.append({
                "level": "warning",
                "code": "LOG_TERMINAL_AFTER_TERMINAL",
                "message": f"{status} logged after terminal status {prev!r} for the same phase/agent",
                "line": line_no,
            })

        last_status[key] = status

    return messages


def validate_log_path(log_path: Path) -> list[dict[str, Any]]:
    schema = load_json(SCHEMA_PATH)
    validator = Draft202012Validator(schema) if Draft202012Validator is not None else None
    rows = iter_records(log_path)
    messages: list[dict[str, Any]] = []

    valid_rows: list[tuple[int, str, dict[str, Any] | None]] = []
    for line_no, raw, rec in rows:
        if rec is None:
            if raw.strip():
                messages.append({"level": "error", "code": "LOG_JSON_INVALID", "message": "Invalid JSON line", "line": line_no})
            continue
        row_messages = validate_record_schema(rec, validator)
        for msg in row_messages:
            msg["line"] = line_no
        messages.extend(row_messages)
        valid_rows.append((line_no, raw, rec))

    messages.extend(validate_sequence(valid_rows))
    return messages


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate process-design execution_log.jsonl structure and event sequence.")
    ap.add_argument("project_dir")
    args = ap.parse_args()

    log_path = Path(args.project_dir) / "_shared" / "execution_log.jsonl"
    if not log_path.exists():
        print(json.dumps({
            "project_dir": str(Path(args.project_dir)),
            "ok": False,
            "messages": [{"level": "error", "code": "LOG_MISSING", "message": "Missing _shared/execution_log.jsonl"}]
        }, indent=2))
        return 1

    messages = validate_log_path(log_path)
    ok = not any(m["level"] == "error" for m in messages)
    print(json.dumps({
        "project_dir": str(Path(args.project_dir).resolve()),
        "ok": ok,
        "messages": messages,
    }, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
