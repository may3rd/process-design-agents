"""
Material Selection Module for Process Equipment
Based on NACE, ASME, and industry practice.

Provides material recommendations based on:
- Operating temperature and pressure
- Fluid corrosivity (pH, chlorides, H2S, CO2)
- Service type (general, sour, caustic, amine, etc.)
"""

from __future__ import annotations
import json
from typing import Dict, List, Optional

# ============================================================================
# MATERIAL DATABASE
# ============================================================================

MATERIALS = {
    "CS_A106B": {
        "name": "Carbon Steel (ASTM A106 Gr B)",
        "type": "carbon_steel",
        "max_temp_c": 425,
        "min_temp_c": -29,
        "max_pressure_bar": 200,
        "cost_factor": 1.0,
        "corrosion_resistance": "low",
        "notes": "General hydrocarbon service, non-corrosive",
    },
    "CS_A516_70": {
        "name": "Carbon Steel (ASTM A516 Gr 70)",
        "type": "carbon_steel",
        "max_temp_c": 400,
        "min_temp_c": -46,
        "max_pressure_bar": 200,
        "cost_factor": 1.0,
        "corrosion_resistance": "low",
        "notes": "Pressure vessel plate, low-temp capable",
    },
    "SS304": {
        "name": "Stainless Steel 304/304L (ASTM A312 TP304L)",
        "type": "stainless_300",
        "max_temp_c": 815,
        "min_temp_c": -196,
        "max_pressure_bar": 200,
        "cost_factor": 3.5,
        "corrosion_resistance": "moderate",
        "notes": "General corrosion resistance, not for chlorides >50 ppm",
    },
    "SS316": {
        "name": "Stainless Steel 316/316L (ASTM A312 TP316L)",
        "type": "stainless_300",
        "max_temp_c": 815,
        "min_temp_c": -196,
        "max_pressure_bar": 200,
        "cost_factor": 4.0,
        "corrosion_resistance": "good",
        "notes": "Better chloride resistance than 304, pitting possible >100 ppm Cl-",
    },
    "SS321": {
        "name": "Stainless Steel 321 (ASTM A312 TP321)",
        "type": "stainless_300",
        "max_temp_c": 870,
        "min_temp_c": -196,
        "max_pressure_bar": 200,
        "cost_factor": 4.5,
        "corrosion_resistance": "good",
        "notes": "High-temp service, stabilized against sensitization",
    },
    "SS347": {
        "name": "Stainless Steel 347 (ASTM A312 TP347)",
        "type": "stainless_300",
        "max_temp_c": 870,
        "min_temp_c": -196,
        "max_pressure_bar": 200,
        "cost_factor": 5.0,
        "corrosion_resistance": "good",
        "notes": "High-temp service above 500°C, Nb stabilized",
    },
    "DUPLEX_2205": {
        "name": "Duplex 2205 (ASTM A790 S31803)",
        "type": "duplex",
        "max_temp_c": 300,
        "min_temp_c": -50,
        "max_pressure_bar": 300,
        "cost_factor": 5.5,
        "corrosion_resistance": "very_good",
        "notes": "High strength, chloride SCC resistance, max 300°C",
    },
    "ALLOY_825": {
        "name": "Alloy 825 (ASTM B423 N08825)",
        "type": "nickel_alloy",
        "max_temp_c": 540,
        "min_temp_c": -196,
        "max_pressure_bar": 200,
        "cost_factor": 12.0,
        "corrosion_resistance": "excellent",
        "notes": "H2S, H2SO4, phosphoric acid service",
    },
    "ALLOY_C276": {
        "name": "Alloy C-276 (ASTM B575 N10276)",
        "type": "nickel_alloy",
        "max_temp_c": 650,
        "min_temp_c": -196,
        "max_pressure_bar": 200,
        "cost_factor": 18.0,
        "corrosion_resistance": "outstanding",
        "notes": "Severe corrosion, mixed acids, wet chlorine",
    },
    "ALLOY_625": {
        "name": "Alloy 625 (ASTM B443 N06625)",
        "type": "nickel_alloy",
        "max_temp_c": 980,
        "min_temp_c": -196,
        "max_pressure_bar": 200,
        "cost_factor": 16.0,
        "corrosion_resistance": "outstanding",
        "notes": "High temp + corrosion, offshore, seawater",
    },
    "TITANIUM_GR2": {
        "name": "Titanium Gr 2 (ASTM B337 Gr 2)",
        "type": "titanium",
        "max_temp_c": 315,
        "min_temp_c": -50,
        "max_pressure_bar": 100,
        "cost_factor": 20.0,
        "corrosion_resistance": "outstanding",
        "notes": "Seawater, hypochlorite, wet chlorine, oxidizing media",
    },
    "AL_5083": {
        "name": "Aluminum 5083 (ASTM B209)",
        "type": "aluminum",
        "max_temp_c": 65,
        "min_temp_c": -269,
        "max_pressure_bar": 10,
        "cost_factor": 2.0,
        "corrosion_resistance": "moderate",
        "notes": "Cryogenic service, low pressure only",
    },
}

# ============================================================================
# SERVICE-BASED RECOMMENDATIONS
# ============================================================================

SERVICE_RULES = {
    "general_hc": {
        "description": "General hydrocarbon (non-corrosive, no H2S)",
        "max_temp_c": 425,
        "shell": "CS_A106B",
        "internals": "CS_A106B",
        "bolting": "B7/2H",
        "notes": "Sweet hydrocarbon service",
    },
    "sour_service": {
        "description": "Sour service (H2S > 0.05 psia per NACE MR0175)",
        "max_temp_c": 232,
        "shell": "CS_A516_70",
        "internals": "SS316",
        "bolting": "L7/2H",
        "notes": "NACE MR0175 / ISO 15156 compliant, HRC ≤22",
    },
    "high_temp_hc": {
        "description": "High temperature hydrocarbon (>425°C)",
        "max_temp_c": 870,
        "shell": "SS321",
        "internals": "SS321",
        "bolting": "B8M Cl2",
        "notes": "Above creep threshold for CS, use stabilized SS",
    },
    "low_temp": {
        "description": "Low temperature service (-29°C to -46°C)",
        "max_temp_c": 400,
        "min_temp_c": -46,
        "shell": "CS_A516_70",
        "internals": "CS_A516_70",
        "bolting": "L7/2H",
        "notes": "Normalized CS suitable to -46°C",
    },
    "cryogenic": {
        "description": "Cryogenic service (below -46°C)",
        "max_temp_c": 65,
        "min_temp_c": -269,
        "shell": "AL_5083",
        "internals": "SS304",
        "bolting": "B8M Cl2",
        "notes": "Aluminum for LNG, SS for nitrogen/oxygen",
    },
    "amine_service": {
        "description": "Amine service (MEA, DEA, MDEA)",
        "max_temp_c": 150,
        "shell": "SS304",
        "internals": "SS316",
        "bolting": "B7/2H",
        "notes": "SS for amine corrosion, avoid copper alloys",
    },
    "caustic_service": {
        "description": "Caustic service (NaOH, KOH)",
        "max_temp_c": 85,
        "shell": "SS304",
        "internals": "SS304",
        "bolting": "B8M Cl2",
        "notes": "Avoid CS above 50°C caustic, SCC risk",
    },
    "seawater": {
        "description": "Seawater or chloride >1000 ppm",
        "max_temp_c": 80,
        "shell": "DUPLEX_2205",
        "internals": "TITANIUM_GR2",
        "bolting": "B8M Cl2",
        "notes": "Duplex for shell, titanium for tubes/ internals",
    },
    "sulfuric_acid": {
        "description": "Sulfuric acid service",
        "max_temp_c": 80,
        "shell": "ALLOY_825",
        "internals": "ALLOY_825",
        "bolting": "B8M Cl2",
        "notes": "Concentration dependent, Alloy 825 for general",
    },
    "hcl_service": {
        "description": "Hydrochloric acid service",
        "max_temp_c": 80,
        "shell": "ALLOY_C276",
        "internals": "ALLOY_C276",
        "bolting": "B8M Cl2",
        "notes": "Very corrosive, C-276 minimum",
    },
    "co2_wet": {
        "description": "Wet CO2 service (carbonic acid)",
        "max_temp_c": 150,
        "shell": "SS316",
        "internals": "SS316",
        "bolting": "B7/2H",
        "notes": "CO2 + H2O forms carbonic acid, SS316 resists",
    },
    "mild_service": {
        "description": "Mildly corrosive, general chemical",
        "max_temp_c": 200,
        "shell": "SS304",
        "internals": "SS304",
        "bolting": "B8M Cl2",
        "notes": "General chemical service",
    },
}


def select_material(
    service_type: str = "general_hc",
    fluid_description: str = "",
    temperature_c: float = 25.0,
    pressure_barg: float = 5.0,
    chloride_ppm: float = 0,
    h2s_ppm: float = 0,
    ph: float = 7.0,
    component: str = "shell",
) -> Dict:
    """
    Select appropriate material based on service conditions.
    
    Args:
        service_type: Service category key from SERVICE_RULES
        fluid_description: Free-text description of fluid
        temperature_c: Operating temperature in °C
        pressure_barg: Operating pressure in barg
        chloride_ppm: Chloride concentration in ppm
        h2s_ppm: H2S concentration in ppm
        ph: Fluid pH
        component: Component type (shell, internals, bolting, tubes)
    
    Returns:
        Dict with material selection and justification
    """
    
    print(f"DEBUG: select_material - service={service_type}, T={temperature_c}°C, "
          f"P={pressure_barg}barg, Cl-={chloride_ppm}ppm, H2S={h2s_ppm}ppm, pH={ph}", flush=True)
    
    # Get base recommendation from service rules
    if service_type in SERVICE_RULES:
        rule = SERVICE_RULES[service_type]
        base_material_key = rule.get(component, rule["shell"])
    else:
        base_material_key = "CS_A106B"
        rule = {"description": "Unknown service", "notes": "Defaulting to CS"}
    
    base_material = MATERIALS.get(base_material_key, MATERIALS["CS_A106B"])
    
    # Override logic based on conditions
    selected_key = base_material_key
    selected = base_material.copy()
    overrides = []
    
    # Temperature override
    if temperature_c > selected["max_temp_c"]:
        if temperature_c > 650:
            selected_key = "ALLOY_625"
            overrides.append(f"T={temperature_c}°C exceeds {selected['name']} limit ({selected['max_temp_c']}°C)")
        elif temperature_c > 425:
            selected_key = "SS321"
            overrides.append(f"High temperature requires stabilized SS")
        elif temperature_c > 300:
            selected_key = "SS316"
            overrides.append(f"T={temperature_c}°C exceeds CS limit")
        selected = MATERIALS[selected_key].copy()
    
    # Temperature below minimum
    if temperature_c < selected.get("min_temp_c", -273):
        if temperature_c < -46:
            selected_key = "AL_5083"
            overrides.append(f"T={temperature_c}°C is cryogenic")
        else:
            selected_key = "CS_A516_70"
            overrides.append(f"Low temperature requires impact-tested CS")
        selected = MATERIALS[selected_key].copy()
    
    # Chloride override (SCC risk for austenitic SS, general corrosion for CS)
    if chloride_ppm > 50:
        if selected["type"].startswith("stainless_300"):
            if chloride_ppm > 1000:
                selected_key = "TITANIUM_GR2"
                overrides.append(f"Cl-={chloride_ppm}ppm > 1000ppm, titanium needed for SCC")
                selected = MATERIALS[selected_key].copy()
            elif chloride_ppm > 200:
                selected_key = "DUPLEX_2205"
                overrides.append(f"Cl-={chloride_ppm}ppm > 200ppm, duplex for SCC resistance")
                selected = MATERIALS[selected_key].copy()
            elif chloride_ppm > 50:
                selected_key = "SS316"
                overrides.append(f"Cl-={chloride_ppm}ppm > 50ppm, upgrade to 316 minimum for SCC")
                selected = MATERIALS[selected_key].copy()
        elif selected["type"] == "carbon_steel":
            if chloride_ppm > 500 and temperature_c > 60:
                selected_key = "SS316"
                overrides.append(f"Cl-={chloride_ppm}ppm at {temperature_c}°C: CS corrosion rate excessive, upgrade to SS316")
                selected = MATERIALS[selected_key].copy()
            elif chloride_ppm > 200:
                overrides.append(f"WARNING: Cl-={chloride_ppm}ppm: monitor CS corrosion rate, consider corrosion allowance increase")
    
    # H2S override (sour service)
    if h2s_ppm > 50 and not service_type == "sour_service":
        overrides.append(f"H2S={h2s_ppm}ppm detected, consider sour service rating (NACE MR0175)")
    
    # Low pH override
    if ph < 4.0:
        if selected["corrosion_resistance"] in ["low", "moderate"]:
            selected_key = "ALLOY_825"
            overrides.append(f"pH={ph} is acidic, nickel alloy recommended")
            selected = MATERIALS[selected_key].copy()
    
    # Check pressure rating
    if pressure_barg > selected["max_pressure_bar"]:
        overrides.append(f"WARNING: P={pressure_barg}barg exceeds material rating ({selected['max_pressure_bar']}barg)")
    
    result = {
        "material_key": selected_key,
        "material_name": selected["name"],
        "material_type": selected["type"],
        "temperature_range_c": {"min": selected["min_temp_c"], "max": selected["max_temp_c"]},
        "max_pressure_bar": selected["max_pressure_bar"],
        "cost_factor": selected["cost_factor"],
        "corrosion_resistance": selected["corrosion_resistance"],
        "service_type": service_type,
        "service_description": rule["description"],
        "component": component,
        "overrides_applied": overrides,
        "notes": rule.get("notes", ""),
        "material_notes": selected["notes"],
    }
    
    print(f"DEBUG: select_material - selected: {selected['name']}", flush=True)
    if overrides:
        print(f"DEBUG: select_material - overrides: {overrides}", flush=True)
    
    return result


def select_all_materials(
    service_type: str = "general_hc",
    fluid_description: str = "",
    temperature_c: float = 25.0,
    pressure_barg: float = 5.0,
    chloride_ppm: float = 0,
    h2s_ppm: float = 0,
    ph: float = 7.0,
) -> Dict:
    """
    Select materials for all major components of a pressure vessel or heat exchanger.
    
    Returns:
        Dict with material selections for shell, internals, bolting, tubes
    """
    
    components = ["shell", "internals", "bolting"]
    if "heat_exchanger" in fluid_description.lower() or "exchanger" in fluid_description.lower():
        components.append("tubes")
    
    results = {}
    for comp in components:
        if comp in SERVICE_RULES.get(service_type, {}) or comp == "shell":
            results[comp] = select_material(
                service_type=service_type,
                fluid_description=fluid_description,
                temperature_c=temperature_c,
                pressure_barg=pressure_barg,
                chloride_ppm=chloride_ppm,
                h2s_ppm=h2s_ppm,
                ph=ph,
                component=comp,
            )
    
    return {
        "service": service_type,
        "conditions": {
            "temperature_c": temperature_c,
            "pressure_barg": pressure_barg,
            "chloride_ppm": chloride_ppm,
            "h2s_ppm": h2s_ppm,
            "ph": ph,
        },
        "materials": results,
    }


def estimate_material_cost_factor(
    material_key: str,
    quantity_kg: float,
    base_cost_per_kg_usd: float = 5.0,
) -> Dict:
    """
    Estimate material cost relative to carbon steel baseline.
    
    Args:
        material_key: Material identifier from MATERIALS dict
        quantity_kg: Estimated material weight in kg
        base_cost_per_kg_usd: Base CS cost per kg (default $5/kg)
    
    Returns:
        Cost estimate dict
    """
    
    material = MATERIALS.get(material_key)
    if not material:
        return {"error": f"Unknown material: {material_key}"}
    
    cost_per_kg = base_cost_per_kg_usd * material["cost_factor"]
    total_cost = cost_per_kg * quantity_kg
    
    cs_cost = base_cost_per_kg_usd * quantity_kg
    
    return {
        "material": material["name"],
        "quantity_kg": quantity_kg,
        "cost_per_kg_usd": round(cost_per_kg, 2),
        "total_cost_usd": round(total_cost, 2),
        "cs_baseline_cost_usd": round(cs_cost, 2),
        "cost_premium_pct": round((material["cost_factor"] - 1.0) * 100, 1),
    }
