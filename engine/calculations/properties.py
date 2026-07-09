"""
Fluid Properties Helper - Wraps CoolProp.PropsSI() with clean interface.
Provides thermophysical property lookups for process engineering calculations.
"""

from __future__ import annotations

import json
from typing import Dict, Optional

# Try to import CoolProp. Fail loudly if unavailable during real calculations.
try:
    from CoolProp.CoolProp import PropsSI
    COOLPROP_AVAILABLE = True
    print("DEBUG: properties.py - CoolProp library loaded successfully.", flush=True)
except ImportError:
    COOLPROP_AVAILABLE = False
    print("DEBUG: properties.py - CoolProp not available.", flush=True)


# ============================================================================
# FALLBACK PROPERTY TABLE
# ============================================================================
# Properties at ~25°C, 1 atm (unless noted)
# Format: {Cp_J_kgK, density_kg_m3, viscosity_Pa_s, thermal_conductivity_W_mK}
FALLBACK_PROPERTIES = {
    "water": {
        "Cp_J_kgK": 4182.0,
        "density_kg_m3": 997.0,
        "viscosity_Pa_s": 0.00089,
        "thermal_conductivity_W_mK": 0.607,
        "molecular_weight_g_mol": 18.015,
    },
    "air": {
        "Cp_J_kgK": 1006.0,
        "density_kg_m3": 1.184,
        "viscosity_Pa_s": 1.84e-5,
        "thermal_conductivity_W_mK": 0.0261,
        "molecular_weight_g_mol": 28.97,
    },
    "nitrogen": {
        "Cp_J_kgK": 1040.0,
        "density_kg_m3": 1.145,
        "viscosity_Pa_s": 1.76e-5,
        "thermal_conductivity_W_mK": 0.0259,
        "molecular_weight_g_mol": 28.014,
    },
    "n2": {
        "Cp_J_kgK": 1040.0,
        "density_kg_m3": 1.145,
        "viscosity_Pa_s": 1.76e-5,
        "thermal_conductivity_W_mK": 0.0259,
        "molecular_weight_g_mol": 28.014,
    },
    "co2": {
        "Cp_J_kgK": 844.0,
        "density_kg_m3": 1.808,
        "viscosity_Pa_s": 1.47e-5,
        "thermal_conductivity_W_mK": 0.0166,
        "molecular_weight_g_mol": 44.01,
    },
    "methane": {
        "Cp_J_kgK": 2222.0,
        "density_kg_m3": 0.656,
        "viscosity_Pa_s": 1.10e-5,
        "thermal_conductivity_W_mK": 0.0338,
        "molecular_weight_g_mol": 16.04,
    },
    "ch4": {
        "Cp_J_kgK": 2222.0,
        "density_kg_m3": 0.656,
        "viscosity_Pa_s": 1.10e-5,
        "thermal_conductivity_W_mK": 0.0338,
        "molecular_weight_g_mol": 16.04,
    },
    "ethane": {
        "Cp_J_kgK": 1760.0,
        "density_kg_m3": 1.235,
        "viscosity_Pa_s": 9.2e-6,
        "thermal_conductivity_W_mK": 0.0212,
        "molecular_weight_g_mol": 30.07,
    },
    "c2h6": {
        "Cp_J_kgK": 1760.0,
        "density_kg_m3": 1.235,
        "viscosity_Pa_s": 9.2e-6,
        "thermal_conductivity_W_mK": 0.0212,
        "molecular_weight_g_mol": 30.07,
    },
    "propane": {
        "Cp_J_kgK": 1678.0,
        "density_kg_m3": 1.832,
        "viscosity_Pa_s": 8.2e-6,
        "thermal_conductivity_W_mK": 0.0177,
        "molecular_weight_g_mol": 44.096,
    },
    "c3h8": {
        "Cp_J_kgK": 1678.0,
        "density_kg_m3": 1.832,
        "viscosity_Pa_s": 8.2e-6,
        "thermal_conductivity_W_mK": 0.0177,
        "molecular_weight_g_mol": 44.096,
    },
    "ethanol": {
        "Cp_J_kgK": 2440.0,
        "density_kg_m3": 789.0,
        "viscosity_Pa_s": 0.001095,
        "thermal_conductivity_W_mK": 0.169,
        "molecular_weight_g_mol": 46.07,
    },
    "c2h5oh": {
        "Cp_J_kgK": 2440.0,
        "density_kg_m3": 789.0,
        "viscosity_Pa_s": 0.001095,
        "thermal_conductivity_W_mK": 0.169,
        "molecular_weight_g_mol": 46.07,
    },
}

# Map common fluid names to CoolProp fluid identifiers
COOLPROP_FLUID_MAP = {
    "water": "Water",
    "air": "Air",
    "nitrogen": "Nitrogen",
    "n2": "Nitrogen",
    "co2": "CarbonDioxide",
    "carbon dioxide": "CarbonDioxide",
    "methane": "Methane",
    "ch4": "Methane",
    "ethane": "Ethane",
    "c2h6": "Ethane",
    "propane": "Propane",
    "c3h8": "Propane",
    "ethanol": "Ethanol",
    "c2h5oh": "Ethanol",
    "steam": "Water",
    "oxygen": "Oxygen",
    "o2": "Oxygen",
    "hydrogen": "Hydrogen",
    "h2": "Hydrogen",
    "butane": "n-Butane",
    "c4h10": "n-Butane",
}


def _celsius_to_kelvin(T_c: float) -> float:
    """Convert Celsius to Kelvin."""
    return T_c + 273.15


def _barg_to_pa(P_barg: float) -> float:
    """Convert barg to absolute pressure in Pa."""
    return (P_barg + 1.01325) * 100_000


def get_fluid_properties(
    component: str,
    T_c: float,
    P_barg: float,
) -> dict:
    """
    Retrieve thermophysical properties for a fluid component.

    Wraps CoolProp.PropsSI() with a clean interface.
    This helper must fail loudly if CoolProp is unavailable so the pipeline
    does not silently degrade into table lookups while claiming rigorous sizing.

    Args:
        component: Fluid name (e.g., "water", "air", "nitrogen", "propane").
        T_c: Temperature in degrees Celsius.
        P_barg: Pressure in barg (gauge).

    Returns:
        dict with keys:
            - Cp_J_kgK: Specific heat capacity at constant pressure [J/kg-K]
            - density_kg_m3: Density [kg/m³]
            - viscosity_Pa_s: Dynamic viscosity [Pa·s]
            - thermal_conductivity_W_mK: Thermal conductivity [W/m-K]
            - source: "coolprop"
    """
    component_lower = component.strip().lower()
    T_K = _celsius_to_kelvin(T_c)
    P_Pa = _barg_to_pa(P_barg)

    result = {
        "Cp_J_kgK": 0.0,
        "density_kg_m3": 0.0,
        "viscosity_Pa_s": 0.0,
        "thermal_conductivity_W_mK": 0.0,
        "source": "unknown",
        "temperature_c": T_c,
        "pressure_barg": P_barg,
    }

    if not COOLPROP_AVAILABLE:
        raise RuntimeError("CoolProp is required for equipment-sizing property calculations but is not available in the active Python environment.")

    coolprop_name = COOLPROP_FLUID_MAP.get(component_lower, component.capitalize())
    try:
        print(f"DEBUG: get_fluid_properties - Querying CoolProp for '{coolprop_name}' at T={T_K:.2f}K, P={P_Pa:.0f}Pa", flush=True)

        cp = PropsSI("C", "T", T_K, "P", P_Pa, coolprop_name)
        rho = PropsSI("D", "T", T_K, "P", P_Pa, coolprop_name)
        mu = PropsSI("V", "T", T_K, "P", P_Pa, coolprop_name)
        k = PropsSI("L", "T", T_K, "P", P_Pa, coolprop_name)

        result["Cp_J_kgK"] = round(cp, 2)
        result["density_kg_m3"] = round(rho, 4)
        result["viscosity_Pa_s"] = round(mu, 8)
        result["thermal_conductivity_W_mK"] = round(k, 6)
        result["source"] = "coolprop"

        print(f"DEBUG: get_fluid_properties - CoolProp result: Cp={cp:.1f}, rho={rho:.4f}, mu={mu:.2e}, k={k:.6f}", flush=True)
        return result

    except Exception as e:
        raise RuntimeError(f"CoolProp property lookup failed for component '{component}' (mapped as '{coolprop_name}') at T={T_c}°C, P={P_barg} barg: {e}")


def get_component_mw(component: str) -> Optional[float]:
    """
    Get molecular weight for a component from fallback table.

    Args:
        component: Fluid name.

    Returns:
        Molecular weight in g/mol, or None if not found.
    """
    component_lower = component.strip().lower()
    if component_lower in FALLBACK_PROPERTIES:
        return FALLBACK_PROPERTIES[component_lower].get("molecular_weight_g_mol")
    return None


def list_available_components() -> list:
    """List all components available in the fallback table."""
    # Deduplicate (some have aliases)
    unique = set()
    for key, val in FALLBACK_PROPERTIES.items():
        unique.add(key)
    return sorted(unique)


if __name__ == "__main__":
    # Quick self-test
    print("=== properties.py Self-Test ===")
    for comp in ["water", "air", "nitrogen", "propane"]:
        props = get_fluid_properties(comp, 25.0, 1.0)
        print(f"\n{comp}: {json.dumps(props, indent=2)}")
