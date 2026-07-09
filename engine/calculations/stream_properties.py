"""
Stream property estimation using local libraries.
All methods assume the workspace .venv is available.
"""

import json
import sys
from typing import Dict, List, Optional, Tuple, Union

# Import libraries that are now available in the local .venv
try:
    import CoolProp.CoolProp as CP
    from CoolProp.CoolProp import AbstractState
except ImportError:
    CP = None
    AbstractState = None

try:
    from thermo import ChemicalConstantsPackage, PRMIX, CEOSLiquid, CEOSGas, FlashVL, Mixture
except ImportError:
    ChemicalConstantsPackage = PRMIX = CEOSLiquid = CEOSGas = FlashVL = Mixture = None

try:
    from chemicals import MW, Tb, Tc, Pc, omega, GWP
except ImportError:
    MW = Tb = Tc = Pc = omega = GWP = None

try:
    from chemicals.safety import IDLH, TWA
except ImportError:
    IDLH = TWA = None


def estimate_pure_coolprop(fluid_name: str, T_C: float, P_barg: float) -> Dict:
    """
    Pure fluid properties via CoolProp.
    """
    if CP is None:
        raise RuntimeError("CoolProp not available in runtime environment")
    T_K = T_C + 273.15
    P_Pa = (P_barg + 1.01325) * 1e5
    try:
        rho = CP.PropsSI('D', 'T', T_K, 'P', P_Pa, fluid_name)
        Cp = CP.PropsSI('C', 'T', T_K, 'P', P_Pa, fluid_name) / 1000.0  # kJ/kg-K
        mu = CP.PropsSI('V', 'T', T_K, 'P', P_Pa, fluid_name)
        lam = CP.PropsSI('L', 'T', T_K, 'P', P_Pa, fluid_name)
        h = CP.PropsSI('H', 'T', T_K, 'P', P_Pa, fluid_name) / 1000.0  # kJ/kg
        MW_val = CP.PropsSI('M', fluid_name) * 1000  # g/mol
        T_bub = CP.PropsSI('T', 'P', P_Pa, 'Q', 0, fluid_name) - 273.15
        vle_sensitive = abs(T_C - T_bub) < 15
        return {
            "density_kg_m3": rho,
            "specific_heat_kJ_kgK": Cp,
            "viscosity_Pa_s": mu,
            "thermal_conductivity_W_mK": lam,
            "enthalpy_kJ_kg": h,
            "molecular_weight_g_mol": MW_val,
            "bubble_point_C": T_bub,
            "vle_sensitive": vle_sensitive,
            "method": "CoolProp-pure",
        }
    except Exception as e:
        return {"error": f"CoolProp pure property failed: {e}"}


def estimate_binary_heos(
    components: List[str],
    mass_fractions: List[float],
    T_C: float,
    P_barg: float,
    MW_list: Optional[List[float]] = None,
) -> Dict:
    """
    Binary mixture properties via CoolProp HEOS.
    """
    if AbstractState is None:
        raise RuntimeError("CoolProp AbstractState not available")
    if len(components) != 2:
        raise ValueError("HEOS only supports exactly 2 components")
    T_K = T_C + 273.15
    P_Pa = (P_barg + 1.01325) * 1e5
    if MW_list is None:
        MW_list = [CP.PropsSI('M', c) * 1000 for c in components]
    # mass -> mole
    n = [w / MW for w, MW in zip(mass_fractions, MW_list)]
    tot = sum(n)
    zs = [ni / tot for ni in n]
    try:
        AS = AbstractState('HEOS', '&'.join(components))
        AS.set_mole_fractions(zs)
        AS.update(CP.PT_INPUTS, P_Pa, T_K)
        rho = AS.rhomass()
        Cp = AS.cpmass() / 1000.0
        mu = AS.viscosity()
        lam = AS.conductivity()
        h = AS.hmass() / 1000.0
        MW_mix = sum(z * MW for z, MW in zip(zs, MW_list))
        T_bub = CP.PropsSI('T', 'P', P_Pa, 'Q', 0, components[0]) - 273.15
        vle_sensitive = abs(T_C - T_bub) < 15
        return {
            "density_kg_m3": rho,
            "specific_heat_kJ_kgK": Cp,
            "viscosity_Pa_s": mu,
            "thermal_conductivity_W_mK": lam,
            "enthalpy_kJ_kg": h,
            "molecular_weight_g_mol": MW_mix,
            "bubble_point_C": T_bub,
            "vle_sensitive": vle_sensitive,
            "method": "CoolProp-HEOS",
        }
    except Exception as e:
        return {"error": f"CoolProp HEOS failed: {e}"}


def estimate_multicomponent_flashvl(
    chemicals: List[str],
    mass_fractions: List[float],
    T_C: float,
    P_barg: float,
) -> Dict:
    """
    Multicomponent (3+) VLE via thermo FlashVL.
    """
    if FlashVL is None:
        raise RuntimeError("thermo FlashVL not available")
    T_K = T_C + 273.15
    P_Pa = (P_barg + 1.01325) * 1e5
    try:
        constants, correlations = ChemicalConstantsPackage.from_IDs(chemicals)
        MWs = constants.MWs
        n = [w / MW for w, MW in zip(mass_fractions, MWs)]
        tot = sum(n)
        zs = [ni / tot for ni in n]
        eos_kwargs = dict(Tcs=constants.Tcs, Pcs=constants.Pcs, omegas=constants.omegas)
        liquid = CEOSLiquid(PRMIX, HeatCapacityGases=correlations.HeatCapacityGases, eos_kwargs=eos_kwargs)
        gas = CEOSGas(PRMIX, HeatCapacityGases=correlations.HeatCapacityGases, eos_kwargs=eos_kwargs)
        flasher = FlashVL(constants, correlations, liquid=liquid, gas=gas)
        res = flasher.flash(T=T_K, P=P_Pa, zs=zs)
        rho = res.rho_mass()
        Cp = res.Cp_mass() / 1000.0
        h = res.H_mass() / 1000.0
        VF = res.VF
        MW_mix = sum(z * MW for z, MW in zip(zs, MWs))
        vle_sensitive = (0 < VF < 1) or abs(VF) < 0.01
        return {
            "density_kg_m3": rho,
            "specific_heat_kJ_kgK": Cp,
            "viscosity_Pa_s": None,  # FlashVL doesn't provide μ
            "thermal_conductivity_W_mK": None,
            "enthalpy_kJ_kg": h,
            "molecular_weight_g_mol": MW_mix,
            "vapor_fraction": VF,
            "vle_sensitive": vle_sensitive,
            "method": "thermo-FlashVL",
        }
    except Exception as e:
        return {"error": f"thermo FlashVL failed: {e}"}


def estimate_thermo_mixture(
    chemicals: List[str],
    mass_fractions: List[float],
    T_C: float,
    P_barg: float,
) -> Dict:
    """
    Quick estimate via thermo Mixture.
    """
    if Mixture is None:
        raise RuntimeError("thermo Mixture not available")
    T_K = T_C + 273.15
    P_Pa = (P_barg + 1.01325) * 1e5
    try:
        m = Mixture(chemicals, ws=mass_fractions, T=T_K, P=P_Pa)
        return {
            "density_kg_m3": m.rho,
            "specific_heat_kJ_kgK": m.Cp / 1000.0,
            "viscosity_Pa_s": m.mu,
            "thermal_conductivity_W_mK": m.k,
            "enthalpy_kJ_kg": None,  # Mixture doesn't provide h
            "molecular_weight_g_mol": m.MW,
            "vapor_fraction": m.VF,
            "phase": m.phase,
            "vle_sensitive": m.VF is not None and (0 < m.VF < 1),
            "method": "thermo-Mixture",
        }
    except Exception as e:
        return {"error": f"thermo Mixture failed: {e}"}


def mixing_rule_fallback(
    components: List[str],
    mass_fractions: List[float],
    T_C: float,
    P_barg: float,
    pure_data: List[Dict],  # each dict must have rho, Cp, mu, lam, MW
) -> Dict:
    """
    Last-resort mixing rules when libraries fail.
    pure_data: list of dicts with keys:
        density_kg_m3, specific_heat_kJ_kgK, viscosity_Pa_s,
        thermal_conductivity_W_mK, molecular_weight_g_mol
    """
    import math
    # MW mole-weighted
    MWs = [d["molecular_weight_g_mol"] for d in pure_data]
    n = [w / MW for w, MW in zip(mass_fractions, MWs)]
    tot = sum(n)
    zs = [ni / tot for ni in n]
    MW_mix = sum(z * MW for z, MW in zip(zs, MWs))
    # Cp mass-weighted
    Cp_mix = sum(w * d["specific_heat_kJ_kgK"] for w, d in zip(mass_fractions, pure_data))
    # Density volume-additive
    rho_mix = 1.0 / sum(w / d["density_kg_m3"] for w, d in zip(mass_fractions, pure_data))
    # Viscosity Gambill log-mixing
    mu_mix = math.exp(sum(w * math.log(d["viscosity_Pa_s"]) for w, d in zip(mass_fractions, pure_data)))
    # Thermal conductivity volume-fraction weighted
    vol_frac = [(w / d["density_kg_m3"]) / sum(wj / dj["density_kg_m3"] for wj, dj in zip(mass_fractions, pure_data))
                for w, d in zip(mass_fractions, pure_data)]
    lam_mix = sum(phi * d["thermal_conductivity_W_mK"] for phi, d in zip(vol_frac, pure_data))
    return {
        "density_kg_m3": rho_mix,
        "specific_heat_kJ_kgK": Cp_mix,
        "viscosity_Pa_s": mu_mix,
        "thermal_conductivity_W_mK": lam_mix,
        "molecular_weight_g_mol": MW_mix,
        "method": "mixing-rule",
    }


def decision_tree(
    components: List[str],
    mass_fractions: List[float],
    T_C: float,
    P_barg: float,
    fallback_to_mixing: bool = False,
) -> Dict:
    """
    Follow the decision tree:
    - 1 component → CoolProp pure
    - 2 components, both in CoolProp → HEOS
    - 3+ components → thermo FlashVL
    - fallback → thermo Mixture → mixing rules
    """
    # TODO: check component availability in CoolProp
    n = len(components)
    if n == 1:
        return estimate_pure_coolprop(components[0], T_C, P_barg)
    elif n == 2:
        # try HEOS first
        result = estimate_binary_heos(components, mass_fractions, T_C, P_barg)
        if "error" not in result:
            return result
        # fallback to Mixture
        result = estimate_thermo_mixture(components, mass_fractions, T_C, P_barg)
        if "error" not in result:
            return result
    else:  # 3+
        result = estimate_multicomponent_flashvl(components, mass_fractions, T_C, P_barg)
        if "error" not in result:
            return result
        result = estimate_thermo_mixture(components, mass_fractions, T_C, P_barg)
        if "error" not in result:
            return result
    # final fallback
    if fallback_to_mixing:
        # need pure data for mixing rules – here we'd need to fetch them
        # For now return error
        return {"error": "All estimation methods failed; mixing‑rule fallback requires pure data"}
    return {"error": "All estimation methods failed"}


if __name__ == "__main__":
    # Quick test if run directly
    test = decision_tree(["Ethanol", "Water"], [0.95, 0.05], 65.0, 6.0)
    print(json.dumps(test, indent=2))
