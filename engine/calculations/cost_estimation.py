"""
Equipment Cost Estimation Module
Based on factor method and cost correlations.

References:
- Towler & Sinnott, "Chemical Engineering Design"
- Ulrich & Vasudevan, "Chemical Engineering Process Design and Economics"
- Matche online database
- Cost indices: CEPCI 2024 = 800 (baseline)

All costs in 2024 USD unless noted.
"""

from __future__ import annotations
import json
import math
from typing import Dict, List, Optional

# ============================================================================
# COST INDICES & CONVERSIONS
# ============================================================================

CEPCI_2024 = 800
CEPCI_2001 = 397  # Ulrich baseline year

# Currency
THB_PER_USD = 36.0

# Installation factors (bare equipment → installed)
INSTALLATION_FACTORS = {
    "shell_tube_hx": 2.5,
    "air_cooler": 2.2,
    "pressure_vessel_vertical": 3.0,
    "pressure_vessel_horizontal": 2.8,
    "column_trayed": 3.5,
    "column_packed": 3.2,
    "pump_centrifugal": 2.5,
    "pump_positive_displacement": 2.8,
    "compressor_reciprocating": 2.0,
    "compressor_centrifugal": 2.2,
    "compressor_screw": 2.0,
    "blower": 2.0,
    "vacuum_pump": 2.2,
    "tank_atmospheric": 2.5,
    "filter": 2.0,
    "dryer_adsorption": 2.5,
    "scrubber": 2.5,
    "valve_control": 1.5,
    "valve_on_off": 1.3,
    "instrumentation": 1.8,
}

# Indirect cost factors (fraction of total installed equipment)
INDIRECT_FACTORS = {
    "engineering": 0.15,
    "construction_management": 0.12,
    "contingency_conceptual": 0.25,  # ±30% accuracy
    "contingency_feed": 0.15,        # ±20% accuracy
    "contingency_detailed": 0.10,    # ±10% accuracy
    "contractor_overhead": 0.05,
}

# ============================================================================
# PURCHASE COST CORRELATIONS
# ============================================================================

def cost_shell_tube_hx(
    area_m2: float,
    material_factor: float = 1.0,
    pressure_factor: float = 1.0,
    type_factor: float = 1.0,
) -> Dict:
    """
    Shell & tube heat exchanger purchase cost.
    Based on: C = 15000 × (A/10)^0.65 × FM × FP × FT
    
    Args:
        area_m2: Heat transfer area in m²
        material_factor: 1.0=CS, 1.8=SS304, 2.5=SS316, 5.0=Hastelloy
        pressure_factor: 1.0 for <10 barg, increase for higher
        type_factor: 1.0=fixed tubesheet, 1.2=U-tube, 1.5=floating head
    """
    
    base_cost = 15000 * (area_m2 / 10) ** 0.65
    purchase_cost = base_cost * material_factor * pressure_factor * type_factor
    
    return {
        "equipment": "Shell & Tube Heat Exchanger",
        "area_m2": area_m2,
        "base_cost_usd": round(base_cost, 0),
        "purchase_cost_usd": round(purchase_cost, 0),
        "factors": {
            "material": material_factor,
            "pressure": pressure_factor,
            "type": type_factor,
        },
    }


def cost_air_cooler(
    area_m2: float,
    material_factor: float = 1.0,
) -> Dict:
    """Air-cooled heat exchanger. C = 12000 × (A/50)^0.7 × FM"""
    
    base_cost = 12000 * (area_m2 / 50) ** 0.7
    purchase_cost = base_cost * material_factor
    
    return {
        "equipment": "Air Cooled Heat Exchanger",
        "area_m2": area_m2,
        "purchase_cost_usd": round(purchase_cost, 0),
    }


def cost_pressure_vessel(
    volume_m3: float,
    diameter_m: float,
    length_m: float,
    design_pressure_barg: float,
    material_factor: float = 1.0,
    vessel_type: str = "vertical",
) -> Dict:
    """
    Pressure vessel purchase cost.
    Based on: C = 20000 × (V/10)^0.6 × (1 + 0.1×log(P/10)) × FM
    Add for trays/packing if column.
    """
    
    # Pressure factor: log-linear above 10 barg
    if design_pressure_barg > 10:
        pressure_factor = 1.0 + 0.1 * math.log10(design_pressure_barg / 10)
    else:
        pressure_factor = 1.0
    
    # Weight-based check (fallback)
    # Vessel weight ≈ π × D × L × t × ρ_steel
    # t = P×D/(2×S×E - P) + CA  [ASME thin-wall]
    S = 137.9e6  # CS allowable stress Pa (20,000 psi)
    E = 0.85  # Joint efficiency
    P_design = design_pressure_barg * 1e5 * 1.3  # 30% margin
    t_required = (P_design * diameter_m) / (2 * S * E - P_design)
    t_total = t_required + 0.003  # 3mm corrosion allowance
    t_total = max(t_total, 0.006)  # 6mm minimum
    
    surface_area = math.pi * diameter_m * (length_m + diameter_m)  # approx with 2 heads
    weight_kg = surface_area * t_total * 7850  # steel density
    
    # Cost correlation (base on weight for vessels)
    base_cost_per_kg = 8.0  # USD/kg for CS
    base_cost = weight_kg * base_cost_per_kg
    
    purchase_cost = base_cost * material_factor * pressure_factor
    
    # Type factor
    if vessel_type == "horizontal":
        purchase_cost *= 1.1
    
    return {
        "equipment": f"Pressure Vessel ({vessel_type})",
        "volume_m3": round(volume_m3, 3),
        "diameter_mm": round(diameter_m * 1000, 0),
        "length_mm": round(length_m * 1000, 0),
        "wall_thickness_mm": round(t_total * 1000, 1),
        "weight_kg": round(weight_kg, 0),
        "pressure_factor": round(pressure_factor, 3),
        "purchase_cost_usd": round(purchase_cost, 0),
    }


def cost_column(
    diameter_m: float,
    height_m: float,
    design_pressure_barg: float,
    n_trays: int = 0,
    tray_type: str = "sieve",
    packing_volume_m3: float = 0,
    material_factor: float = 1.0,
) -> Dict:
    """
    Distillation/absorption column cost.
    Base vessel + trays or packing.
    """
    
    # Vessel cost
    volume = math.pi * (diameter_m/2)**2 * height_m
    vessel = cost_pressure_vessel(
        volume_m3=volume,
        diameter_m=diameter_m,
        length_m=height_m,
        design_pressure_barg=design_pressure_barg,
        material_factor=material_factor,
        vessel_type="vertical",
    )
    
    vessel_cost = vessel["purchase_cost_usd"]
    
    # Internals cost
    internals_cost = 0
    if n_trays > 0:
        # Tray cost: 1500 × D^1.5 × FM per tray (D in meters)
        tray_base = 1500 * diameter_m ** 1.5
        if tray_type == "valve":
            tray_cost = tray_base * 1.3
        elif tray_type == "bubble_cap":
            tray_cost = tray_base * 1.8
        else:  # sieve
            tray_cost = tray_base
        internals_cost = n_trays * tray_cost
    elif packing_volume_m3 > 0:
        # Random packing: $5000/m³, structured: $8000/m³
        internals_cost = packing_volume_m3 * 6000  # average
    
    total_cost = vessel_cost + internals_cost
    
    return {
        "equipment": "Distillation/Absorption Column",
        "diameter_m": diameter_m,
        "height_m": height_m,
        "vessel_cost_usd": round(vessel_cost, 0),
        "n_trays": n_trays,
        "tray_type": tray_type,
        "packing_volume_m3": packing_volume_m3,
        "internals_cost_usd": round(internals_cost, 0),
        "purchase_cost_usd": round(total_cost, 0),
    }


def cost_pump(
    flow_m3_h: float,
    head_m: float,
    power_kw: float,
    pump_type: str = "centrifugal",
    material_factor: float = 1.0,
) -> Dict:
    """
    Pump purchase cost.
    C = 8000 × (Q/50)^0.4 × (H/30)^0.3 × FM
    """
    
    base_cost = 8000 * (flow_m3_h / 50) ** 0.4 * (head_m / 30) ** 0.3
    
    if pump_type == "positive_displacement":
        base_cost *= 1.5
    
    purchase_cost = base_cost * material_factor
    
    # Add motor cost
    motor_cost = 500 * power_kw ** 0.8
    
    return {
        "equipment": f"Pump ({pump_type})",
        "flow_m3_h": flow_m3_h,
        "head_m": head_m,
        "power_kw": power_kw,
        "pump_cost_usd": round(purchase_cost, 0),
        "motor_cost_usd": round(motor_cost, 0),
        "purchase_cost_usd": round(purchase_cost + motor_cost, 0),
    }


def cost_compressor(
    power_kw: float,
    compressor_type: str = "reciprocating",
    suction_pressure_barg: float = 1.0,
    discharge_pressure_barg: float = 10.0,
) -> Dict:
    """
    Compressor purchase cost.
    C = 50000 × (P/100)^0.8 × FT
    """
    
    # Type factor
    type_factors = {
        "reciprocating": 1.0,
        "centrifugal": 1.3,
        "screw": 0.9,
        "liquid_ring": 0.7,
        "rotary": 0.8,
    }
    ft = type_factors.get(compressor_type, 1.0)
    
    base_cost = 50000 * (power_kw / 100) ** 0.8
    purchase_cost = base_cost * ft
    
    # Driver cost (motor)
    driver_cost = 800 * power_kw ** 0.7
    
    return {
        "equipment": f"Compressor ({compressor_type})",
        "power_kw": power_kw,
        "suction_pressure_barg": suction_pressure_barg,
        "discharge_pressure_barg": discharge_pressure_barg,
        "compressor_cost_usd": round(purchase_cost, 0),
        "driver_cost_usd": round(driver_cost, 0),
        "purchase_cost_usd": round(purchase_cost + driver_cost, 0),
    }


def cost_vacuum_pump(
    capacity_m3_h: float,
    suction_pressure_mbar: float,
    power_kw: float,
    pump_type: str = "liquid_ring",
) -> Dict:
    """Vacuum pump cost. Similar to compressor with type factors."""
    
    base_cost = 30000 * (power_kw / 5) ** 0.7
    purchase_cost = base_cost * (0.8 if pump_type == "liquid_ring" else 1.0)
    driver_cost = 600 * power_kw ** 0.7
    
    return {
        "equipment": f"Vacuum Pump ({pump_type})",
        "capacity_m3_h": capacity_m3_h,
        "suction_pressure_mbar": suction_pressure_mbar,
        "power_kw": power_kw,
        "pump_cost_usd": round(purchase_cost, 0),
        "driver_cost_usd": round(driver_cost, 0),
        "purchase_cost_usd": round(purchase_cost + driver_cost, 0),
    }


def cost_storage_tank(
    volume_m3: float,
    tank_type: str = "vertical_cylindrical",
    material_factor: float = 1.0,
    design_pressure_barg: float = 0.2,
) -> Dict:
    """Atmospheric/low pressure storage tank cost."""
    
    if design_pressure_barg > 1.0:
        # Low pressure tank
        base_cost = 15000 * (volume_m3 / 50) ** 0.6
    else:
        # Atmospheric tank
        base_cost = 8000 * (volume_m3 / 100) ** 0.65
    
    purchase_cost = base_cost * material_factor
    
    return {
        "equipment": f"Storage Tank ({tank_type})",
        "volume_m3": volume_m3,
        "purchase_cost_usd": round(purchase_cost, 0),
    }


def cost_valve_control(
    size_mm: float,
    cv: float = None,
    material_factor: float = 1.0,
    actuation: str = "pneumatic",
) -> Dict:
    """Control valve cost."""
    
    size_in = size_mm / 25.4
    base_cost = 2000 * size_in ** 1.5
    
    actuation_factors = {
        "manual": 0.5,
        "pneumatic": 1.0,
        "electric": 1.2,
        "hydraulic": 1.5,
    }
    af = actuation_factors.get(actuation, 1.0)
    
    purchase_cost = base_cost * material_factor * af
    
    return {
        "equipment": f"Control Valve ({actuation})",
        "size_mm": size_mm,
        "size_in": round(size_in, 1),
        "purchase_cost_usd": round(purchase_cost, 0),
    }


def cost_adsorbent(
    mass_kg: float,
    adsorbent_type: str = "zeolite",
) -> Dict:
    """Adsorbent material cost."""
    
    cost_per_kg = {
        "zeolite_13x": 15,
        "zeolite_5a": 18,
        "activated_carbon": 8,
        "MIL-160": 200,
        "silica_gel": 12,
        "molecular_sieve": 25,
    }
    
    unit_cost = cost_per_kg.get(adsorbent_type, 20)
    total_cost = mass_kg * unit_cost
    
    return {
        "equipment": f"Adsorbent ({adsorbent_type})",
        "mass_kg": mass_kg,
        "unit_cost_usd_kg": unit_cost,
        "purchase_cost_usd": round(total_cost, 0),
    }


# ============================================================================
# PROJECT COST AGGREGATION
# ============================================================================

def estimate_project_cost(
    equipment_list: List[Dict],
    design_phase: str = "conceptual",
    include_indirect: bool = True,
    exchange_rate: float = THB_PER_USD,
) -> Dict:
    """
    Aggregate equipment costs into a full project cost estimate.
    
    Args:
        equipment_list: List of cost dicts from individual cost functions
        design_phase: "conceptual", "feed", or "detailed"
        include_indirect: Whether to add engineering, contingency, etc.
        exchange_rate: THB per USD
    
    Returns:
        Full project cost breakdown
    """
    
    # Sum bare equipment costs
    total_equipment = sum(eq.get("purchase_cost_usd", 0) for eq in equipment_list)
    
    # Installation
    installation_factors_applied = {}
    total_installed = 0
    
    for eq in equipment_list:
        eq_type = eq.get("equipment", "").lower()
        # Try to match to installation factor
        factor = 2.5  # default
        for key, f in INSTALLATION_FACTORS.items():
            key_words = key.replace("_", " ")
            if any(w in eq_type for w in key_words.split()):
                factor = f
                break
        
        installed = eq.get("purchase_cost_usd", 0) * factor
        total_installed += installed
        eq_name = eq.get("equipment", "Unknown")
        installation_factors_applied[eq_name] = factor
    
    # Direct costs
    direct_costs = {
        "equipment_fob": round(total_equipment, 0),
        "installation": round(total_installed - total_equipment, 0),
        "total_installed_equipment": round(total_installed, 0),
    }
    
    # Estimate piping, E&I, civil (factor of installed equipment)
    direct_costs["piping"] = round(total_installed * 0.40, 0)
    direct_costs["electrical"] = round(total_installed * 0.15, 0)
    direct_costs["instrumentation"] = round(total_installed * 0.20, 0)
    direct_costs["civil_structural"] = round(total_installed * 0.15, 0)
    
    direct_total = sum(direct_costs.values())
    
    result = {
        "design_phase": design_phase,
        "cost_year": 2024,
        "currency": "USD",
        "equipment_summary": equipment_list,
        "installation_factors": installation_factors_applied,
        "direct_costs": {**direct_costs, "direct_total": direct_total},
    }
    
    if include_indirect:
        # Indirect costs
        eng_factor = INDIRECT_FACTORS["engineering"]
        cm_factor = INDIRECT_FACTORS["construction_management"]
        co_factor = INDIRECT_FACTORS["contractor_overhead"]
        
        contingency_key = f"contingency_{design_phase}"
        cont_factor = INDIRECT_FACTORS.get(contingency_key, 0.15)
        
        indirect_costs = {
            "engineering": round(direct_total * eng_factor, 0),
            "construction_management": round(direct_total * cm_factor, 0),
            "contractor_overhead": round(direct_total * co_factor, 0),
            "contingency": round(direct_total * cont_factor, 0),
        }
        indirect_total = sum(indirect_costs.values())
        
        total_capex_usd = direct_total + indirect_total
        
        result["indirect_costs"] = {**indirect_costs, "indirect_total": indirect_total}
        result["total_capex_usd"] = round(total_capex_usd, 0)
        result["total_capex_thb"] = round(total_capex_usd * exchange_rate, 0)
        result["exchange_rate"] = exchange_rate
        result["accuracy_range"] = {
            "conceptual": "+/- 30%",
            "feed": "+/- 20%",
            "detailed": "+/- 10%",
        }.get(design_phase, "+/- 30%")
    
    return result


def estimate_annual_opex(
    electricity_kw: float,
    operating_hours_per_year: float = 8000,
    electricity_cost_per_kwh: float = 0.11,  # USD
    cooling_water_m3_h: float = 0,
    cooling_water_cost_per_m3: float = 0.05,
    steam_kg_h: float = 0,
    steam_cost_per_ton: float = 15.0,
    chemicals_cost_per_year: float = 0,
    adsorbent_replacement_kg_per_year: float = 0,
    adsorbent_cost_per_kg: float = 20,
    total_capex_usd: float = 0,
    labor_fte: float = 0.5,
    labor_cost_per_fte: float = 15000,  # USD/year (Thailand)
) -> Dict:
    """Estimate annual operating cost."""
    
    electricity = electricity_kw * operating_hours_per_year * electricity_cost_per_kwh
    cooling = cooling_water_m3_h * operating_hours_per_year * cooling_water_cost_per_m3
    steam = (steam_kg_h / 1000) * operating_hours_per_year * steam_cost_per_ton
    adsorbent = adsorbent_replacement_kg_per_year * adsorbent_cost_per_kg
    labor = labor_fte * labor_cost_per_fte
    maintenance = total_capex_usd * 0.03  # 3% of CapEx
    insurance = total_capex_usd * 0.01   # 1% of CapEx
    
    total = electricity + cooling + steam + chemicals_cost_per_year + adsorbent + labor + maintenance + insurance
    
    return {
        "operating_hours_per_year": operating_hours_per_year,
        "variable_costs": {
            "electricity": round(electricity, 0),
            "cooling_water": round(cooling, 0),
            "steam": round(steam, 0),
            "chemicals": round(chemicals_cost_per_year, 0),
            "adsorbent_replacement": round(adsorbent, 0),
        },
        "fixed_costs": {
            "labor": round(labor, 0),
            "maintenance": round(maintenance, 0),
            "insurance": round(insurance, 0),
        },
        "total_annual_opex_usd": round(total, 0),
        "total_annual_opex_thb": round(total * THB_PER_USD, 0),
    }
