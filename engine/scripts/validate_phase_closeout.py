#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHASE_VALIDATOR = ROOT / "scripts" / "validate_phase_contract.py"
RUN_VALIDATOR = ROOT / "scripts" / "validate_design_run.py"


def run_step(cmd: list[str]) -> int:
    print(f"$ {' '.join(cmd)}")
    return subprocess.run(cmd, check=False).returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="Run both per-phase contract validation and scoped run validation.")
    ap.add_argument("project_dir")
    ap.add_argument("phase")
    ap.add_argument("--allow-dry-run-shortcut", action="store_true")
    ap.add_argument("--fail-on-warning-code", action="append", default=[])
    args = ap.parse_args()

    phase_cmd = [sys.executable, str(PHASE_VALIDATOR), args.project_dir, args.phase]
    if args.allow_dry_run_shortcut:
        phase_cmd.append("--allow-dry-run-shortcut")

    rc1 = run_step(phase_cmd)
    if rc1 != 0:
        return rc1

    run_cmd = [sys.executable, str(RUN_VALIDATOR), args.project_dir, "--phase", args.phase]
    for code in args.fail_on_warning_code:
        run_cmd.extend(["--fail-on-warning-code", code])
    rc2 = run_step(run_cmd)
    return rc2


if __name__ == "__main__":
    raise SystemExit(main())
