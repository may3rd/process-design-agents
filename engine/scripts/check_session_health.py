#!/usr/bin/env python3
"""
check_session_health.py

Detects orphaned specialist runs — phases logged as `started` in execution_log.jsonl
but never recorded as `completed` or `failed`. Also checks whether orphaned sessions
are still alive via `openclaw sessions list`.

Usage:
    python3 scripts/check_session_health.py "/path/to/project"
    python3 scripts/check_session_health.py "/path/to/project" --check-active  # also ping sessions list
    python3 scripts/check_session_health.py "/path/to/project" --mark-orphaned  # log orphaned events
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ORPHAN_THRESHOLD_SECONDS = 300  # Flag as orphaned if started > 5 min ago and no completion


def get_active_sessions() -> dict[str, dict[str, Any]]:
    """Call `openclaw sessions list` and return a dict keyed by sessionKey."""
    try:
        result = subprocess.run(
            ["openclaw", "sessions", "list", "--json"],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        if result.returncode != 0:
            return {}
        data = json.loads(result.stdout)
        sessions = data.get("sessions", data) if isinstance(data, dict) else data
        if isinstance(sessions, list):
            return {s.get("sessionKey", s.get("key", "")): s for s in sessions}
        return {}
    except Exception:
        return {}


def parse_log(project_dir: Path) -> list[dict[str, Any]]:
    """Read execution_log.jsonl and return all entries sorted by time."""
    log_path = project_dir / "_shared" / "execution_log.jsonl"
    if not log_path.exists():
        return []

    entries = []
    with open(log_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    # Sort by timestamp if available
    entries.sort(key=lambda e: e.get("timestamp", ""))
    return entries


def detect_orphaned_sessions(
    project_dir: Path,
    check_active: bool = False,
    mark_orphaned: bool = False,
) -> dict[str, Any]:
    """
    Returns a dict with:
      - orphaned: list of phases that started but never completed/failed
      - in_progress: list of started phases that may still be running
      - summary: one-line verdicts per phase
    """
    entries = parse_log(project_dir)

    # Build a dict of phase -> most recent event
    phase_last_event: dict[str, dict[str, Any]] = {}
    for entry in entries:
        phase = entry.get("phase", "")
        if not phase:
            continue
        phase_last_event[phase] = entry

    # Find phases that are "started" but not "completed" or "failed"
    started_phases = [p for p, e in phase_last_event.items() if e.get("event") == "started"]
    finished_phases = {
        p for p, e in phase_last_event.items()
        if e.get("event") in ("completed", "failed", "closeout_pending", "orphaned")
    }
    orphaned_phases = [p for p in started_phases if p not in finished_phases]

    active_sessions: dict[str, dict[str, Any]] = {}
    if check_active and orphaned_phases:
        active_sessions = get_active_sessions()

    now_ts = datetime.now(timezone.utc).isoformat()

    orphaned: list[dict[str, Any]] = []
    in_progress: list[dict[str, Any]] = []

    for phase in orphaned_phases:
        entry = phase_last_event[phase]
        agent = entry.get("agent", "unknown")
        session_key = entry.get("session_key", "")
        started_at = entry.get("timestamp", "")
        elapsed = "unknown"

        if started_at:
            try:
                start_dt = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
                elapsed_sec = (datetime.now(timezone.utc) - start_dt).total_seconds()
                elapsed = f"{int(elapsed_sec)}s"
            except Exception:
                pass

        is_alive = bool(session_key and session_key in active_sessions)

        record: dict[str, Any] = {
            "phase": phase,
            "agent": agent,
            "session_key": session_key,
            "started_at": started_at,
            "elapsed": elapsed,
            "session_alive": is_alive,
            "checked_at": now_ts,
        }

        if is_alive:
            in_progress.append(record)
        else:
            orphaned.append(record)

    # Build summary
    summary_lines: list[str] = []
    for phase in sorted(orphaned_phases):
        entry = phase_last_event[phase]
        agent = entry.get("agent", "unknown")
        session_key = entry.get("session_key", "")
        is_alive = session_key in active_sessions if session_key else False

        if is_alive:
            status = "🟡 IN PROGRESS"
        else:
            status = "🔴 ORPHANED"
        summary_lines.append(f"  {status}  {phase} ({agent}) — session={session_key or 'none'}")

    result: dict[str, Any] = {
        "project": str(project_dir),
        "orphaned_count": len(orphaned),
        "in_progress_count": len(in_progress),
        "orphaned": orphaned,
        "in_progress": in_progress,
        "summary": summary_lines,
        "checked_at": now_ts,
    }

    # If --mark-orphaned, append orphaned entries to the log
    if mark_orphaned and orphaned:
        log_path = project_dir / "_shared" / "execution_log.jsonl"
        for record in orphaned:
            log_entry = {
                "phase": record["phase"],
                "agent": record["agent"],
                "event": "orphaned",
                "timestamp": now_ts,
                "session_key": record["session_key"],
                "note": f"Session {record['session_key'] or 'none'} did not complete. "
                        f"Marked orphaned at {now_ts}.",
            }
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
        result["orphaned_logged"] = True

    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="Check for orphaned specialist sessions.")
    ap.add_argument("project_dir", help="Path to the process-design project folder")
    ap.add_argument(
        "--check-active",
        action="store_true",
        help="Also ping openclaw sessions list to see if orphaned sessions are still alive",
    )
    ap.add_argument(
        "--mark-orphaned",
        action="store_true",
        help="Append 'orphaned' events to execution_log.jsonl for each dead session",
    )
    ap.add_argument(
        "--summary",
        action="store_true",
        help="Show compact summary only",
    )
    args = ap.parse_args()

    project_dir = Path(args.project_dir)
    if not project_dir.exists():
        print(json.dumps({"ok": False, "error": f"Project dir not found: {project_dir}"}))
        return 1

    result = detect_orphaned_sessions(
        project_dir,
        check_active=args.check_active,
        mark_orphaned=args.mark_orphaned,
    )

    if args.summary:
        print(f"Project: {project_dir.name}")
        print(f"Orphaned: {result['orphaned_count']} | In Progress: {result['in_progress_count']}")
        for line in result["summary"]:
            print(line)
        print()
        verdict = "CLEAN" if result["orphaned_count"] == 0 else "ORPHANED SESSIONS FOUND"
        print(f"Verdict: {verdict}")
    else:
        print(json.dumps(result, indent=2, default=str))

    return 0 if result["orphaned_count"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
