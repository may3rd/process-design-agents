from __future__ import annotations

"""
Reusable relief-sizing helpers for preliminary engineering.

These functions are intentionally explicit and transparent rather than overly
abstract. The relief-sizing-specialist prompt can call them directly so that
API 520/521 logic lives in code instead of being duplicated inside prompt-only
snippets.

Scope:
- Preliminary / FEED-level relief-rate calculations
- API 526 standard orifice selection helpers
- Vapor capacity verification (API 520 style)
- Simple liquid PSV sizing via incompressible orifice flow

Not in scope:
- Full two-phase relief sizing
- Detailed back-pressure / built-up back-pressure correction for all cases
- Rigorous mixture VLE for arbitrary multicomponent systems
"""

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence

try:
    import CoolProp.CoolProp as CP
    from CoolProp.CoolProp import AbstractState
    HAS_COOLPROP = True
except ImportError:  # pragma: no cover - environment dependent
    HAS_COOLPROP = False
    CP = None
    AbstractState = None


API526_ORIFICES: List[tuple[str, float]] = [
    ("D", 71.0),
    ("E", 126.0),
    ("F", 198.0),
    ("G", 325.0),
    ("H", 506.0),
    ("J", 830.0),
    ("K", 1186.0),
    ("L", 1841.0),
    ("M", 2322.0),
    ("N", 2800.0),
    ("P", 4116.0),
]

# Small superheat applied when a relieving temperature is derived from the
# saturation line, to keep single-phase CoolProp property lookups valid.
_SATURATION_SUPERHEAT_NUDGE_K = 0.5


def _require_coolprop() -> None:
    if not HAS_COOLPROP:
        raise RuntimeError("CoolProp is required for this relief calculation but is not available.")


def _barg_to_abs_pa(pressure_barg: float) -> float:
    return (pressure_barg + 1.01325) * 100_000.0


def _pa_to_bara(pressure_pa: float) -> float:
    return pressure_pa / 100_000.0


def relieving_pressure_bara(set_pressure_barg: float, overpressure_fraction: float = 0.10) -> float:
    """API-style preliminary relieving pressure for a single PSV."""
    return set_pressure_barg * (1.0 + overpressure_fraction) + 1.01325


def relieving_pressure_pa(set_pressure_barg: float, overpressure_fraction: float = 0.10) -> float:
    return relieving_pressure_bara(set_pressure_barg, overpressure_fraction) * 100_000.0


def get_api526_orifices() -> List[Dict[str, float | str]]:
    return [{"designation": designation, "area_mm2": area_mm2} for designation, area_mm2 in API526_ORIFICES]


def select_api526_orifice_by_area(required_area_mm2: float) -> Dict[str, Any]:
    if required_area_mm2 <= 0:
        required_area_mm2 = API526_ORIFICES[0][1]

    for designation, area_mm2 in API526_ORIFICES:
        if area_mm2 >= required_area_mm2:
            return {
                "designation": designation,
                "area_mm2": area_mm2,
                "required_area_mm2": required_area_mm2,
                "capacity_margin_pct": round(((area_mm2 - required_area_mm2) / required_area_mm2) * 100.0, 2),
            }

    designation, area_mm2 = API526_ORIFICES[-1]
    return {
        "designation": designation,
        "area_mm2": area_mm2,
        "required_area_mm2": required_area_mm2,
        "capacity_margin_pct": round(((area_mm2 - required_area_mm2) / required_area_mm2) * 100.0, 2),
        "warning": "Required area exceeds API 526 standard P orifice; multiple valves or detailed design review required.",
    }


def api520_vapor_capacity(
    orifice_area_mm2: float,
    relieving_pressure_bara: float,
    relieving_temperature_k: float,
    molecular_weight_g_mol: float,
    k_ratio: float,
    z: float = 1.0,
    kd: float = 0.975,
    kb: float = 1.0,
    kc: float = 1.0,
) -> float:
    """Return vapor capacity in kg/h using the prompt's API-520-style SI equation."""
    if relieving_temperature_k <= 0 or molecular_weight_g_mol <= 0 or k_ratio <= 1.0:
        raise ValueError("Relieving temperature, molecular weight, and k-ratio must be positive and physical.")

    c_const = 520.0 * math.sqrt(k_ratio * (2.0 / (k_ratio + 1.0)) ** ((k_ratio + 1.0) / (k_ratio - 1.0)))
    capacity_kg_h = (c_const * kd * kb * kc * relieving_pressure_bara * orifice_area_mm2) / math.sqrt(
        relieving_temperature_k * z / molecular_weight_g_mol
    )
    return capacity_kg_h


def api520_vapor_capacity_for_fluid(
    orifice_area_mm2: float,
    set_pressure_barg: float,
    back_pressure_barg: float,
    fluid_name: str,
    relieving_temperature_k: float | None = None,
    overpressure_fraction: float = 0.10,
    z: float = 1.0,
    kd: float = 0.975,
    kb: float | None = None,
    kc: float = 1.0,
) -> Dict[str, Any]:
    _require_coolprop()

    p1_bara = relieving_pressure_bara(set_pressure_barg, overpressure_fraction)
    p1_pa = p1_bara * 100_000.0

    # When no relieving temperature is supplied, derive it from the saturated
    # vapor at the relieving pressure. Nudge it just into the superheated region
    # so the single-phase (T, P) property lookups below do not land exactly on
    # the saturation line, which CoolProp rejects for condensable fluids.
    if relieving_temperature_k is None:
        t_sat_k = CP.PropsSI("T", "P", p1_pa, "Q", 1, fluid_name)
        relieving_temperature_k = t_sat_k + _SATURATION_SUPERHEAT_NUDGE_K
        relieving_temperature_basis = (
            f"derived: saturated vapor at {round(p1_bara, 5)} bara "
            f"+ {_SATURATION_SUPERHEAT_NUDGE_K} K superheat nudge"
        )
    else:
        relieving_temperature_basis = "user-specified"

    if kb is None:
        back_pressure_pct = (back_pressure_barg / max(set_pressure_barg, 1e-9)) * 100.0
        kb = 1.0 if back_pressure_pct <= 10.0 else 1.0
    else:
        back_pressure_pct = (back_pressure_barg / max(set_pressure_barg, 1e-9)) * 100.0

    molecular_weight_g_mol = CP.PropsSI("M", "T", relieving_temperature_k, "P", p1_pa, fluid_name) * 1000.0
    cp = CP.PropsSI("Cpmass", "T", relieving_temperature_k, "P", p1_pa, fluid_name)
    cv = CP.PropsSI("Cvmass", "T", relieving_temperature_k, "P", p1_pa, fluid_name)
    k_ratio = cp / cv

    capacity_kg_h = api520_vapor_capacity(
        orifice_area_mm2=orifice_area_mm2,
        relieving_pressure_bara=p1_bara,
        relieving_temperature_k=relieving_temperature_k,
        molecular_weight_g_mol=molecular_weight_g_mol,
        k_ratio=k_ratio,
        z=z,
        kd=kd,
        kb=kb,
        kc=kc,
    )

    result = {
        "orifice_area_mm2": orifice_area_mm2,
        "relieving_pressure_bara": round(p1_bara, 5),
        "relieving_temperature_k": round(relieving_temperature_k, 3),
        "relieving_temperature_basis": relieving_temperature_basis,
        "molecular_weight_g_mol": round(molecular_weight_g_mol, 5),
        "k_ratio": round(k_ratio, 5),
        "z": z,
        "kd": kd,
        "kb": kb,
        "kc": kc,
        "capacity_kg_h": round(capacity_kg_h, 3),
        "fluid_name": fluid_name,
        "back_pressure_pct_of_set": round(back_pressure_pct, 3),
    }
    if back_pressure_pct > 10.0:
        result["warning"] = (
            "Back pressure exceeds 10% of set pressure. Verify Kb correction / valve type during detailed design."
        )
    return result


def select_api526_vapor_orifice(
    required_relief_rate_kg_h: float,
    set_pressure_barg: float,
    back_pressure_barg: float,
    fluid_name: str,
    relieving_temperature_k: float | None = None,
    overpressure_fraction: float = 0.10,
    z: float = 1.0,
    kd: float = 0.975,
    kb: float | None = None,
    kc: float = 1.0,
) -> Dict[str, Any]:
    _require_coolprop()

    last_result: Dict[str, Any] | None = None
    for designation, area_mm2 in API526_ORIFICES:
        result = api520_vapor_capacity_for_fluid(
            orifice_area_mm2=area_mm2,
            set_pressure_barg=set_pressure_barg,
            back_pressure_barg=back_pressure_barg,
            fluid_name=fluid_name,
            relieving_temperature_k=relieving_temperature_k,
            overpressure_fraction=overpressure_fraction,
            z=z,
            kd=kd,
            kb=kb,
            kc=kc,
        )
        result["designation"] = designation
        result["required_relief_rate_kg_h"] = required_relief_rate_kg_h
        result["capacity_margin_pct"] = round(
            ((result["capacity_kg_h"] - required_relief_rate_kg_h) / max(required_relief_rate_kg_h, 1e-9)) * 100.0,
            3,
        )
        last_result = result
        if result["capacity_kg_h"] >= required_relief_rate_kg_h:
            return result

    assert last_result is not None
    last_result["warning"] = (
        "Required vapor relief rate exceeds API 526 standard P orifice capacity; use multiple valves or detailed review."
    )
    return last_result


def liquid_relief_capacity(
    orifice_area_mm2: float,
    relieving_pressure_pa: float,
    back_pressure_pa: float,
    fluid_density_kg_m3: float,
    kd: float = 0.62,
) -> float:
    if fluid_density_kg_m3 <= 0:
        raise ValueError("Fluid density must be positive for liquid relief sizing.")
    delta_p_pa = max(relieving_pressure_pa - back_pressure_pa, 0.0)
    if delta_p_pa <= 0:
        return 0.0
    area_m2 = orifice_area_mm2 / 1_000_000.0
    return kd * area_m2 * math.sqrt(2.0 * fluid_density_kg_m3 * delta_p_pa) * 3600.0


def select_api526_liquid_orifice(
    required_relief_rate_kg_h: float,
    relieving_pressure_pa: float,
    back_pressure_pa: float,
    fluid_density_kg_m3: float,
    kd: float = 0.62,
) -> Dict[str, Any]:
    last_result: Dict[str, Any] | None = None
    for designation, area_mm2 in API526_ORIFICES:
        capacity_kg_h = liquid_relief_capacity(
            orifice_area_mm2=area_mm2,
            relieving_pressure_pa=relieving_pressure_pa,
            back_pressure_pa=back_pressure_pa,
            fluid_density_kg_m3=fluid_density_kg_m3,
            kd=kd,
        )
        result = {
            "designation": designation,
            "orifice_area_mm2": area_mm2,
            "required_relief_rate_kg_h": required_relief_rate_kg_h,
            "capacity_kg_h": round(capacity_kg_h, 3),
            "capacity_margin_pct": round(
                ((capacity_kg_h - required_relief_rate_kg_h) / max(required_relief_rate_kg_h, 1e-9)) * 100.0,
                3,
            ),
            "fluid_density_kg_m3": fluid_density_kg_m3,
            "relieving_pressure_bara": round(_pa_to_bara(relieving_pressure_pa), 5),
            "back_pressure_bara": round(_pa_to_bara(back_pressure_pa), 5),
            "kd": kd,
        }
        last_result = result
        if capacity_kg_h >= required_relief_rate_kg_h:
            return result

    assert last_result is not None
    last_result["warning"] = (
        "Required liquid relief rate exceeds API 526 standard P orifice capacity; use multiple valves or detailed review."
    )
    return last_result


def fire_case_relief(
    vessel_id: str,
    vessel_diameter_m: float,
    vessel_length_m: float,
    set_pressure_barg: float,
    fluid_name: str,
    env_factor: float = 1.0,
    overpressure_fraction: float = 0.10,
) -> Dict[str, Any]:
    _require_coolprop()

    p_relief_bara = relieving_pressure_bara(set_pressure_barg, overpressure_fraction)
    p_relief_pa = p_relief_bara * 100_000.0

    t_bub_k = CP.PropsSI("T", "P", p_relief_pa, "Q", 0, fluid_name)
    h_liq = CP.PropsSI("H", "P", p_relief_pa, "Q", 0, fluid_name)
    h_vap = CP.PropsSI("H", "P", p_relief_pa, "Q", 1, fluid_name)
    latent_heat_kj_kg = (h_vap - h_liq) / 1000.0

    h_wetted_m = min(vessel_length_m, 7.6)
    a_shell_m2 = math.pi * vessel_diameter_m * h_wetted_m
    a_heads_m2 = 2.0 * math.pi * (vessel_diameter_m / 2.0) ** 2
    a_wetted_m2 = a_shell_m2 + a_heads_m2
    a_wetted_ft2 = a_wetted_m2 * 10.7639

    q_btu_h = 21000.0 * env_factor * (a_wetted_ft2 ** 0.82)
    q_kw = q_btu_h * 0.000293071
    required_relief_rate_kg_h = (q_kw * 3600.0) / latent_heat_kj_kg

    return {
        "equipment_id": vessel_id,
        "scenario": "Fire case — API 521 Eq.5",
        "set_pressure_barg": set_pressure_barg,
        "relieving_pressure_bara": round(p_relief_bara, 5),
        "bubble_point_c": round(t_bub_k - 273.15, 3),
        "latent_heat_kj_kg": round(latent_heat_kj_kg, 5),
        "latent_heat_source": f"CoolProp {fluid_name} at {round(p_relief_bara, 5)} bara",
        "wetted_area_m2": round(a_wetted_m2, 5),
        "wetted_area_ft2": round(a_wetted_ft2, 5),
        "env_factor": env_factor,
        "fire_duty_kw": round(q_kw, 5),
        "fire_duty_btu_hr": round(q_btu_h, 5),
        "required_relief_rate_kg_h": round(required_relief_rate_kg_h, 5),
    }


def blocked_outlet_relief(equipment_id: str, design_inlet_flow_kg_h: float) -> Dict[str, Any]:
    return {
        "equipment_id": equipment_id,
        "scenario": "Blocked outlet — API 521 Section 5.14",
        "basis": "Required relief equals maximum credible inlet flow to protected equipment.",
        "design_inlet_flow_kg_h": design_inlet_flow_kg_h,
        "required_relief_rate_kg_h": round(design_inlet_flow_kg_h, 5),
    }


def thermal_expansion_relief(
    equipment_id: str,
    fluid_name: str,
    operating_temperature_c: float,
    operating_pressure_barg: float,
    heat_input_kw: float,
) -> Dict[str, Any]:
    _require_coolprop()

    p_pa = _barg_to_abs_pa(operating_pressure_barg)
    t_k = operating_temperature_c + 273.15

    rho = CP.PropsSI("D", "T", t_k, "P", p_pa, fluid_name)
    cp = CP.PropsSI("C", "T", t_k, "P", p_pa, fluid_name)
    beta = CP.PropsSI("ISOBARIC_EXPANSION_COEFFICIENT", "T", t_k, "P", p_pa, fluid_name)

    q_w = heat_input_kw * 1000.0
    w_kg_s = (beta * q_w) / cp
    w_kg_h = w_kg_s * 3600.0

    return {
        "equipment_id": equipment_id,
        "scenario": "Thermal expansion — API 521 Section 5.19",
        "fluid": fluid_name,
        "rho_kg_m3": round(rho, 5),
        "cp_j_kg_k": round(cp, 5),
        "beta_per_k": round(beta, 8),
        "heat_input_kw": heat_input_kw,
        "required_relief_rate_kg_h": round(w_kg_h, 5),
        "note": "Thermal expansion relief is usually small; minimum standard device size may still govern.",
    }


def tube_rupture_relief(
    equipment_id: str,
    tube_id_m: float,
    tube_side_pressure_barg: float,
    shell_side_pressure_barg: float,
    fluid_name: str,
    temperature_c: float,
    discharge_coefficient: float = 0.61,
    openings: int = 2,
    fluid_phase: str = "liquid",
    preliminary_geometry: bool = False,
) -> Dict[str, Any]:
    _require_coolprop()

    ratio = (tube_side_pressure_barg + 1.01325) / max(shell_side_pressure_barg + 1.01325, 1e-9)
    applicable = ratio > 1.5

    p_tube_pa = _barg_to_abs_pa(tube_side_pressure_barg)
    p_shell_pa = _barg_to_abs_pa(shell_side_pressure_barg)
    delta_p_pa = max(p_tube_pa - p_shell_pa, 0.0)
    area_tube_m2 = math.pi * (tube_id_m / 2.0) ** 2
    rho_tube = CP.PropsSI("D", "T", temperature_c + 273.15, "P", p_tube_pa, fluid_name)

    w_per_opening_kg_s = discharge_coefficient * area_tube_m2 * math.sqrt(2.0 * rho_tube * delta_p_pa) if delta_p_pa > 0 else 0.0
    w_total_kg_h = w_per_opening_kg_s * openings * 3600.0

    note = "Uses incompressible jet approximation for preliminary screening."
    if preliminary_geometry:
        note += " Geometry basis is preliminary (from FEED sizing, not vendor-confirmed exchanger data)."
    if fluid_phase.lower() != "liquid":
        note += " Review required for vapor, flashing, or two-phase tube rupture service."

    return {
        "equipment_id": equipment_id,
        "scenario": "Tube rupture — API 521 §5.15.1.4 (preliminary)",
        "applicable": applicable,
        "pressure_ratio": round(ratio, 5),
        "tube_id_m": tube_id_m,
        "tube_flow_area_m2": round(area_tube_m2, 8),
        "delta_p_bar": round(delta_p_pa / 100_000.0, 5),
        "rho_tube_kg_m3": round(rho_tube, 5),
        "discharge_coefficient": discharge_coefficient,
        "openings": openings,
        "required_relief_rate_kg_h": round(w_total_kg_h, 5),
        "preliminary_geometry": preliminary_geometry,
        "note": note,
    }


def cv_fail_open_relief(
    equipment_id: str,
    normal_max_flow_kg_h: float,
    fluid_name: str,
    upstream_pressure_barg: float,
    protected_pressure_barg: float,
    temperature_c: float,
    cv_max: float | None = None,
    fluid_phase: str = "liquid",
) -> Dict[str, Any]:
    _require_coolprop()

    p_upstream_pa = _barg_to_abs_pa(upstream_pressure_barg)
    p_protected_pa = _barg_to_abs_pa(protected_pressure_barg)
    delta_p_pa = max(p_upstream_pa - p_protected_pa, 0.0)
    rho = CP.PropsSI("D", "T", temperature_c + 273.15, "P", p_upstream_pa, fluid_name)

    if cv_max is not None and fluid_phase.lower() == "liquid" and delta_p_pa > 0:
        rho_water = 1000.0
        sg = rho / rho_water
        delta_p_bar = delta_p_pa / 100_000.0
        n1 = 0.865
        q_m3_h = cv_max * n1 * math.sqrt(delta_p_bar / max(sg, 1e-9))
        required_relief_rate_kg_h = q_m3_h * rho
        method = f"ISA/IEC 60534 liquid sizing with Cv={cv_max}"
    else:
        required_relief_rate_kg_h = normal_max_flow_kg_h * 1.25
        method = "125% of normal maximum flow heuristic"

    note = "Update with actual valve datasheet / gas sizing method during detailed design."
    if fluid_phase.lower() != "liquid":
        note = "Gas/vapor CV fail-open currently falls back to heuristic unless a dedicated gas valve model is added."

    return {
        "equipment_id": equipment_id,
        "scenario": "Control valve fail-open — API 521 §5.14.1 (preliminary)",
        "method": method,
        "normal_max_flow_kg_h": normal_max_flow_kg_h,
        "rho_fluid_kg_m3": round(rho, 5),
        "delta_p_bar": round(delta_p_pa / 100_000.0, 5),
        "required_relief_rate_kg_h": round(required_relief_rate_kg_h, 5),
        "note": note,
    }


def _mass_to_mole_fractions(mass_fractions: Sequence[float], molecular_weights_g_mol: Sequence[float]) -> List[float]:
    molar_amounts = [w / mw for w, mw in zip(mass_fractions, molecular_weights_g_mol)]
    total = sum(molar_amounts)
    if total <= 0:
        raise ValueError("Mass fractions / molecular weights produce zero total molar amount.")
    return [n / total for n in molar_amounts]


def loss_of_cooling_relief(
    equipment_id: str,
    feed_flow_kg_h: float,
    feed_temperature_c: float,
    protected_pressure_barg: float,
    fluid_name: str | None = None,
    components: Sequence[str] | None = None,
    mass_fractions: Sequence[float] | None = None,
    molecular_weights_g_mol: Sequence[float] | None = None,
    bubble_point_reference_fluid: str | None = None,
) -> Dict[str, Any]:
    _require_coolprop()

    p_pa = _barg_to_abs_pa(protected_pressure_barg)
    t_feed_k = feed_temperature_c + 273.15

    # Pure-component path
    if fluid_name is not None:
        t_bub_k = CP.PropsSI("T", "P", p_pa, "Q", 0, fluid_name)
        h_feed_kj_kg = CP.PropsSI("H", "T", t_feed_k, "P", p_pa, fluid_name) / 1000.0
        h_bub_kj_kg = CP.PropsSI("H", "P", p_pa, "Q", 0, fluid_name) / 1000.0
        h_liq = CP.PropsSI("H", "P", p_pa, "Q", 0, fluid_name)
        h_vap = CP.PropsSI("H", "P", p_pa, "Q", 1, fluid_name)
        latent_heat_kj_kg = (h_vap - h_liq) / 1000.0
        basis = f"Pure-fluid CoolProp path using {fluid_name}"
    # Limited mixture path matching the prompt's current engineering approach
    elif components and mass_fractions and molecular_weights_g_mol:
        reference_fluid = bubble_point_reference_fluid or components[0]
        t_bub_k = CP.PropsSI("T", "P", p_pa, "Q", 0, reference_fluid)
        zs = _mass_to_mole_fractions(mass_fractions, molecular_weights_g_mol)
        state = AbstractState("HEOS", "&".join(components))
        state.set_mole_fractions(zs)
        state.update(CP.PT_INPUTS, p_pa, t_feed_k)
        h_feed_kj_kg = state.hmass() / 1000.0
        state.update(CP.PT_INPUTS, p_pa, t_bub_k)
        h_bub_kj_kg = state.hmass() / 1000.0
        h_liq = CP.PropsSI("H", "P", p_pa, "Q", 0, reference_fluid)
        h_vap = CP.PropsSI("H", "P", p_pa, "Q", 1, reference_fluid)
        latent_heat_kj_kg = (h_vap - h_liq) / 1000.0
        basis = f"Mixture enthalpy path with bubble-point proxy fluid {reference_fluid}"
    else:
        raise ValueError(
            "Provide either fluid_name for pure-fluid calculations, or components + mass_fractions + molecular_weights_g_mol for mixture screening."
        )

    q_sensible_kw = (feed_flow_kg_h / 3600.0) * (h_feed_kj_kg - h_bub_kj_kg)
    if q_sensible_kw <= 0:
        required_relief_rate_kg_h = 0.0
        note = (
            f"Feed temperature ({feed_temperature_c}°C) is below bubble point ({round(t_bub_k - 273.15, 3)}°C) at "
            f"{protected_pressure_barg} barg; no flashing predicted for this scenario."
        )
    else:
        required_relief_rate_kg_h = (q_sensible_kw * 3600.0) / latent_heat_kj_kg
        note = (
            f"Feed temperature ({feed_temperature_c}°C) exceeds bubble point ({round(t_bub_k - 273.15, 3)}°C); "
            "loss of cooling can generate vapor."
        )

    return {
        "equipment_id": equipment_id,
        "scenario": "Loss of cooling — API 521 §5.15.1.2 (preliminary)",
        "basis": basis,
        "feed_flow_kg_h": feed_flow_kg_h,
        "feed_temperature_c": feed_temperature_c,
        "bubble_point_c": round(t_bub_k - 273.15, 5),
        "h_feed_kj_kg": round(h_feed_kj_kg, 5),
        "h_bubble_kj_kg": round(h_bub_kj_kg, 5),
        "latent_heat_kj_kg": round(latent_heat_kj_kg, 5),
        "q_sensible_kw": round(q_sensible_kw, 5),
        "required_relief_rate_kg_h": round(required_relief_rate_kg_h, 5),
        "note": note,
    }


__all__ = [
    "API526_ORIFICES",
    "api520_vapor_capacity",
    "api520_vapor_capacity_for_fluid",
    "blocked_outlet_relief",
    "cv_fail_open_relief",
    "fire_case_relief",
    "get_api526_orifices",
    "liquid_relief_capacity",
    "loss_of_cooling_relief",
    "relieving_pressure_bara",
    "relieving_pressure_pa",
    "select_api526_liquid_orifice",
    "select_api526_orifice_by_area",
    "select_api526_vapor_orifice",
    "thermal_expansion_relief",
    "tube_rupture_relief",
]
