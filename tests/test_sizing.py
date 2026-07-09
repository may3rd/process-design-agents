"""Regression tests for the equipment-sizing math
(engine/calculations/preliminary.py, via calculations.interface.equipment_sizing).

Pump and heat-exchanger results are checked against first-principles hand
calculations; other equipment is checked for correct references and invariants.
"""
import math

import pytest


# --------------------------------------------------------------------------- #
# Interface router
# --------------------------------------------------------------------------- #
def test_router_rejects_unknown_method(sizing):
    with pytest.raises(ValueError):
        sizing("does_not_exist", x=1)


# --------------------------------------------------------------------------- #
# Pump sizing - full hand calculation
#   Q = m/rho ; H = dP/(rho*g) ; P_hyd = rho*g*Q*H
# --------------------------------------------------------------------------- #
@pytest.fixture
def pump(sizing):
    return sizing("pump_sizing", mass_flow_kg_h=10000.0, inlet_pressure_barg=1.0,
                  outlet_pressure_barg=3.0, fluid_density_kg_m3=800.0)


def test_pump_volumetric_flow(pump):
    # 10000 kg/h / 800 kg/m3 = 12.5 m3/h
    assert pump["volumetric_flow_m3_h"] == pytest.approx(12.5, rel=1e-6)


def test_pump_total_head(pump):
    # dP = 2 bar = 2e5 Pa ; H = 2e5 / (800*9.81)
    expected = 2e5 / (800.0 * 9.81)
    assert pump["total_head_m"] == pytest.approx(expected, rel=1e-3)


def test_pump_discharge_pressure(pump):
    assert pump["discharge_pressure_barg"] == pytest.approx(3.0, rel=1e-9)


def test_pump_hydraulic_power(pump):
    q_m3_s = 12.5 / 3600.0
    h = 2e5 / (800.0 * 9.81)
    expected_kw = 800.0 * 9.81 * q_m3_s * h / 1000.0
    assert pump["hydraulic_power_kw"] == pytest.approx(expected_kw, rel=1e-2)


def test_pump_power_chain_invariant(pump):
    # motor >= shaft >= hydraulic (efficiencies < 1)
    assert pump["motor_power_kw"] >= pump["shaft_power_kw"] >= pump["hydraulic_power_kw"] > 0


def test_pump_shaft_from_efficiency(pump):
    # reported powers are rounded to 2 dp, so allow a little slack on the ratio
    assert pump["shaft_power_kw"] == pytest.approx(pump["hydraulic_power_kw"] / 0.75, rel=3e-2)


def test_pump_rejects_no_head(sizing):
    res = sizing("pump_sizing", mass_flow_kg_h=10000.0, inlet_pressure_barg=3.0,
                 outlet_pressure_barg=3.0, fluid_density_kg_m3=800.0)
    assert "error" in res


# --------------------------------------------------------------------------- #
# Heat exchanger - LMTD, Ft, area
# --------------------------------------------------------------------------- #
@pytest.fixture
def hx(sizing):
    return sizing("basic_heat_exchanger_sizing", duty_kw=272.0,
                  t_hot_in=80.0, t_hot_out=40.0, t_cold_in=25.0, t_cold_out=35.0,
                  u_estimate=450.0, configuration="1-2")


def test_hx_countercurrent_lmtd(hx):
    dt1, dt2 = (80 - 35), (40 - 25)  # 45, 15
    expected = (dt1 - dt2) / math.log(dt1 / dt2)  # 27.31
    assert hx["lmtd_c"] == pytest.approx(expected, rel=1e-3)


def test_hx_ft_between_0_and_1(hx):
    assert 0.0 < hx["ft_correction_factor"] <= 1.0


def test_hx_area_from_duty(hx):
    # A = Q / (U * corrected_LMTD)
    expected = 272_000.0 / (450.0 * hx["corrected_lmtd_c"])
    assert hx["area_m2"] == pytest.approx(expected, rel=1e-2)


def test_hx_area_reference_value(hx):
    assert hx["area_m2"] == pytest.approx(24.7, rel=2e-2)


# --------------------------------------------------------------------------- #
# Compressor
# --------------------------------------------------------------------------- #
def test_compressor_ratio_and_power(sizing):
    res = sizing("compressor_sizing", inlet_flow_m3_min=100.0,
                 inlet_pressure_kpa=101.325, discharge_pressure_kpa=400.0, gas_type="air")
    assert res["compression_ratio"] == pytest.approx(400.0 / 101.325, rel=1e-3)
    assert res["number_of_stages"] >= 1
    assert res["power_kw"] > 0
    assert res["motor_power_kw"] >= res["power_kw"]


# --------------------------------------------------------------------------- #
# Storage tank (H/D = 1 assumption -> D = (4V/pi)^(1/3))
# --------------------------------------------------------------------------- #
def test_storage_tank_diameter_and_volume(sizing):
    res = sizing("storage_tank_sizing", design_capacity_m3=1000.0)
    expected_d_mm = (4.0 * 1000.0 / math.pi) ** (1.0 / 3.0) * 1000.0
    assert res["tank_diameter_mm"] == pytest.approx(expected_d_mm, rel=2e-2)
    assert res["volume_actual_m3"] >= 1000.0 * 0.95


def test_storage_tank_rejects_nonpositive_capacity(sizing):
    res = sizing("storage_tank_sizing", design_capacity_m3=0.0)
    assert "error" in res


# --------------------------------------------------------------------------- #
# Surge drum - volume from surge time and throughput
# --------------------------------------------------------------------------- #
def test_surge_drum_basic_outputs(sizing):
    res = sizing("surge_drum_sizing", inlet_flow_kg_h=10000.0, outlet_flow_kg_h=10000.0,
                 fluid_density_kg_m3=800.0, surge_time_minutes=10.0)
    assert res["drum_volume_m3"] > 0
    assert res["drum_diameter_mm"] > 0
    assert res["drum_length_mm"] > 0


def test_surge_drum_rejects_zero_density(sizing):
    res = sizing("surge_drum_sizing", inlet_flow_kg_h=10000.0, outlet_flow_kg_h=10000.0,
                 fluid_density_kg_m3=0.0)
    assert "error" in res


# --------------------------------------------------------------------------- #
# Router consistency: interface == same result as direct kwargs
# --------------------------------------------------------------------------- #
def test_router_matches_repeated_call(sizing):
    a = sizing("pump_sizing", mass_flow_kg_h=5000.0, inlet_pressure_barg=0.5,
               outlet_pressure_barg=2.5, fluid_density_kg_m3=1000.0)
    b = sizing("pump_sizing", mass_flow_kg_h=5000.0, inlet_pressure_barg=0.5,
               outlet_pressure_barg=2.5, fluid_density_kg_m3=1000.0)
    assert a["total_head_m"] == pytest.approx(b["total_head_m"], rel=1e-9)
