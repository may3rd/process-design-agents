#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from validate_execution_log import validate_log_path


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("project_dir")
    ap.add_argument("phase")
    ap.add_argument("agent_id")
    ap.add_argument("status", choices=["started", "closeout_pending", "completed", "failed", "retrying", "shortcut"])
    ap.add_argument("--outputs", nargs="*", default=[])
    ap.add_argument("--note", default=None)
    ap.add_argument("--details-json", default=None)
    ap.add_argument("--session-key", default=None, help="Session key of the spawned sub-agent (for orphan detection)")
    ap.add_argument("--timeout", type=int, default=None, help="Timeout in seconds for this phase")
    args = ap.parse_args()

    project_dir = Path(args.project_dir)
    shared = project_dir / "_shared"
    shared.mkdir(parents=True, exist_ok=True)
    log_path = shared / "execution_log.jsonl"

    rec: dict[str, object] = {
        "phase": args.phase,
        "agent_id": args.agent_id,
        "status": args.status,
        "timestamp": iso_now(),
    }
    if args.outputs:
        rec["outputs"] = args.outputs
    if args.note:
        rec["note"] = args.note
    if args.session_key:
        rec["session_key"] = args.session_key
    if args.timeout:
        rec["timeout_seconds"] = args.timeout
    if args.details_json:
        try:
            rec["details"] = json.loads(args.details_json)
        except Exception as e:
            raise SystemExit(f"Invalid --details-json: {e}")

    original_text = log_path.read_text(encoding="utf-8") if log_path.exists() else None
    new_line = json.dumps(rec, ensure_ascii=False) + "\n"
    with log_path.open("a", encoding="utf-8") as f:
        f.write(new_line)

    messages = validate_log_path(log_path)
    errors = [m for m in messages if m.get("level") == "error"]
    if errors:
        if original_text is None:
            log_path.unlink(missing_ok=True)
        else:
            log_path.write_text(original_text, encoding="utf-8")
        print(json.dumps({
            "ok": False,
            "log": str(log_path),
            "record": rec,
            "errors": errors,
            "rolled_back": True,
        }, ensure_ascii=False, indent=2))
        return 1

    print(json.dumps({"ok": True, "log": str(log_path), "record": rec, "validation_messages": messages}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
