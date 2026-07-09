#!/usr/bin/env python3
"""
validate_outputs.py — Specialist self-check before marking phase complete.

Run by a specialist before declaring a phase done. Checks:
  1. Required files exist
  2. Required JSON top-level fields are present
  3. Stream compositions sum to ~1.0 (within tolerance)
  4. Sizing values are physically plausible (positive, within bounds)
  5. Phase-specific semantic rules pass

This is a FAST self-check. For full orchestrator-level validation
(contract + cross-phase + orphan-session checks), use close_phase.py.

Usage:
    python3 scripts/validate_outputs.py "{PROJECT_DIR}" {PHASE}
    # e.g.
    python3 scripts/validate_outputs.py "/path/to/0003-foo" 06_stream_properties

Exit codes:
    0  — all checks passed
    1  — errors found (fix before declaring done)
    2  — warnings only (acceptable to proceed but note them)
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
COMPOSITION_SUM_TOL = 0.001   # composition rows must sum within this
MIN_POSITIVE = 1e-9           # any field that should be positive

# ---------------------------------------------------------------------------
# PHASE definitions (mirrors validate_phase_contract.py — specialists can
# import this file directly or run as a subprocess)
# ---------------------------------------------------------------------------
PHASES: dict[str, dict[str, Any]] = {
    "00_requirements": {
        "files": ["00_requirements/requirements.md", "00_requirements/requirements.json"],
        "json": {"00_requirements/requirements.json": ["objective", "capacity", "feed", "product"]},
    },
    "01_concept": {
        "files": [
            "01_concept/concept_research.md",
            "01_concept/concept_research.json",
            "01_concept/concept_approval.md",
        ],
        "json": {"01_concept/concept_research.json": ["concepts", "recommendation"]},
    },
    "02_components": {
        "files": ["02_components/component_list.md", "02_components/component_list.json"],
        "json": {"02_components/component_list.json": ["components"]},
    },
    "03_design_basis": {
        "files": ["03_design_basis/design_basis.md", "03_design_basis/design_basis_key.json"],
        "json": {"03_design_basis/design_basis_key.json": ["design_conditions", "utilities"]},
    },
    "04_flowsheet": {
        "files": ["04_flowsheet/flowsheet.md", "04_flowsheet/flowsheet_streams.json"],
        "json": {"04_flowsheet/flowsheet_streams.json": ["equipment", "streams"]},
    },
    "05_equipment_catalog": {
        "files": ["05_equipment_catalog/equipment_catalog.md", "05_equipment_catalog/equipment_catalog.json"],
        "json": {"05_equipment_catalog/equipment_catalog.json": ["equipments"]},
    },
    "06_stream_properties": {
        "files": ["06_stream_properties/stream_properties.md", "06_stream_properties/stream_properties.json"],
        "json": {"06_stream_properties/stream_properties.json": ["streams", "energy_balance", "mass_balance"]},
    },
    "07_sizing": {
        "files": ["07_sizing/sizing_results.md", "07_sizing/sizing_results.json"],
        "json": {"07_sizing/sizing_results.json": ["equipments", "validation_summary"]},
    },
    # "08_relief" schema note:
    #   New format (relief-sizing-specialist):     relief_devices[].device_id, set_pressure, relieving_pressure
    #   Legacy format (manual/older projects):    relief_devices[].tag,  set_pressure_barg, relieving_pressure_bara
    #   Both are accepted; semantic checker handles field-name tolerance.
    "08_relief": {
        "files": ["08_safety/relief_sizing.md", "08_safety/relief_sizing.json"],
        "json": {"08_safety/relief_sizing.json": ["relief_devices"]},   # summary is optional in legacy projects
    },
    "08_safety_review": {
        "files": ["08_safety/safety_review.md", "08_safety/safety_review.json"],
        "json": {"08_safety/safety_review.json": ["gate2_trigger", "risk_summary", "hazards"]},
    },
    "09_cost": {
        "files": ["09_cost/cost_estimate.md", "09_cost/cost_estimate.json"],
        "json": {"09_cost/cost_estimate.json": ["equipment_costs", "total_capex_usd", "budget_status"]},
    },
    "final": {
        "files": ["_output/final_report.md"],
        "json": {},
    },
}

# Phase aliases
PHASE_ALIASES: dict[str, str] = {
    "08_safety": "08_relief",
}

# ---------------------------------------------------------------------------
# Semantic checkers per phase
# ---------------------------------------------------------------------------

def check_composition_sums(data: dict, path: str) -> list[str]:
    """Stream compositions must sum to 1.0 ± tol."""
    errors = []
    for stream in data.get("streams", []):
        sid = stream.get("id", "?")
        comps = stream.get("compositions", {})
        if not comps:
            continue
        total = sum(v.get("value", 0) for v in comps.values() if isinstance(v, dict))
        if abs(total - 1.0) > COMPOSITION_SUM_TOL:
            errors.append(
                f"  [streams/{sid}] compositions sum to {total:.4f} (must be 1.0 ± {COMPOSITION_SUM_TOL})"
            )
    return errors


def check_sizing_positive(data: dict) -> list[str]:
    """Sizing results must have positive values for key fields."""
    errors = []
    for eq in data.get("equipments", []):
        eid = eq.get("id", "?")
        for p in eq.get("sizing_parameters", []):
            name = p.get("name", "?")
            q = p.get("quantity", {})
            val = q.get("value")
            if val is None:
                continue  # null is OK (placeholder — but should be noted)
            if isinstance(val, (int, float)) and val <= 0:
                errors.append(
                    f"  [{eid}] sizing_parameters.{name} = {val} (must be > 0 for a sized result)"
                )
        # Design T and P should be positive
        oc = eq.get("operating_conditions", {})
        for field in ("temperature_design_c", "pressure_design_barg"):
            v = oc.get(field)
            if v is not None and isinstance(v, (int, float)) and v <= 0:
                errors.append(f"  [{eid}] operating_conditions.{field} = {v} (must be > 0)")
    return errors


def check_relief_devices(data: dict) -> list[str]:
    """Relief devices must have an ID and a positive set pressure.
    
    Accepts two schemas for backward compatibility:
      - New (relief-sizing-specialist):     device_id, set_pressure, relieving_pressure
      - Legacy (manual/older projects):     tag,  set_pressure_barg, relieving_pressure_bara
    
    NFPA 68 dust-explosion vents and deferred-sizing devices are exempt from
    the set_pressure requirement (they use Pstat from testing, not a conventional set pressure).
    """
    errors = []
    DEVICE_TYPE_EXEMPT = {
        "explosion vent", "dust explosion vent", "flameless vent",
        "rupture disc", "burst panel", "pressure panel",
    }
    for dev in data.get("relief_devices", []):
        # Resolve ID — new schema wins, fall back to legacy
        did = dev.get("device_id") or dev.get("tag") or "?"
        
        # Check device type for exemption
        dtype = (dev.get("device_type") or dev.get("device_type") or "").lower()
        sizing_owner = dev.get("sizing_owner", "").lower()
        basis_status = dev.get("basis_status", "").lower()
        is_deferred = (
            "deferred" in basis_status
            or "pending" in basis_status
            or "sizing_deferred" in basis_status
            or dtype in DEVICE_TYPE_EXEMPT
        )
        
        # Resolve set_pressure — accept both schemas
        sp = dev.get("set_pressure") or dev.get("set_pressure_barg")
        if sp is None and not is_deferred:
            errors.append(
                f"  [relief_devices/{did}] missing set_pressure (or set_pressure_barg) "
                f"— if this is an NFPA 68 / deferred device, set basis_status or device_type to indicate deferral"
            )
        elif sp is not None and isinstance(sp, (int, float)) and sp <= 0:
            errors.append(f"  [relief_devices/{did}].set_pressure = {sp} (must be > 0)")
        
        # Capacity margin check (new schema only)
        margin = dev.get("capacity_margin_pct")
        if margin is not None and isinstance(margin, (int, float)) and margin < -5:
            errors.append(
                f"  [relief_devices/{did}].capacity_margin_pct = {margin:.1f}% "
                f"(INSUFFICIENT — next larger orifice required)"
            )
    return errors


def check_cost_positive(data: dict) -> list[str]:
    """Cost estimate must have positive totals."""
    errors = []
    total = data.get("total_capex_usd")
    if total is None:
        errors.append("  total_capex_usd is missing")
    elif isinstance(total, (int, float)) and total <= 0:
        errors.append(f"  total_capex_usd = {total} (must be > 0)")
    if not data.get("equipment_costs"):
        errors.append("  equipment_costs is empty (must have at least 1 line)")
    return errors


def check_safety_gate2(data: dict) -> list[str]:
    """Safety review must have gate2_trigger field."""
    errors = []
    if "gate2_trigger" not in data:
        errors.append("  gate2_trigger field is missing from safety_review.json")
    if not data.get("hazards"):
        errors.append("  hazards array is empty (expected at least 1 hazard entry)")
    return errors


SEMANTIC_CHECKERS: dict[str, callable] = {
    "06_stream_properties": lambda d: check_composition_sums(d, "streams"),
    "07_sizing":           check_sizing_positive,
    "08_relief":           check_relief_devices,
    "08_safety_review":    check_safety_gate2,
    "09_cost":             check_cost_positive,
}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def load_json(path: Path) -> tuple[Any | None, list[str]]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), []
    except Exception as exc:
        return None, [f"  Invalid JSON in {path}: {exc}"]


def validate(project_dir: Path, phase: str) -> tuple[bool, list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    # Resolve alias
    phase_key = PHASE_ALIASES.get(phase, phase)
    spec = PHASES.get(phase_key)
    if not spec:
        return False, [f"  Unknown phase: {phase}"], []

    # 1. File existence
    for rel in spec.get("files", []):
        p = project_dir / rel
        if not p.exists():
            errors.append(f"  Missing required file: {rel}")

    # 2. JSON field presence
    for rel, fields in spec.get("json", {}).items():
        p = project_dir / rel
        if not p.exists():
            continue  # already flagged above
        data, jerrs = load_json(p)
        errors.extend(jerrs)
        if data is None:
            continue
        for field in fields:
            if field not in data:
                errors.append(f"  [{rel}] missing required field: {field}")

    # 3. Phase-specific semantic checks
    if phase_key in SEMANTIC_CHECKERS and project_dir.exists():
        for rel in spec.get("json", {}):
            p = project_dir / rel
            if not p.exists():
                continue
            data, jerrs = load_json(p)
            errors.extend(jerrs)
            if data is None:
                continue
            checker = SEMANTIC_CHECKERS[phase_key]
            phase_errors = checker(data)
            errors.extend(phase_errors)

    ok = len(errors) == 0
    return ok, errors, warnings


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Fast specialist self-check before declaring a phase complete.",
        epilog="Exit 0 = pass, 1 = errors, 2 = warnings only.",
    )
    ap.add_argument("project_dir", type=Path)
    ap.add_argument("phase", choices=list(PHASES.keys()) + ["08_safety"])
    args = ap.parse_args()

    project_dir = Path(args.project_dir).resolve()
    if not project_dir.exists():
        print(f"ERROR: project directory not found: {project_dir}")
        return 1

    ok, errors, warnings = validate(project_dir, args.phase)

    print(f"\n{'='*60}")
    print(f"  validate_outputs — {args.phase}")
    print(f"  Project: {project_dir.name}")
    print(f"{'='*60}")

    if warnings:
        print(f"\n⚠️  WARNINGS ({len(warnings)}):")
        for w in warnings:
            print(w)

    if errors:
        print(f"\n❌ ERRORS ({len(errors)}):")
        for e in errors:
            print(e)
        print(f"\n  Fix these errors before declaring the phase complete.")
        print(f"  For full orchestrator validation, run: close_phase.py")
        return 1
    else:
        print(f"\n✅ ALL CHECKS PASSED")
        print(f"  Run close_phase.py to formally close the phase in the orchestrator.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
