"""Regression tests for the relief-sizing math (engine/calculations/relief_tools.py).

Covers: relieving pressure, API 526 orifice selection, API 520 vapor capacity,
liquid orifice flow, fire case (API 521 Eq. 5), and scenario helpers.
Numeric references were pinned from the implementation; they guard against
silent drift in the equations or constants.
"""
import math

import pytest

from calculations import relief_tools as r

coolprop = pytest.mark.skipif(not r.HAS_COOLPROP, reason="CoolProp not installed")


# --------------------------------------------------------------------------- #
# Relieving pressure (API: P1 = set * (1 + overpressure) + atm)
# --------------------------------------------------------------------------- #
def test_relieving_pressure_bara_default_10pct():
    # 10 barg set, 10% overpressure -> 10*1.1 + 1.01325 atm
    assert r.relieving_pressure_bara(10.0) == pytest.approx(12.01325, abs=1e-5)


def test_relieving_pressure_pa_matches_bara():
    assert r.relieving_pressure_pa(10.0) == pytest.approx(
        r.relieving_pressure_bara(10.0) * 1e5, rel=1e-9
    )


def test_relieving_pressure_overpressure_fraction_effect():
    p10 = r.relieving_pressure_bara(20.0, 0.10)
    p21 = r.relieving_pressure_bara(20.0, 0.21)
    assert p21 > p10


# --------------------------------------------------------------------------- #
# API 526 orifice selection by area
# --------------------------------------------------------------------------- #
def test_orifice_selects_next_larger():
    # 200 mm2 is above F(198) -> must choose G(325)
    sel = r.select_api526_orifice_by_area(200.0)
    assert sel["designation"] == "G"
    assert sel["area_mm2"] == 325.0
    assert sel["capacity_margin_pct"] == pytest.approx((325.0 - 200.0) / 200.0 * 100.0, abs=1e-2)


def test_orifice_exact_boundary_picks_that_orifice():
    # exactly 198 -> F (area >= required)
    sel = r.select_api526_orifice_by_area(198.0)
    assert sel["designation"] == "F"


def test_orifice_small_request_picks_smallest_sufficient():
    sel = r.select_api526_orifice_by_area(100.0)
    assert sel["designation"] == "E"  # D=71 < 100 <= E=126


def test_orifice_nonpositive_defaults_to_smallest():
    sel = r.select_api526_orifice_by_area(0.0)
    assert sel["designation"] == "D"


def test_orifice_oversized_returns_largest_with_warning():
    sel = r.select_api526_orifice_by_area(99_999.0)
    assert sel["designation"] == "P"
    assert "warning" in sel


def test_orifice_margin_is_positive_when_oversized():
    sel = r.select_api526_orifice_by_area(300.0)  # -> G(325)
    assert sel["capacity_margin_pct"] > 0


# --------------------------------------------------------------------------- #
# API 520 vapor capacity
# --------------------------------------------------------------------------- #
def test_vapor_capacity_reference_value():
    cap = r.api520_vapor_capacity(
        orifice_area_mm2=325.0, relieving_pressure_bara=12.0,
        relieving_temperature_k=300.0, molecular_weight_g_mol=28.97, k_ratio=1.4,
    )
    assert cap == pytest.approx(420732.89, rel=1e-4)


def test_vapor_capacity_scales_linearly_with_area():
    base = r.api520_vapor_capacity(100.0, 12.0, 300.0, 28.97, 1.4)
    dbl = r.api520_vapor_capacity(200.0, 12.0, 300.0, 28.97, 1.4)
    assert dbl == pytest.approx(2.0 * base, rel=1e-9)


def test_vapor_capacity_scales_linearly_with_pressure():
    base = r.api520_vapor_capacity(325.0, 10.0, 300.0, 28.97, 1.4)
    hi = r.api520_vapor_capacity(325.0, 20.0, 300.0, 28.97, 1.4)
    assert hi == pytest.approx(2.0 * base, rel=1e-9)


@pytest.mark.parametrize("bad", [
    dict(relieving_temperature_k=0.0),
    dict(molecular_weight_g_mol=0.0),
    dict(k_ratio=1.0),  # k must be > 1
])
def test_vapor_capacity_rejects_unphysical_inputs(bad):
    args = dict(orifice_area_mm2=325.0, relieving_pressure_bara=12.0,
                relieving_temperature_k=300.0, molecular_weight_g_mol=28.97, k_ratio=1.4)
    args.update(bad)
    with pytest.raises(ValueError):
        r.api520_vapor_capacity(**args)


# --------------------------------------------------------------------------- #
# Liquid relief (incompressible orifice flow)
# --------------------------------------------------------------------------- #
def test_liquid_relief_capacity_reference_value():
    cap = r.liquid_relief_capacity(
        orifice_area_mm2=325.0, relieving_pressure_pa=12e5,
        back_pressure_pa=1e5, fluid_density_kg_m3=800.0,
    )
    assert cap == pytest.approx(30432.2, rel=1e-3)


def test_liquid_relief_matches_closed_form():
    A = 325e-6  # m2
    dP = 11e5
    expected = 0.62 * A * math.sqrt(2.0 * 800.0 * dP) * 3600.0
    cap = r.liquid_relief_capacity(325.0, 12e5, 1e5, 800.0)
    assert cap == pytest.approx(expected, rel=1e-9)


def test_liquid_relief_zero_when_no_driving_dp():
    assert r.liquid_relief_capacity(325.0, 1e5, 5e5, 800.0) == 0.0


def test_liquid_relief_rejects_nonpositive_density():
    with pytest.raises(ValueError):
        r.liquid_relief_capacity(325.0, 12e5, 1e5, 0.0)


# --------------------------------------------------------------------------- #
# Blocked outlet (relief == max credible inlet flow)
# --------------------------------------------------------------------------- #
def test_blocked_outlet_equals_inlet_flow():
    res = r.blocked_outlet_relief("P-101", 12345.0)
    assert res["required_relief_rate_kg_h"] == pytest.approx(12345.0)
    assert "API 521" in res["scenario"]


# --------------------------------------------------------------------------- #
# Fire case (API 521 Eq. 5) - geometry/duty are CoolProp-independent
# --------------------------------------------------------------------------- #
@coolprop
def test_fire_case_wetted_area_geometry():
    res = r.fire_case_relief("V-101", vessel_diameter_m=2.0, vessel_length_m=4.0,
                             set_pressure_barg=10.0, fluid_name="Propane")
    # shell = pi*D*min(L,7.6) + 2 heads = pi*2*4 + 2*pi*1^2
    expected_m2 = math.pi * 2.0 * 4.0 + 2.0 * math.pi * 1.0 ** 2
    assert res["wetted_area_m2"] == pytest.approx(expected_m2, rel=1e-4)
    assert res["wetted_area_ft2"] == pytest.approx(expected_m2 * 10.7639, rel=1e-4)


@coolprop
def test_fire_case_duty_reference_and_env_factor_linear():
    full = r.fire_case_relief("V-101", 2.0, 4.0, 10.0, "Propane", env_factor=1.0)
    half = r.fire_case_relief("V-101", 2.0, 4.0, 10.0, "Propane", env_factor=0.5)
    assert full["fire_duty_kw"] == pytest.approx(729.575, rel=1e-3)
    assert half["fire_duty_kw"] == pytest.approx(0.5 * full["fire_duty_kw"], rel=1e-6)


@coolprop
def test_fire_case_required_rate_positive():
    res = r.fire_case_relief("V-101", 2.0, 4.0, 10.0, "Propane")
    assert res["required_relief_rate_kg_h"] > 0
    assert res["latent_heat_kj_kg"] > 0


@coolprop
def test_fire_case_wetted_height_capped_at_7_6m():
    # tall vessel: wetted height should cap at 7.6 m, so areas equal for L=8 and L=20
    a = r.fire_case_relief("V", 2.0, 8.0, 10.0, "Propane")["wetted_area_m2"]
    b = r.fire_case_relief("V", 2.0, 20.0, 10.0, "Propane")["wetted_area_m2"]
    assert a == pytest.approx(b, rel=1e-9)


# --------------------------------------------------------------------------- #
# Governing-scenario selection logic (largest required rate governs)
# --------------------------------------------------------------------------- #
def test_governing_scenario_is_max_required_rate():
    scenarios = [
        r.blocked_outlet_relief("V", 5000.0),
        r.blocked_outlet_relief("V", 18000.0),
        r.blocked_outlet_relief("V", 900.0),
    ]
    governing = max(scenarios, key=lambda s: s["required_relief_rate_kg_h"])
    assert governing["required_relief_rate_kg_h"] == pytest.approx(18000.0)
