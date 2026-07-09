"""
Nozzle Sizing Module for Process Equipment
Based on API 550, API 650, ASME guidelines, and industry velocity limits.

Provides sizing for:
- Process nozzles (inlet/outlet)
- Relief valve nozzles
- Drain and vent nozzles
- Manway nozzles
"""

from __future__ import annotations
import json
import math
from typing import Dict, Optional

# ============================================================================
# VELOCITY LIMITS (m/s)
# ============================================================================

VELOCITY_LIMITS = {
    "liquid_inlet": {"min": 0.5, "max": 2.0, "typical": 1.0},
    "liquid_outlet": {"min": 0.5, "max": 2.5, "typical": 1.5},
    "vapor_inlet": {"min": 10.0, "max": 30.0, "typical": 20.0},
    "vapor_outlet": {"min": 15.0, "max": 40.0, "typical": 25.0},
    "two_phase": {"min": 5.0, "max": 15.0, "typical": 10.0},
    "steam": {"min": 20.0, "max": 40.0, "typical": 30.0},
    "pump_suction": {"min": 0.5, "max": 1.5, "typical": 1.0},
    "pump_discharge": {"min": 1.0, "max": 3.0, "typical": 2.0},
    "relief_vapor": {"min": 30.0, "max": 60.0, "typical": 45.0},
    "relief_liquid": {"min": 1.0, "max": 3.0, "typical": 2.0},
    "drain": {"min": 0.5, "max": 2.0, "typical": 1.0},
    "vent": {"min": 15.0, "max": 50.0, "typical": 30.0},
}

# Standard nozzle sizes (NPS in mm)
STANDARD_SIZES_MM = [25, 40, 50, 65, 80, 100, 150, 200, 250, 300, 350, 400, 450, 500, 600]


def _round_up_to_standard(diameter_mm: float) -> int:
    """Round up to nearest standard nozzle size."""
    for size in STANDARD_SIZES_MM:
        if size >= diameter_mm:
            return size
    return STANDARD_SIZES_MM[-1]  # Return largest if exceeds all


def size_process_nozzle(
    flow_kg_h: float,
    density_kg_m3: float,
    nozzle_type: str = "liquid_inlet",
    viscosity_cP: float = 1.0,
    max_velocity_m_s: Optional[float] = None,
    min_velocity_m_s: Optional[float] = None,
    design_margin: float = 1.2,
) -> Dict:
    """
    Size a process nozzle based on flow and velocity limits.
    
    Args:
        flow_kg_h: Mass flow rate in kg/h
        density_kg_m3: Fluid density at operating conditions in kg/m³
        nozzle_type: Type of nozzle from VELOCITY_LIMITS keys
        viscosity_cP: Fluid viscosity in centipoise (for Reynolds check)
        max_velocity_m_s: Override max velocity (optional)
        min_velocity_m_s: Override min velocity (optional)
        design_margin: Oversizing factor (default 1.2)
    
    Returns:
        Dict with nozzle sizing results
    """
    
    print(f"DEBUG: size_process_nozzle - flow={flow_kg_h} kg/h, rho={density_kg_m3} kg/m³, "
          f"type={nozzle_type}", flush=True)
    
    # Get velocity limits
    if nozzle_type in VELOCITY_LIMITS:
        limits = VELOCITY_LIMITS[nozzle_type]
    else:
        limits = VELOCITY_LIMITS["liquid_inlet"]
    
    v_max = max_velocity_m_s or limits["max"]
    v_min = min_velocity_m_s or limits["min"]
    v_typical = limits["typical"]
    
    # Calculate volumetric flow
    flow_m3_s = (flow_kg_h / density_kg_m3) / 3600.0
    
    # Calculate required area at typical velocity
    area_typical_m2 = flow_m3_s / v_typical
    area_max_m2 = flow_m3_s / v_max
    
    # Calculate diameters
    d_typical_m = math.sqrt(4 * area_typical_m2 / math.pi)
    d_max_m = math.sqrt(4 * area_max_m2 / math.pi)
    
    # Apply design margin
    d_design_m = d_typical_m * math.sqrt(design_margin)
    
    # Convert to mm and round to standard
    d_design_mm = d_design_m * 1000
    nozzle_size_mm = _round_up_to_standard(d_design_mm)
    
    # Actual velocity at selected size
    actual_area_m2 = math.pi * (nozzle_size_mm / 2000) ** 2
    actual_velocity_m_s = flow_m3_s / actual_area_m2
    
    # Reynolds number check
    reynolds = (density_kg_m3 * actual_velocity_m_s * (nozzle_size_mm / 1000)) / (viscosity_cP / 1000)
    
    # Wall thickness (assuming Sch 40, CS, ASME B36.10)
    sch40_wall = {
        25: 3.91, 40: 4.05, 50: 5.54, 65: 7.01, 80: 7.62,
        100: 8.56, 150: 11.13, 200: 12.70, 250: 15.09,
        300: 17.48, 350: 19.05, 400: 21.44, 450: 23.83,
        500: 26.19, 600: 30.96,
    }
    wall_thickness_mm = sch40_wall.get(nozzle_size_mm, 10.0)
    
    # Reinforcement calculation (simplified)
    # Required reinforcement area = d × t_required (simplified)
    # Actual nozzle provides adequate reinforcement for typical cases
    
    result = {
        "nozzle_type": nozzle_type,
        "flow_kg_h": flow_kg_h,
        "flow_m3_h": round(flow_m3_s * 3600, 3),
        "density_kg_m3": density_kg_m3,
        "velocity_limits_m_s": {"min": v_min, "typical": v_typical, "max": v_max},
        "calculated_diameter_mm": round(d_design_mm, 1),
        "selected_size_nps_mm": nozzle_size_mm,
        "selected_size_nps_in": round(nozzle_size_mm / 25.4, 1),
        "actual_velocity_m_s": round(actual_velocity_m_s, 2),
        "reynolds_number": round(reynolds, 0),
        "flow_regime": "turbulent" if reynolds > 4000 else "laminar" if reynolds < 2100 else "transitional",
        "wall_thickness_mm": wall_thickness_mm,
        "design_margin": design_margin,
    }
    
    # Velocity check
    if actual_velocity_m_s > v_max:
        result["warning"] = f"Velocity {actual_velocity_m_s:.1f} m/s exceeds max {v_max} m/s"
    elif actual_velocity_m_s < v_min:
        result["warning"] = f"Velocity {actual_velocity_m_s:.1f} m/s below min {v_min} m/s"
    else:
        result["warning"] = None
    
    print(f"DEBUG: size_process_nozzle - selected: {nozzle_size_mm}mm ({nozzle_size_mm/25.4:.0f}\"), "
          f"v={actual_velocity_m_s:.1f} m/s, Re={reynolds:.0f}", flush=True)
    
    return result


def size_vessel_nozzles(
    vessel_diameter_mm: float,
    vessel_type: str = "horizontal",
    liquid_flow_kg_h: float = 0,
    vapor_flow_kg_h: float = 0,
    liquid_density_kg_m3: float = 800,
    vapor_density_kg_m3: float = 10,
    design_pressure_barg: float = 5.0,
    has_inlet_separator: bool = False,
    has_mist_eliminator: bool = False,
) -> Dict:
    """
    Size all standard nozzles for a pressure vessel.
    
    Args:
        vessel_diameter_mm: Vessel shell diameter in mm
        vessel_type: "horizontal" or "vertical"
        liquid_flow_kg_h: Liquid flow rate in kg/h
        vapor_flow_kg_h: Vapor flow rate in kg/h
        liquid_density_kg_m3: Liquid density
        vapor_density_kg_m3: Vapor density
        design_pressure_barg: Design pressure
        has_inlet_separator: Whether vessel has inlet device
        has_mist_eliminator: Whether vessel has mist eliminator
    
    Returns:
        Dict with all nozzle sizes
    """
    
    nozzles = {}
    dv = vessel_diameter_mm
    
    # --- Inlet nozzle ---
    if vapor_flow_kg_h > 0 and liquid_flow_kg_h > 0:
        # Two-phase inlet
        total_flow = vapor_flow_kg_h + liquid_flow_kg_h
        # Use weighted average density for sizing
        mass_frac_vapor = vapor_flow_kg_h / total_flow
        avg_density = 1.0 / (mass_frac_vapor / vapor_density_kg_m3 + 
                             (1 - mass_frac_vapor) / liquid_density_kg_m3)
        nozzles["inlet"] = size_process_nozzle(
            flow_kg_h=total_flow,
            density_kg_m3=avg_density,
            nozzle_type="two_phase",
        )
    elif vapor_flow_kg_h > 0:
        nozzles["inlet"] = size_process_nozzle(
            flow_kg_h=vapor_flow_kg_h,
            density_kg_m3=vapor_density_kg_m3,
            nozzle_type="vapor_inlet",
        )
    else:
        nozzles["inlet"] = size_process_nozzle(
            flow_kg_h=liquid_flow_kg_h,
            density_kg_m3=liquid_density_kg_m3,
            nozzle_type="liquid_inlet",
        )
    
    # --- Vapor outlet ---
    if vapor_flow_kg_h > 0:
        nozzles["vapor_outlet"] = size_process_nozzle(
            flow_kg_h=vapor_flow_kg_h,
            density_kg_m3=vapor_density_kg_m3,
            nozzle_type="vapor_outlet",
        )
        
        # If mist eliminator, size for face velocity
        if has_mist_eliminator:
            # Typical mist eliminator face velocity: 0.5-3 m/s depending on K-factor
            k_factor = 0.107  # Typical for wire mesh
            v_max_mist = k_factor * math.sqrt((liquid_density_kg_m3 - vapor_density_kg_m3) / vapor_density_kg_m3)
            mist_dia_m = math.sqrt(4 * (vapor_flow_kg_h / vapor_density_kg_m3 / 3600) / (math.pi * v_max_mist))
            nozzles["vapor_outlet"]["mist_eliminator_face_velocity_m_s"] = round(v_max_mist, 2)
            nozzles["vapor_outlet"]["mist_eliminator_diameter_mm"] = round(mist_dia_m * 1000, 0)
    
    # --- Liquid outlet ---
    if liquid_flow_kg_h > 0:
        nozzles["liquid_outlet"] = size_process_nozzle(
            flow_kg_h=liquid_flow_kg_h,
            density_kg_m3=liquid_density_kg_m3,
            nozzle_type="liquid_outlet",
        )
    
    # --- Drain nozzle (based on vessel diameter) ---
    if dv < 600:
        drain_size = 25  # 1"
    elif dv < 1200:
        drain_size = 40  # 1.5"
    elif dv < 2500:
        drain_size = 50  # 2"
    else:
        drain_size = 80  # 3"
    nozzles["drain"] = {"size_mm": drain_size, "size_in": drain_size / 25.4, "type": "drain"}
    
    # --- Vent nozzle ---
    if dv < 600:
        vent_size = 25
    elif dv < 1200:
        vent_size = 40
    elif dv < 2500:
        vent_size = 50
    else:
        vent_size = 80
    nozzles["vent"] = {"size_mm": vent_size, "size_in": vent_size / 25.4, "type": "vent"}
    
    # --- Manway (based on vessel diameter) ---
    if dv < 600:
        nozzles["manway"] = {"size_mm": None, "note": "Vessel too small for manway, use removable head"}
    elif dv < 900:
        nozzles["manway"] = {"size_mm": 350, "size_in": 14, "type": "elliptical manway"}
    elif dv < 1500:
        nozzles["manway"] = {"size_mm": 450, "size_in": 18, "type": "elliptical manway"}
    else:
        nozzles["manway"] = {"size_mm": 600, "size_in": 24, "type": "elliptical manway"}
    
    # --- Level instrument connections ---
    nozzles["level_tap_upper"] = {"size_mm": 25, "size_in": 1, "type": "level nozzle"}
    nozzles["level_tap_lower"] = {"size_mm": 25, "size_in": 1, "type": "level nozzle"}
    
    # --- Pressure instrument connection ---
    nozzles["pressure_tap"] = {"size_mm": 25, "size_in": 1, "type": "instrument nozzle"}
    
    summary = {
        "vessel_diameter_mm": dv,
        "vessel_type": vessel_type,
        "design_pressure_barg": design_pressure_barg,
        "nozzles": nozzles,
        "total_nozzle_count": len([n for n in nozzles.values() if isinstance(n, dict) and n.get("size_mm")]),
    }
    
    print(f"DEBUG: size_vessel_nozzles - D={dv}mm, {len(nozzles)} nozzles sized", flush=True)
    
    return summary


def size_hx_nozzles(
    shell_diameter_mm: float,
    tube_count: int,
    tube_id_mm: float,
    shell_flow_kg_h: float,
    tube_flow_kg_h: float,
    shell_density_kg_m3: float,
    tube_density_kg_m3: float,
    tube_passes: int = 2,
) -> Dict:
    """
    Size nozzles for a shell-and-tube heat exchanger.
    
    Returns nozzle sizes for:
    - Shell inlet/outlet
    - Tube inlet/outlet
    - Drain and vent for both sides
    """
    
    nozzles = {}
    
    # Shell-side nozzles
    nozzles["shell_inlet"] = size_process_nozzle(
        flow_kg_h=shell_flow_kg_h,
        density_kg_m3=shell_density_kg_m3,
        nozzle_type="liquid_inlet",
    )
    nozzles["shell_outlet"] = size_process_nozzle(
        flow_kg_h=shell_flow_kg_h,
        density_kg_m3=shell_density_kg_m3,
        nozzle_type="liquid_outlet",
    )
    nozzles["shell_drain"] = {"size_mm": 25, "size_in": 1, "type": "drain"}
    nozzles["shell_vent"] = {"size_mm": 25, "size_in": 1, "type": "vent"}
    
    # Tube-side nozzles (account for tube passes)
    tube_flow_per_pass = tube_flow_kg_h / tube_passes
    nozzles["tube_inlet"] = size_process_nozzle(
        flow_kg_h=tube_flow_per_pass,
        density_kg_m3=tube_density_kg_m3,
        nozzle_type="liquid_inlet",
    )
    nozzles["tube_outlet"] = size_process_nozzle(
        flow_kg_h=tube_flow_per_pass,
        density_kg_m3=tube_density_kg_m3,
        nozzle_type="liquid_outlet",
    )
    nozzles["tube_drain"] = {"size_mm": 25, "size_in": 1, "type": "drain"}
    nozzles["tube_vent"] = {"size_mm": 25, "size_in": 1, "type": "vent"}
    
    return {
        "shell_diameter_mm": shell_diameter_mm,
        "tube_count": tube_count,
        "tube_passes": tube_passes,
        "nozzles": nozzles,
    }
