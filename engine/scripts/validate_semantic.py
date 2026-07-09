#!/usr/bin/env python3
"""
validate_semantic.py

Phase-by-phase semantic completeness and range validation.

Checks things the JSON schema cannot catch:
  - Arrays that are empty when they must have content
  - Positive-value violations (negative diameter, zero area, etc.)
  - Composition rows that don't sum to ~1.0
  - Balance closure within tolerance (or INCOMPLETE flag)
  - validation_summary counts that don't add up
  - Missing required fields despite valid JSON structure

Run directly:
    python3 scripts/validate_semantic.py "/path/to/project" 06_stream_properties
    python3 scripts/validate_semantic.py "/path/to/project" --all
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

# Tolerance for composition sums and balance closure
COMPOSITION_SUM_TOL = 0.001
ENERGY_BALANCE_TOL = 0.05   # 5% for utility/placeholder units
MASS_BALANCE_TOL = 0.005    # 0.5% for fully-defined unit boundaries


# -------------------------------------------------------------------------- #
# Per-phase semantic rules
# Each rule: (json_path, check_fn(data) -> list[str_errors])
# -------------------------------------------------------------------------- #
def check_composition_sum(obj: Any, path: str) -> list[str]:
    """Check that composition dict values sum to 1.0 ± tolerance."""
    if not isinstance(obj, dict):
        return []
    vals = [v for k, v in obj.items() if k not in ("source", "note", "notes", "method")]
    if not vals or not all(isinstance(v, (int, float)) for v in vals):
        return []
    total = sum(vals)
    if abs(total - 1.0) > COMPOSITION_SUM_TOL:
        return [f"{path} composition sum = {total:.6f}, must be 1.0 ± {COMPOSITION_SUM_TOL}"]
    return []


def check_positive_value(obj: Any, path: str, fields: list[str], allow_zero: bool = False) -> list[str]:
    """Check that specific fields have strictly positive (or non-negative) values."""
    errors = []
    for field in fields:
        val = obj.get(field)
        if val is None:
            continue
        if not isinstance(val, (int, float)):
            continue
        if allow_zero:
            if val < 0:
                errors.append(f"{path}.{field} = {val} (must be ≥ 0)")
        else:
            if val <= 0:
                errors.append(f"{path}.{field} = {val} (must be > 0)")
    return errors


def check_stream_compositions(streams: list[dict], base_path: str = "streams") -> list[str]:
    errors = []
    for s in streams:
        sid = s.get("stream_id", "?")
        comp = s.get("compositions")
        if comp and isinstance(comp, dict):
            # Top-level composition dict
            errors.extend(check_composition_sum(comp, f"{base_path}[{sid}].compositions"))
        # Component-level compositions
        for comp_entry in s.get("compositions", []):
            if isinstance(comp_entry, dict) and "fractions" in comp_entry:
                errors.extend(check_composition_sum(comp_entry["fractions"], f"{base_path}[{sid}].compositions"))
    return errors


def check_stream_required_fields(streams: list[dict], base_path: str = "streams") -> list[str]:
    """Each stream must have stream_id and mass_flow, plus at least one thermophysical property."""
    errors = []
    thermo_keys = {"density", "specific_enthalpy", "viscosity", "thermal_conductivity",
                   "heat_capacity", "Cp", "rho", "mu", "lambda", "k", "h"}
    for s in streams:
        sid = s.get("stream_id", "?")
        path = f"{base_path}[{sid}]"
        if not s.get("stream_id"):
            errors.append(f"{path} missing required field: stream_id")
        mf = s.get("mass_flow")
        if mf is None:
            errors.append(f"{path} missing required field: mass_flow")
        elif isinstance(mf, dict):
            val = mf.get("value")
            if val is not None and val < 0:
                errors.append(f"{path}.mass_flow.value = {val} (must be ≥ 0)")
        # At least one thermophysical property present
        keys_present = set(k for k in s.keys() if k not in ("stream_id", "name", "mass_flow", "phase",
                                                              "temperature", "pressure", "compositions",
                                                              "source", "notes", "duty"))
        if not keys_present.intersection(thermo_keys):
            errors.append(f"{path} has no thermophysical property data (density/enthalpy/viscosity/etc.)")
    return errors


def check_energy_mass_balance(sp_data: dict, base_path: str = "06_stream_properties") -> list[str]:
    """Check that energy_balance and mass_balance are closed or flagged INCOMPLETE."""
    errors = []
    for bal_type in ("energy_balance", "mass_balance"):
        bal = sp_data.get(bal_type)
        if not bal:
            continue
        status = bal.get("status", "")
        if status == "INCOMPLETE":
            continue
        # Check closure: |relative_residue| ≤ tolerance
        residue = bal.get("relative_residue")
        if residue is None:
            # Try absolute
            residual = bal.get("residual")
            # Can't check without knowing scale — skip
            continue
        tol = ENERGY_BALANCE_TOL if bal_type == "energy_balance" else MASS_BALANCE_TOL
        if abs(residue) > tol:
            errors.append(
                f"{base_path}.{bal_type} status={status} residue={residue:.4f} "
                f"(exceeds {tol*100}% tolerance — mark INCOMPLETE if unit boundaries are unresolved)"
            )
    return errors


def check_sizing_validation_summary(sizing_data: dict) -> list[str]:
    """validation_summary counts must match equipment array length."""
    errors = []
    summary = sizing_data.get("validation_summary", {})
    passed = summary.get("passed", 0)
    failed = summary.get("failed", 0)
    incomplete = summary.get("incomplete", 0)
    total_in_summary = passed + failed + incomplete
    equips = sizing_data.get("equipments", [])
    total_in_equip = len(equips)
    if total_in_summary != total_in_equip:
        errors.append(
            f"07_sizing.validation_summary: passed({passed}) + failed({failed}) + "
            f"incomplete({incomplete}) = {total_in_summary}, "
            f"but equipments array has {total_in_equip} items"
        )
    # Check each equipment sizing status is one of the expected values
    valid_statuses = {"passed", "failed", "incomplete", "skipped"}
    for eq in equips:
        eid = eq.get("equipment_id", "?")
        status = eq.get("sizing_status", "")
        if status and status not in valid_statuses:
            errors.append(f"07_sizing.equipments[{eid}].sizing_status = '{status}' (must be one of: {valid_statuses})")
        # Positive value checks for key sizing fields
        errors.extend(check_positive_value(eq, f"07_sizing.equipments[{eid}]",
                                           ["vessel_diameter", "vessel_length", "area", "height",
                                            "pump_head", "compressor_power", "duty", "volume"],
                                           allow_zero=False))
    return errors


def check_equipment_catalog_compositions(eq_data: dict) -> list[str]:
    """Check composition rows sum to 1.0 in equipment catalog."""
    errors = []
    for eq in eq_data.get("equipments", []):
        eid = eq.get("equipment_id", "?")
        for arr in eq.get("composition_rows", []):
            if isinstance(arr, dict):
                errors.extend(check_composition_sum(arr, f"05_equipment_catalog.equipments[{eid}].composition_rows"))
            elif isinstance(arr, list):
                # Plain list of fractions
                total = sum(v for v in arr if isinstance(v, (int, float)))
                if arr and abs(total - 1.0) > COMPOSITION_SUM_TOL:
                    errors.append(f"05_equipment_catalog.equipments[{eid}] composition row sum = {total:.6f}")
    return errors


def check_relief_devices(relief_data: dict) -> list[str]:
    """Relief devices must have required fields."""
    errors = []
    for dev in relief_data.get("relief_devices", []):
        did = dev.get("device_id", dev.get("psv_id", "?"))
        required = ["device_id", "set_pressure", "relieving_pressure"]
        for field in required:
            if field not in dev and field.replace(" ", "_") not in dev:
                errors.append(f"08_safety.relief_devices[{did}] missing required field: {field}")
        # Positive set pressure
        sp = dev.get("set_pressure") or dev.get("set_pressure_barg")
        if sp is not None and isinstance(sp, (int, float)) and sp <= 0:
            errors.append(f"08_safety.relief_devices[{did}].set_pressure = {sp} (must be > 0)")
    return errors


def check_cost_estimate(cost_data: dict) -> list[str]:
    """Cost estimate must have positive total_capex and at least one equipment cost line."""
    errors = []
    total = cost_data.get("total_capex_usd")
    if total is None:
        errors.append("09_cost.total_capex_usd is missing")
    elif not isinstance(total, (int, float)):
        errors.append(f"09_cost.total_capex_usd = {total!r} (must be a number)")
    elif total <= 0:
        errors.append(f"09_cost.total_capex_usd = {total} (must be > 0)")

    eq_costs = cost_data.get("equipment_costs", [])
    if not eq_costs:
        errors.append("09_cost.equipment_costs is empty (must have at least 1 equipment cost line)")
    for ec in eq_costs:
        if not isinstance(ec, dict):
            continue
        cost = ec.get("cost_usd") or ec.get("cost")
        if cost is not None and isinstance(cost, (int, float)) and cost < 0:
            eid = ec.get("equipment_id", "?")
            errors.append(f"09_cost.equipment_costs[{eid}].cost_usd = {cost} (must be ≥ 0)")
    return errors


def check_component_list(comp_data: dict) -> list[str]:
    """Component list must have at least 1 component."""
    errors = []
    components = comp_data.get("components", [])
    if not components:
        errors.append("02_components.component_list.json: 'components' array is empty — at least 1 component required")
    for c in components:
        if not isinstance(c, dict):
            continue
        cid = c.get("component_id", "?")
        errors.extend(check_positive_value(c, f"02_components.components[{cid}]",
                                          ["molecular_weight", "normal_boiling_point"], allow_zero=False))
    return errors


# -------------------------------------------------------------------------- #
# Phase → checker dispatch
# -------------------------------------------------------------------------- #
PHASE_CHECKERS: dict[str, callable] = {
    "00_requirements": lambda d: [],   # No structured JSON to check semantically
    "01_concept":       lambda d: [],   # Already validated by contract checker
    "02_components":    lambda d: check_component_list(d),
    "03_design_basis":  lambda d: [],   # Key-file validated by contract; semantic gaps are acceptable
    "04_flowsheet":     lambda d: [],   # Structural check only; topology gaps are expected mid-design
    "05_equipment_catalog": lambda d: (
        check_equipment_catalog_compositions(d) +
        ([f"05_equipment_catalog.equipments is empty — expected at least 1 equipment"]
         if not d.get("equipments") else []) +
        check_positive_value(
            {"count": len(d.get("equipments", []))},
            "05_equipment_catalog",
            ["count"],
            allow_zero=True,
        )
    ),
    "06_stream_properties": lambda d: (
        check_stream_compositions(d.get("streams", [])) +
        check_stream_required_fields(d.get("streams", [])) +
        check_energy_mass_balance(d) +
        ([f"06_stream_properties.streams is empty — expected at least 1 stream"]
         if not d.get("streams") else [])
    ),
    "07_sizing": lambda d: (
        check_sizing_validation_summary(d) +
        ([f"07_sizing.equipments is empty"]
         if not d.get("equipments") else [])
    ),
    "08_relief": lambda d: (
        check_relief_devices(d) +
        ([f"08_safety.relief_sizing.json: 'relief_devices' is empty"]
         if not d.get("relief_devices") else [])
    ),
    "08_safety_review": lambda d: (
        check_relief_devices(d) +  # relief_devices may be reused
        ([f"08_safety.safety_review.json: 'hazards' is empty — expected at least 1 hazard entry"]
         if "hazards" in d and not d["hazards"] else [])
    ),
    "09_cost": check_cost_estimate,
    "final": lambda d: [],
}


def load_json(path: Path) -> tuple[Any, list[str]]:
    """Load JSON, return (data, errors)."""
    try:
        return json.loads(path.read_text(encoding="utf-8")), []
    except Exception as exc:
        return None, [f"Invalid JSON in {path}: {exc}"]


def validate_semantic(project_dir: Path, phase: str) -> dict[str, Any]:
    """Run semantic validation for a single phase. Returns a result dict."""
    # Phase alias for relief
    phase_aliases = {"08_relief": "08_safety"}
    resolved_phase = phase_aliases.get(phase, phase)

    contract_path = Path(__file__).resolve().parents[1] / "scripts" / "validate_phase_contract.py"
    # Get phase spec by executing the contract file in a clean namespace
    ns: dict[str, Any] = {}
    exec(compile(contract_path.read_text(encoding="utf-8"), str(contract_path), "exec"), ns)
    phases = ns.get("PHASES", {})
    if phase not in phases and resolved_phase in phases:
        phase = resolved_phase
    spec_data = phases.get(phase)
    if not spec_data:
        return {"ok": False, "phase": phase, "errors": [f"Unknown phase: {phase}"]}

    all_errors: list[str] = []
    all_warnings: list[str] = []

    # Load each JSON file and apply the phase checker
    for rel in spec_data.get("files", []):
        p = project_dir / rel
        if not p.exists():
            continue  # File-level errors handled by contract validator
        data, json_errors = load_json(p)
        if json_errors:
            all_errors.extend(json_errors)
            continue
        if phase in PHASE_CHECKERS:
            errors = PHASE_CHECKERS[phase](data)
            all_errors.extend(errors)

    return {
        "phase": phase,
        "ok": len(all_errors) == 0,
        "errors": all_errors,
        "warnings": all_warnings,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Semantic completeness validation for process-design phases.")
    ap.add_argument("project_dir")
    ap.add_argument("phase", nargs="?", help="Single phase to validate (e.g. 06_stream_properties)")
    ap.add_argument(
        "--all",
        action="store_true",
        help="Run semantic validation for all phases that have checkers defined",
    )
    ap.add_argument(
        "--phase-contract-only",
        dest="phase_contract_only",
        action="store_true",
        help="Skip this validator (only for use from closeout pipeline that calls both)",
    )
    args = ap.parse_args()

    project_dir = Path(args.project_dir)
    if not project_dir.exists():
        print(json.dumps({"ok": False, "error": f"Project dir not found: {project_dir}"}))
        return 1

    phases_to_check: list[str]
    if args.phase and not args.all:
        phases_to_check = [args.phase]
    elif args.all:
        phases_to_check = list(PHASE_CHECKERS.keys())
    else:
        print(json.dumps({"ok": False, "error": "Specify --all or a phase name"}))
        return 1

    if args.phase_contract_only:
        return 0  # Early exit flag for pipeline compat

    all_ok = True
    results: dict[str, Any] = {}
    for phase in phases_to_check:
        result = validate_semantic(project_dir, phase)
        results[phase] = result
        if not result["ok"]:
            all_ok = False

    print(json.dumps({"project_dir": str(project_dir), "all_ok": all_ok, "results": results}, indent=2, default=str))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
