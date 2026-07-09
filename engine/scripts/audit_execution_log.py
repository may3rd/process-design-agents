#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
VALIDATE_LOG = ROOT / "scripts" / "validate_execution_log.py"

RUN_OPENING_STATUSES = {"started", "retrying", "shortcut", "closeout_pending"}


@dataclass
class Finding:
    kind: str
    line: int
    message: str
    record: dict[str, Any]
    removable: bool = False


@dataclass
class RecordLine:
    line_no: int
    raw: str
    data: dict[str, Any] | None


def load_lines(path: Path) -> list[RecordLine]:
    rows: list[RecordLine] = []
    for idx, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = raw.strip()
        if not stripped:
            rows.append(RecordLine(idx, raw, None))
            continue
        try:
            data = json.loads(stripped)
        except Exception:
            data = None
        rows.append(RecordLine(idx, raw, data))
    return rows


def phase_agent_key(rec: dict[str, Any]) -> tuple[str, str]:
    return (str(rec.get("phase") or ""), str(rec.get("agent_id") or ""))


def completion_fingerprint(rec: dict[str, Any]) -> tuple[Any, ...]:
    outputs = tuple(rec.get("outputs") or [])
    note = rec.get("note")
    details = rec.get("details")
    return (rec.get("phase"), rec.get("agent_id"), outputs, note, json.dumps(details, sort_keys=True) if details is not None else None)


def audit(rows: list[RecordLine]) -> tuple[list[Finding], set[int]]:
    findings: list[Finding] = []
    removable_lines: set[int] = set()
    last_opening_index: dict[tuple[str, str], int] = {}
    last_completed: dict[tuple[str, str], tuple[int, tuple[Any, ...], dict[str, Any]]] = {}

    for row in rows:
        if row.data is None:
            if row.raw.strip():
                findings.append(Finding("invalid_json", row.line_no, "Invalid JSON line", {"raw": row.raw}))
            continue

        rec = row.data
        status = rec.get("status")
        key = phase_agent_key(rec)

        if not key[0] or not key[1]:
            findings.append(Finding("missing_key_fields", row.line_no, "Record missing phase or agent_id", rec))
            continue

        if status in RUN_OPENING_STATUSES:
            last_opening_index[key] = row.line_no

        if status == "completed":
            fp = completion_fingerprint(rec)
            prev = last_completed.get(key)
            if prev is not None:
                prev_line, prev_fp, _prev_rec = prev
                last_open = last_opening_index.get(key, 0)
                if prev_fp == fp and last_open <= prev_line:
                    findings.append(Finding(
                        "duplicate_completed",
                        row.line_no,
                        f"Duplicate completed record for {key[0]} / {key[1]} with no new run-opening event since line {prev_line}",
                        rec,
                        removable=True,
                    ))
                    removable_lines.add(row.line_no)
                else:
                    findings.append(Finding(
                        "recompleted_phase",
                        row.line_no,
                        f"Additional completed record for {key[0]} / {key[1]} after prior completion at line {prev_line}",
                        rec,
                        removable=False,
                    ))
            last_completed[key] = (row.line_no, fp, rec)

    return findings, removable_lines


def apply_cleanup(path: Path, rows: list[RecordLine], removable_lines: set[int]) -> Path:
    backup = path.with_suffix(path.suffix + ".bak")
    shutil.copy2(path, backup)
    kept = [row.raw for row in rows if row.line_no not in removable_lines]
    path.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")
    return backup


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit and optionally clean execution_log.jsonl for duplicate closeout artifacts.")
    ap.add_argument("project_dir")
    ap.add_argument("--apply", action="store_true", help="Rewrite execution_log.jsonl after creating a .bak backup")
    args = ap.parse_args()

    log_path = Path(args.project_dir) / "_shared" / "execution_log.jsonl"
    if not log_path.exists():
        raise SystemExit(f"Missing execution log: {log_path}")

    validation = subprocess.run([sys.executable, str(VALIDATE_LOG), str(Path(args.project_dir))], capture_output=True, text=True, check=False)
    validation_result = None
    if validation.stdout.strip():
        try:
            validation_result = json.loads(validation.stdout)
        except Exception:
            validation_result = {"ok": False, "messages": [{"level": "error", "code": "LOG_VALIDATOR_OUTPUT_INVALID", "message": validation.stdout.strip()}]}

    rows = load_lines(log_path)
    findings, removable_lines = audit(rows)

    result: dict[str, Any] = {
        "log": str(log_path),
        "validation": validation_result,
        "findings": [
            {
                "kind": f.kind,
                "line": f.line,
                "message": f.message,
                "removable": f.removable,
                "record": f.record,
            }
            for f in findings
        ],
        "summary": {
            "total_findings": len(findings),
            "removable_findings": sum(1 for f in findings if f.removable),
            "applied": False,
        },
    }

    if args.apply and validation.returncode != 0:
        result["summary"]["apply_blocked"] = True
        result["summary"]["apply_blocked_reason"] = "execution_log validation failed; fix structural issues before cleanup"
    elif args.apply and removable_lines:
        backup = apply_cleanup(log_path, rows, removable_lines)
        result["summary"]["applied"] = True
        result["summary"]["removed_lines"] = sorted(removable_lines)
        result["summary"]["backup"] = str(backup)

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
