#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"

SCRIPT_MAP: dict[str, list[str]] = {
    "context": ["validate_context.py"],
    "execution_log": ["validate_execution_log.py"],
    "design_run": ["validate_design_run.py"],
}

DEFAULT_CHECKS = ["context", "execution_log", "design_run"]


def run_check(script_name: str, project_dir: Path) -> dict[str, Any]:
    script_path = SCRIPTS_DIR / script_name
    if not script_path.exists():
        return {
            "ok": False,
            "skipped": True,
            "reason": f"Script not found: {script_path}",
        }
    result = subprocess.run(
        [sys.executable, str(script_path), str(project_dir)],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    try:
        data = json.loads(result.stdout) if result.stdout.strip() else {}
    except Exception:
        data = {"ok": False, "parse_error": result.stdout}
    return {
        "ok": data.get("ok", False) if isinstance(data, dict) else False,
        "returncode": result.returncode,
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip() if result.stderr else None,
        "data": data,
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Run one or more validators against a process-design project."
    )
    ap.add_argument("project_dir")
    ap.add_argument(
        "--check",
        action="append",
        choices=list(SCRIPT_MAP.keys()),
        default=None,
        help="Which checks to run (default: all)",
    )
    ap.add_argument(
        "--gate",
        action="store_true",
        help="Also validate gate readiness (gate1 + gate2 context flags)",
    )
    ap.add_argument(
        "--orphan",
        action="store_true",
        help="Also check for orphaned specialist sessions (started but never completed/failed)",
    )
    ap.add_argument(
        "--summary",
        action="store_true",
        help="Show only pass/fail per check and a overall verdict",
    )
    args = ap.parse_args()

    checks = args.check or DEFAULT_CHECKS
    project_dir = Path(args.project_dir)

    results: dict[str, Any] = {}
    all_ok = True

    for check in checks:
        scripts = SCRIPT_MAP[check]
        check_results: list[dict[str, Any]] = []
        for script in scripts:
            r = run_check(script, project_dir)
            check_results.append(r)
            if not r.get("ok", False):
                all_ok = False
        results[check] = check_results[0] if len(check_results) == 1 else check_results

    if args.gate:
        from validate_context import validate_context_data
        from workflow_state import PHASE_ORDER

        ctx_path = project_dir / "_shared" / "context.json"
        gate_result: dict[str, Any] = {"ok": True, "gate1_ready": False, "gate2_ready": False, "notes": []}
        if ctx_path.exists():
            try:
                ctx = json.loads(ctx_path.read_text(encoding="utf-8"))
                messages = validate_context_data(ctx)
                gate_errors = [m for m in messages if m.get("level") == "error"]
                if gate_errors:
                    gate_result["ok"] = False
                    gate_result["context_errors"] = gate_errors
                gate_state = ctx.get("gate_state", {})
                gate1 = gate_state.get("gate1", "")
                gate2 = gate_state.get("gate2", "")
                phases = ctx.get("phases_completed", [])
                selected = ctx.get("selected_concept")
                current = ctx.get("current_phase", "")

                if gate1 == "approved":
                    gate_result["gate1_ready"] = True
                elif gate1 == "pending":
                    missing_gate1 = [p for p in PHASE_ORDER if PHASE_ORDER[p].get("gate") == 1 and p not in phases]
                    if missing_gate1:
                        gate_result["notes"].append(f"Gate 1 not reached: missing {missing_gate1}")
                    else:
                        gate_result["notes"].append("Gate 1 is pending")

                if gate2 == "approved":
                    gate_result["gate2_ready"] = True
                elif gate1 == "approved" and not gate2:
                    if "01_concept" not in phases:
                        gate_result["notes"].append("Gate 2 not started: concept phase not complete")
                    elif not selected:
                        gate_result["notes"].append("Gate 2 not started: no selected_concept")
                    else:
                        gate_result["notes"].append("Gate 2 is pending")

                gate_result["gate1_state"] = gate1 or "unset"
                gate_result["gate2_state"] = gate2 or "unset"
                gate_result["selected_concept"] = selected
                gate_result["current_phase"] = current
                gate_result["phases_completed"] = phases

                if not gate_result["gate2_ready"] and gate_result["gate1_ready"]:
                    all_ok = False
            except Exception as exc:
                gate_result = {"ok": False, "error": str(exc)}
        else:
            gate_result = {"ok": False, "skipped": True, "reason": "context.json not found"}
        results["gate"] = gate_result
        if not gate_result.get("ok", False):
            all_ok = False

    if args.orphan:
        health_script = SCRIPTS_DIR / "check_session_health.py"
        orphan_result: dict[str, Any] = {"ok": True, "orphaned_count": 0, "in_progress_count": 0, "notes": []}
        if not health_script.exists():
            orphan_result = {"ok": False, "skipped": True, "reason": f"Script not found: {health_script}"}
        else:
            proc = subprocess.run(
                [sys.executable, str(health_script), str(project_dir), "--check-active"],
                capture_output=True, text=True, check=False, timeout=60,
            )
            try:
                data = json.loads(proc.stdout) if proc.stdout.strip() else {}
                orphan_result = {
                    "ok": data.get("orphaned_count", 1) == 0,
                    "orphaned_count": data.get("orphaned_count", 0),
                    "in_progress_count": data.get("in_progress_count", 0),
                    "orphaned": data.get("orphaned", []),
                    "in_progress": data.get("in_progress", []),
                }
                for line in data.get("summary", []):
                    orphan_result["notes"].append(line)
                if orphan_result["orphaned_count"] > 0:
                    all_ok = False
            except Exception as exc:
                orphan_result = {"ok": False, "error": str(exc), "stderr": proc.stderr}
        results["orphan"] = orphan_result
        if not orphan_result.get("ok", False):
            all_ok = False

    if args.summary:
        print("Process Design Project State Summary")
        print("=" * 44)
        print(f"Project: {project_dir.name}")
        print()
        for check, result in results.items():
            if isinstance(result, list):
                ok = all(r.get("ok", False) for r in result)
                label = "✓" if ok else "✗"
                print(f"  [{label}] {check}")
            else:
                label = "✓" if result.get("ok", False) else "✗"
                print(f"  [{label}] {check}")
                if not result.get("ok", False) and result.get("reason"):
                    print(f"      → {result.get('reason')}")
                if check == "gate" and result.get("notes"):
                    for note in result["notes"]:
                        print(f"      → {note}")
        print()
        verdict = "PASS" if all_ok else "FAIL"
        print(f"Overall: {verdict}")
    else:
        print(json.dumps({"project_dir": str(project_dir.resolve()), "all_ok": all_ok, "results": results}, indent=2, default=str))

    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
