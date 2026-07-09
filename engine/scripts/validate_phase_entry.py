#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from workflow_state import DOWNSTREAM_GATE1_PHASES, PHASE_AGENT, PHASE_ORDER, PHASE_REQUIRED_FILES

COMPLETED_PHASE_ALIASES = {"08_safety": "08_relief"}


def load_json(path: Path) -> Any | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None

def main() -> int:
    ap = argparse.ArgumentParser(description="Validate whether a process-design phase is allowed to start.")
    ap.add_argument("project_dir")
    ap.add_argument("phase", choices=PHASE_ORDER)
    args = ap.parse_args()

    project_dir = Path(args.project_dir)
    phase = args.phase
    errors: list[str] = []
    warnings: list[str] = []

    context = load_json(project_dir / "_shared" / "context.json") or {}
    phases_completed = set(context.get("phases_completed") or [])
    gate_state = context.get("gate_state") or {}
    selected_concept = context.get("selected_concept")
    dry_run = bool(context.get("dry_run", False))

    for rel in PHASE_REQUIRED_FILES.get(phase, []):
        if not (project_dir / rel).exists():
            errors.append(f"Missing prerequisite file: {rel}")

    # Allow alias forms for completed-phase checks
    phases_completed_raw = context.get("phases_completed") or []
    phases_completed = set()
    for p in phases_completed_raw:
        phases_completed.add(p)
        if p in COMPLETED_PHASE_ALIASES:
            phases_completed.add(COMPLETED_PHASE_ALIASES[p])

    if phase == "01_concept" and "00_requirements" not in phases_completed and not (project_dir / "00_requirements/requirements.json").exists():
        errors.append("Phase 01_concept requires completed requirements or requirements.json")

    if phase in DOWNSTREAM_GATE1_PHASES:
        if gate_state.get("gate1") != "approved":
            errors.append("Gate 1 must be approved before downstream phases can start")
        if not selected_concept:
            errors.append("selected_concept must be set before downstream phases can start")

    if phase == "03_design_basis" and "02_components" not in phases_completed:
        warnings.append("03_design_basis is starting before 02_components is marked complete")

    if phase == "04_flowsheet" and "03_design_basis" not in phases_completed:
        errors.append("04_flowsheet requires 03_design_basis to be marked complete")

    if phase == "05_equipment_catalog" and "04_flowsheet" not in phases_completed:
        errors.append("05_equipment_catalog requires 04_flowsheet to be marked complete")

    if phase == "06_stream_properties" and "05_equipment_catalog" not in phases_completed:
        errors.append("06_stream_properties requires 05_equipment_catalog to be marked complete")

    if phase == "07_sizing" and "06_stream_properties" not in phases_completed:
        errors.append("07_sizing requires 06_stream_properties to be marked complete")

    if phase == "08_relief" and "07_sizing" not in phases_completed:
        errors.append("08_relief requires 07_sizing to be marked complete")

    if phase == "08_safety_review":
        if "08_relief" not in phases_completed:
            errors.append("08_safety_review requires 08_relief to be marked complete")

    if phase == "09_cost" and "08_relief" not in phases_completed:
        warnings.append("09_cost is starting before 08_relief is marked complete")

    if phase == "final":
        if "08_safety" not in phases_completed and "08_relief" not in phases_completed and "08_safety_review" not in phases_completed:
            errors.append("final requires relief or safety-review phase to be marked complete")
        if "09_cost" not in phases_completed:
            errors.append("final requires 09_cost to be marked complete")
        safety = load_json(project_dir / "08_safety" / "safety_review.json") or {}
        gate2_trigger = bool(safety.get("gate2_trigger", False))
        if gate2_trigger and gate_state.get("gate2") != "approved":
            errors.append("Gate 2 must be approved before final can start when safety_review.json sets gate2_trigger=true")
        if not gate2_trigger and gate_state.get("gate2") == "awaiting_user":
            warnings.append("gate2 is awaiting_user but safety_review.json does not currently trigger Gate 2")

    result = {
        "project_dir": str(project_dir),
        "phase": phase,
        "agent": PHASE_AGENT[phase],
        "dry_run": dry_run,
        "ok": not errors,
        "warnings": warnings,
        "errors": errors,
    }
    print(json.dumps(result, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
