#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

PHASES: dict[str, dict[str, Any]] = {
    "00_requirements": {
        "agent": "requirements-specialist",
        "files": ["00_requirements/requirements.md", "00_requirements/requirements.json"],
        "json": {"00_requirements/requirements.json": ["objective", "capacity", "feed", "product", "budget"]},
    },
    "01_concept": {
        "agent": "concept-researcher",
        "files": [
            "01_concept/concept_research.md",
            "01_concept/concept_research.json",
            "01_concept/concept_approval.md",
        ],
        "json": {"01_concept/concept_research.json": ["approval_summary", "concepts", "recommendation", "justification"]},
    },
    "02_components": {
        "agent": "component-list-researcher",
        "files": ["02_components/component_list.md", "02_components/component_list.json"],
        "json": {"02_components/component_list.json": ["components", "hazard_summary"]},
    },
    "03_design_basis": {
        "agent": "design-basis-analyst",
        "files": ["03_design_basis/design_basis.md", "03_design_basis/design_basis_key.json"],
        "json": {"03_design_basis/design_basis_key.json": ["design_conditions", "utilities", "site", "material_selection", "budget"]},
    },
    "04_flowsheet": {
        "agent": "flowsheet-designer",
        "files": ["04_flowsheet/flowsheet.md", "04_flowsheet/flowsheet_streams.json"],
        "json": {"04_flowsheet/flowsheet_streams.json": ["equipment", "streams"]},
    },
    "05_equipment_catalog": {
        "agent": "equipment-catalog",
        "files": ["05_equipment_catalog/equipment_catalog.md", "05_equipment_catalog/equipment_catalog.json"],
        "json": {"05_equipment_catalog/equipment_catalog.json": ["equipments"]},
    },
    "06_stream_properties": {
        "agent": "stream-property-estimator",
        "files": ["06_stream_properties/stream_properties.md", "06_stream_properties/stream_properties.json"],
        "json": {"06_stream_properties/stream_properties.json": ["streams", "energy_balance", "mass_balance"]},
    },
    "07_sizing": {
        "agent": "equipment-sizing-specialist",
        "files": ["07_sizing/sizing_results.md", "07_sizing/sizing_results.json"],
        "json": {"07_sizing/sizing_results.json": ["metadata", "equipments", "validation_summary"]},
    },
    "08_relief": {
        "agent": "relief-sizing-specialist",
        "files": ["08_safety/relief_sizing.md", "08_safety/relief_sizing.json"],
        "json": {"08_safety/relief_sizing.json": ["relief_devices", "summary"]},
    },
    "08_safety_review": {
        "agent": "safety-risk-analyst",
        "files": ["08_safety/safety_review.md", "08_safety/safety_review.json"],
        "json": {"08_safety/safety_review.json": ["gate2_trigger", "risk_summary", "hazards", "relief_devices"]},
    },
    "09_cost": {
        "agent": "cost-estimator",
        "files": ["09_cost/cost_estimate.md", "09_cost/cost_estimate.json"],
        "json": {"09_cost/cost_estimate.json": ["equipment_costs", "total_capex_usd", "budget_status", "annual_opex"]},
    },
    "final": {
        "agent": "report-writer",
        "files": ["_output/final_report.md"],
        "json": {},
    },
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text())


def nested_has(obj: Any, key: str) -> bool:
    cur = obj
    for part in key.split('.'):
        if not isinstance(cur, dict) or part not in cur:
            return False
        cur = cur[part]
    return True


def execution_recorded(project_dir: Path, phase: str, agent_id: str, allowed_statuses: set[str]) -> bool:
    log_path = project_dir / "_shared" / "execution_log.jsonl"
    if not log_path.exists():
        return False
    # Phase alias so '08_relief' accepts log entries written as '08_safety'
    phase_aliases = {"08_relief": "08_safety", "08_safety_review": "08_safety_review"}
    candidates = [phase, phase_aliases.get(phase, phase)]
    for line in log_path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("phase") in candidates and rec.get("agent_id") == agent_id and rec.get("status") in allowed_statuses:
            return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("project_dir")
    ap.add_argument("phase", choices=sorted(PHASES.keys()))
    ap.add_argument("--allow-dry-run-shortcut", action="store_true")
    args = ap.parse_args()

    project_dir = Path(args.project_dir)
    phase = args.phase
    spec = PHASES[phase]

    errors: list[str] = []
    warnings: list[str] = []

    context_path = project_dir / "_shared" / "context.json"
    dry_run = False
    if context_path.exists():
        try:
            ctx = load_json(context_path)
            dry_run = bool(ctx.get("dry_run", False))
        except Exception as e:
            warnings.append(f"Could not parse context.json: {e}")

    for rel in spec["files"]:
        p = project_dir / rel
        if not p.exists():
            errors.append(f"Missing required file: {rel}")

    if phase == "final" and not dry_run:
        docx_files = list((project_dir / "_output").glob("*.docx"))
        if not docx_files:
            errors.append("Missing required .docx output for full run")

    for rel, keys in spec["json"].items():
        p = project_dir / rel
        if not p.exists():
            continue
        try:
            data = load_json(p)
        except Exception as e:
            errors.append(f"Invalid JSON in {rel}: {e}")
            continue
        for key in keys:
            if not nested_has(data, key):
                errors.append(f"Missing required field in {rel}: {key}")

    if not (dry_run and args.allow_dry_run_shortcut):
        if not execution_recorded(project_dir, phase, spec["agent"], {"completed", "closeout_pending"}):
            errors.append(f"Execution log missing completed/closeout_pending record for phase={phase} agent_id={spec['agent']}")

    result = {
        "project_dir": str(project_dir),
        "phase": phase,
        "agent": spec["agent"],
        "dry_run": dry_run,
        "ok": not errors,
        "warnings": warnings,
        "errors": errors,
    }
    print(json.dumps(result, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
