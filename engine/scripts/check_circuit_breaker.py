#!/usr/bin/env python3
"""
check_circuit_breaker.py

Reads the execution log and checks whether any phase has hit the failure threshold.
If a phase has failed N times (default: 3), the circuit is OPEN — the orchestrator
must not retry that phase without user intervention.

Usage:
    python3 scripts/check_circuit_breaker.py "{PROJECT_DIR}"
    python3 scripts/check_circuit_breaker.py "{PROJECT_DIR}" --threshold 2
    python3 scripts/check_circuit_breaker.py "{PROJECT_DIR}" --phase 06_stream_properties
    python3 scripts/check_circuit_breaker.py "{PROJECT_DIR}" --report   # show counts without blocking
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

DEFAULT_THRESHOLD = 3   # open circuit after this many failures per phase
CIRCUIT_FILE = "_shared/.circuit_breaker"   # optional override via this file


def load_log(project_dir: Path) -> list[dict[str, Any]]:
    log_path = project_dir / "_shared" / "execution_log.jsonl"
    if not log_path.exists():
        return []
    records = []
    for line in log_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return records


def phase_key(rec: dict[str, Any]) -> str:
    """Normalise phase names so 08_relief and 08_safety are treated as the same."""
    p = rec.get("phase", "")
    aliases = {"08_relief": "08_safety", "08_safety_review": "08_safety"}
    return aliases.get(p, p)


def count_failures(records: list[dict[str, Any]], phase: str | None = None) -> dict[str, int]:
    """
    Count consecutive and total failures per phase.
    Returns dict: phase -> total_failure_count.
    """
    # Collect events in timestamp order, filtered by phase if specified
    events: list[tuple[str, str]] = []   # (phase_key, status)
    for rec in records:
        p = phase_key(rec)
        if phase is not None and p != phase:
            continue
        events.append((p, rec.get("status", "")))

    # Count failures per phase
    counts: dict[str, int] = {}
    for p, status in events:
        if status == "failed":
            counts[p] = counts.get(p, 0) + 1
    return counts


def check_circuit(
    project_dir: Path,
    threshold: int = DEFAULT_THRESHOLD,
    phase: str | None = None,
) -> dict[str, Any]:
    """
    Returns {
        "open": [phase, ...],    # phases whose failure count >= threshold
        "warn": [phase, ...],    # phases at threshold-1 failures (approaching open)
        "ok": true|false,        # false if any circuit is open
        "counts": {phase: N, ...}
    }
    """
    records = load_log(project_dir)
    counts = count_failures(records, phase=phase)

    open_phases: list[str] = []
    warn_phases: list[str] = []
    for p, n in counts.items():
        if n >= threshold:
            open_phases.append(p)
        elif n >= threshold - 1 and n > 0:
            warn_phases.append(p)

    return {
        "ok": len(open_phases) == 0,
        "open": sorted(open_phases),
        "warn": sorted(warn_phases),
        "counts": counts,
        "threshold": threshold,
    }


def format_report(result: dict[str, Any]) -> str:
    lines = ["Circuit Breaker Report", "=" * 40]
    counts = result.get("counts", {})
    if not counts:
        lines.append("  (no failures recorded)")
    else:
        for phase, n in sorted(counts.items()):
            if n >= result["threshold"]:
                status = f"🔴 OPEN (≥{n} failures)"
            elif n >= result["threshold"] - 1:
                status = f"🟡 WARNING ({n} failures — 1 away from open)"
            else:
                status = f"✅ closed ({n} failures)"
            lines.append(f"  {phase}: {status}")

    if result["open"]:
        lines.append(f"\nBlocked phases: {', '.join(result['open'])}")
        lines.append("These phases require user intervention before they can be retried.")

    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Check circuit-breaker state for process-design phases.")
    ap.add_argument("project_dir")
    ap.add_argument("--threshold", type=int, default=DEFAULT_THRESHOLD,
                     help=f"Failure count that opens the circuit (default: {DEFAULT_THRESHOLD})")
    ap.add_argument("--phase",
                     help="Only check a specific phase")
    ap.add_argument("--report", action="store_true",
                     help="Show a human-readable report without blocking")
    args = ap.parse_args()

    project_dir = Path(args.project_dir)
    if not project_dir.exists():
        print(json.dumps({"ok": False, "error": f"Project not found: {project_dir}"}))
        return 1

    result = check_circuit(project_dir, threshold=args.threshold, phase=args.phase)

    if args.report:
        print(format_report(result))
        return 0 if result["ok"] else 1

    # JSON machine-readable output (for script consumption)
    print(json.dumps({
        "project_dir": str(project_dir),
        "ok": result["ok"],
        "open": result["open"],
        "warn": result["warn"],
        "counts": result["counts"],
        "threshold": result["threshold"],
    }, indent=2, default=str))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
