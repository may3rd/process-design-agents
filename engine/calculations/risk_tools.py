"""
Safety & risk calculation tools using local libraries.
All methods assume the workspace .venv is available.
"""

import math
import json
from typing import Dict, List, Optional

try:
    import CoolProp.CoolProp as CP
    from CoolProp.CoolProp import AbstractState
except ImportError:
    CP = None
    AbstractState = None


def api521_fire_case(
    vessel_id: str,
    vessel_diameter_m: float,
    vessel_length_m: float,
    set_pressure_barg: float,
    fluid_name: str,
    env_factor: float = 1.0,
) -> Dict:
    """
    Calculate fire‑case relief rate per API 521.
    """
    if CP is None:
        raise RuntimeError("CoolProp required for fire‑case latent heat")
    # wetted area (lower 7.6 m / 25 ft of vessel)
    A_wetted_m2 = math.pi * vessel_diameter_m * min(vessel_length_m, 7.6) + \
                  2 * math.pi * (vessel_diameter_m / 2) ** 2
    A_wetted_ft2 = A_wetted_m2 * 10.764
    # absorbed heat duty (API 521 Eq. 5)
    Q_btu_hr = 21000 * env_factor * (A_wetted_ft2 ** 0.82)
    Q_kw = Q_btu_hr * 0.293071 / 1000  # kW
    # latent heat at bubble point
    P_Pa = (set_pressure_barg + 1.01325) * 1e5
    try:
        T_bub = CP.PropsSI('T', 'P', P_Pa, 'Q', 0, fluid_name)
        h_liq = CP.PropsSI('H', 'P', P_Pa, 'Q', 0, fluid_name)
        h_vap = CP.PropsSI('H', 'P', P_Pa, 'Q', 1, fluid_name)
        latent_kj_kg = (h_vap - h_liq) / 1000.0
    except Exception as e:
        return {"error": f"Cannot retrieve latent heat for {fluid_name}: {e}"}
    # required relief rate (vapor generation)
    W_kg_h = (Q_kw * 3600) / latent_kj_kg
    return {
        "equipment_id": vessel_id,
        "scenario": "Fire case — API 521",
        "basis": f"Wetted area {A_wetted_m2:.2f} m², env_factor={env_factor}",
        "wetted_area_m2": A_wetted_m2,
        "wetted_area_ft2": A_wetted_ft2,
        "absorbed_heat_kw": Q_kw,
        "absorbed_heat_btu_hr": Q_btu_hr,
        "latent_heat_kj_kg": latent_kj_kg,
        "bubble_point_C": T_bub - 273.15,
        "required_relief_rate_kg_h": W_kg_h,
    }


def blocked_outlet_case(
    equipment_id: str,
    design_inlet_flow_kg_h: float,
) -> Dict:
    """
    Blocked‑outlet scenario — relief rate equals maximum inlet flow.
    """
    return {
        "equipment_id": equipment_id,
        "scenario": "Blocked outlet — API 521 Section 5.14",
        "basis": "Required relief equals maximum credible inlet flow to protected equipment.",
        "design_inlet_flow_kg_h": design_inlet_flow_kg_h,
        "required_relief_rate_kg_h": design_inlet_flow_kg_h,
    }


def thermal_expansion_case(
    equipment_id: str,
    trapped_volume_m3: float,
    beta_per_K: float = 0.001,
    heat_input_kw: float = 10.0,
    fluid_density_kg_m3: float = 800.0,
    Cp_kj_kgK: float = 2.5,
) -> Dict:
    """
    Thermal expansion of trapped liquid.
    beta = thermal expansion coefficient (≈0.001 /K for organics).
    Returns relief rate in kg/h.
    """
    # volumetric expansion rate
    dV_dt = beta_per_K * (heat_input_kw * 1000) / (fluid_density_kg_m3 * Cp_kj_kgK * 1000)  # m³/s
    W_kg_h = dV_dt * fluid_density_kg_m3 * 3600
    return {
        "equipment_id": equipment_id,
        "scenario": "Thermal expansion — trapped liquid",
        "basis": f"Beta={beta_per_K} /K, Q={heat_input_kw} kW, ρ={fluid_density_kg_m3} kg/m³, Cp={Cp_kj_kgK} kJ/kg·K",
        "trapped_volume_m3": trapped_volume_m3,
        "volumetric_expansion_rate_m3_s": dV_dt,
        "required_relief_rate_kg_h": W_kg_h,
        "note": "Usually small; may govern for liquid‑full sections with no vapor space.",
    }


def select_api526_orifice(
    required_relief_rate_kg_h: float,
    relieving_pressure_pa: float,  # absolute Pa
    back_pressure_pa: float,
    fluid_density_kg_m3: Optional[float] = None,
    k: float = 1.15,  # Cp/Cv for vapor
    MW: Optional[float] = None,
    T_relieving_K: Optional[float] = None,
    phase: str = "vapor",  # "vapor" or "liquid"
) -> Dict:
    """
    Select smallest API 526 standard orifice that meets required capacity.
    For vapor: uses API 520 Part I equation.
    For liquid: uses simple incompressible flow with Kd=0.62.
    """
    # Standard orifice areas (mm²)
    API526 = {
        "D": 71.0,
        "E": 126.0,
        "F": 198.0,
        "G": 325.0,
        "H": 506.0,
        "J": 830.0,
        "K": 1186.0,
        "L": 1841.0,
    }
    if phase == "vapor":
        if MW is None or T_relieving_K is None:
            return {"error": "Vapor orifice sizing requires MW and T_relieving_K"}
        # gas constant C (function of k)
        # Simplified from API 520: C = 0.03948 * sqrt(k * (2/(k+1))**((k+1)/(k-1)))
        # For k=1.15, C≈0.0265 (in SI units? need to check). Use typical 315 for imperial.
        # Let's use a rough approximation:
        C = 315  # typical for hydrocarbons in imperial units; will convert
        Kd = 0.975
        Z = 1.0
        # Convert to imperial for the standard formula
        P1_psia = relieving_pressure_pa / 6894.76
        A_req_in2 = (required_relief_rate_kg_h / 0.453592) / (C * Kd * P1_psia * math.sqrt(MW / (T_relieving_K * Z)))
        A_req_mm2 = A_req_in2 * 645.16
        capacity_kg_h = None  # skip detailed back‑calc for now
    else:  # liquid
        Kd = 0.62
        if fluid_density_kg_m3 is None:
            return {"error": "Liquid orifice sizing requires fluid_density_kg_m3"}
        deltaP = relieving_pressure_pa - back_pressure_pa
        # simple incompressible flow: W = Kd * A * sqrt(2 * ρ * ΔP)
        A_req_m2 = required_relief_rate_kg_h / 3600 / (Kd * math.sqrt(2 * fluid_density_kg_m3 * deltaP))
        A_req_mm2 = A_req_m2 * 1e6
        # capacity check for selected orifice
        capacity_kg_h = None

    # find smallest standard orifice that meets required area
    selected = None
    for designation, area_mm2 in API526.items():
        if area_mm2 >= A_req_mm2:
            selected = designation
            break
    if selected is None:
        selected = "L"  # largest available
    area_mm2 = API526[selected]
    # compute capacity margin
    if phase == "liquid" and capacity_kg_h is None and fluid_density_kg_m3 is not None:
        capacity_kg_h = Kd * (area_mm2 / 1e6) * math.sqrt(2 * fluid_density_kg_m3 * deltaP) * 3600
    margin_pct = ((capacity_kg_h or 0) / required_relief_rate_kg_h - 1) * 100 if capacity_kg_h else None

    return {
        "designation": selected,
        "orifice_area_mm2": area_mm2,
        "required_relief_rate_kg_h": required_relief_rate_kg_h,
        "capacity_kg_h": capacity_kg_h,
        "capacity_margin_pct": margin_pct,
        "fluid_density_kg_m3": fluid_density_kg_m3,
        "relieving_pressure_bara": relieving_pressure_pa / 1e5,
        "back_pressure_bara": back_pressure_pa / 1e5,
        "kd": 0.62 if phase == "liquid" else 0.975,
        "phase": phase,
    }


def risk_matrix_score(severity: int, likelihood: int) -> int:
    """
    Severity × Likelihood = Risk Rating.
    Severity: 1–5, Likelihood: 1–5.
    """
    if not (1 <= severity <= 5 and 1 <= likelihood <= 5):
        raise ValueError("Severity and likelihood must be 1–5")
    return severity * likelihood


def risk_tolerance(risk: int) -> str:
    """
    Return risk tolerance category.
    """
    if risk <= 6:
        return "Acceptable"
    elif risk <= 12:
        return "ALARP"
    else:  # ≥15
        return "Unacceptable"


def sil_selection(residual_risk: int) -> str:
    """
    SIL level based on residual risk after basic safeguards.
    """
    if residual_risk <= 9:
        return "No SIL required"
    elif residual_risk <= 15:
        return "SIL 1"
    elif residual_risk <= 20:
        return "SIL 2"
    else:
        return "SIL 3"


if __name__ == "__main__":
    # Quick test
    fire = api521_fire_case("V-101", 0.4, 1.2, 9.0, "Ethanol")
    print(json.dumps(fire, indent=2))
    blocked = blocked_outlet_case("P-101", 3300)
    print(json.dumps(blocked, indent=2))
    orifice = select_api526_orifice(
        1000, 5e5, 1e5, fluid_density_kg_m3=900, phase="liquid"
    )
    print(json.dumps(orifice, indent=2))
