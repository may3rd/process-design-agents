"""
Chemical data lookup using local libraries.
All methods assume the workspace .venv is available.
"""

import json
from typing import Dict, List, Optional

try:
    from chemicals import search_chemical, MW, Tb, Tc, Pc, omega, GWP
except ImportError:
    search_chemical = MW = Tb = Tc = Pc = omega = GWP = None

try:
    from chemicals.safety import IDLH, TWA
except ImportError:
    IDLH = TWA = None

try:
    import CoolProp.CoolProp as CP
except ImportError:
    CP = None


def get_chemical_constants(name: str) -> Dict:
    """
    Retrieve basic molecular and critical constants via chemicals library.
    Uses `search_chemical` to normalize the identifier first, then queries constants by CAS.
    """
    if search_chemical is None or MW is None:
        raise RuntimeError("chemicals library not available in runtime environment")
    try:
        meta = search_chemical(name)
        cas = meta.CASs
        mw = meta.MW if getattr(meta, 'MW', None) is not None else MW(cas)
        tb_k = Tb(cas)
        tc_k = Tc(cas)
        pc_pa = Pc(cas)
        om = omega(cas)
        try:
            gwp = GWP(cas, 100) if GWP is not None else None
        except Exception:
            gwp = None
        canonical_name = getattr(meta, 'common_name', None) or getattr(meta, 'name', None) or name
        nbp_c = (tb_k - 273.15) if tb_k is not None else None
        tc_c = (tc_k - 273.15) if tc_k is not None else None
        pc_bar = (pc_pa / 1e5) if pc_pa is not None else None
        return {
            "canonical_name": canonical_name,
            "cas_number": cas,
            "cas": cas,
            "formula": getattr(meta, 'formula', None),
            "smiles": getattr(meta, 'smiles', None),
            "molecular_weight_g_mol": mw,
            "mw_g_mol": mw,
            "normal_boiling_point_C": nbp_c,
            "nbp_c": nbp_c,
            "critical_temperature_C": tc_c,
            "tc_c": tc_c,
            "critical_pressure_bar": pc_bar,
            "pc_bar": pc_bar,
            "acentric_factor": om,
            "gwp_100": gwp,
            "source": "chemicals library",
            "data_source": "chemicals library",
        }
    except Exception as e:
        return {"error": f"chemicals lookup failed for {name}: {e}"}


def get_safety_data(name: str) -> Dict:
    """
    Retrieve IDLH and TWA exposure limits when the installed chemicals version exposes them.
    Gracefully degrade to unavailable fields otherwise.
    """
    if IDLH is None or TWA is None:
        return {
            "idlh_ppm": None,
            "twa_ppm": None,
            "source": "chemicals safety unavailable in installed version",
        }
    try:
        idlh_val = IDLH(name)  # ppm
        twa_val = TWA(name)    # ppm
        return {
            "idlh_ppm": idlh_val,
            "twa_ppm": twa_val,
            "source": "chemicals safety",
        }
    except Exception as e:
        return {"error": f"safety data lookup failed for {name}: {e}"}


def get_coolprop_fluid_list() -> List[str]:
    """
    Return list of fluid names known to CoolProp.
    """
    if CP is None:
        return []
    try:
        return CP.get_global_param_string("FluidsList").split(',')
    except:
        return []


def is_in_coolprop(name: str) -> bool:
    """
    Check if a chemical is in CoolProp's fluid list.
    """
    fluids = get_coolprop_fluid_list()
    # CoolProp names are usually capitalized (Ethanol, Water, etc.)
    # Try exact match and case‑insensitive
    if name in fluids:
        return True
    lower_fluids = [f.lower() for f in fluids]
    return name.lower() in lower_fluids


def get_coolprop_fluid_name(name: str) -> Optional[str]:
    """
    Map a common name to CoolProp's canonical fluid name.
    Returns None if not found.
    """
    fluids = get_coolprop_fluid_list()
    if name in fluids:
        return name
    lower_fluids = [f.lower() for f in fluids]
    try:
        idx = lower_fluids.index(name.lower())
        return fluids[idx]
    except ValueError:
        return None


def lookup_all(name: str) -> Dict:
    """
    Comprehensive lookup for a single chemical.
    """
    result = {"name": name}
    # constants
    const = get_chemical_constants(name)
    if "error" not in const:
        result.update(const)
    else:
        result["constants_error"] = const["error"]
    # safety
    safety = get_safety_data(name)
    if "error" not in safety:
        result.update(safety)
    else:
        result["safety_error"] = safety["error"]
    # CoolProp availability
    result["in_coolprop"] = is_in_coolprop(name)
    result["coolprop_name"] = get_coolprop_fluid_name(name) if result["in_coolprop"] else None
    return result


def batch_lookup(names: List[str]) -> Dict[str, Dict]:
    """
    Look up multiple chemicals.
    """
    return {name: lookup_all(name) for name in names}


if __name__ == "__main__":
    # Quick test
    test = lookup_all("ethanol")
    print(json.dumps(test, indent=2))
