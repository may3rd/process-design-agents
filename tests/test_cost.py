"""Regression tests for the cost-estimation math
(engine/calculations/cost_estimation.py).

Covers individual purchase-cost correlations, full project roll-up (phase
contingency + THB conversion), and annual OpEx build-up. Reference values are
pinned from the implementation to guard against correlation/constant drift.
"""
import pytest

from calculations import cost_estimation as c


# --------------------------------------------------------------------------- #
# Pump purchase cost: C = 8000*(Q/50)^0.4*(H/30)^0.3 ; motor = 500*kW^0.8
# --------------------------------------------------------------------------- #
def test_cost_pump_reference_point():
    res = c.cost_pump(flow_m3_h=50.0, head_m=30.0, power_kw=10.0)
    assert res["pump_cost_usd"] == pytest.approx(8000.0, abs=1.0)        # base at reference Q,H
    assert res["motor_cost_usd"] == pytest.approx(3155.0, abs=1.0)       # 500 * 10^0.8
    assert res["purchase_cost_usd"] == pytest.approx(11155.0, abs=2.0)


def test_cost_pump_positive_displacement_premium():
    cen = c.cost_pump(50.0, 30.0, 10.0, pump_type="centrifugal")
    pd = c.cost_pump(50.0, 30.0, 10.0, pump_type="positive_displacement")
    assert pd["pump_cost_usd"] > cen["pump_cost_usd"]  # 1.5x base


def test_cost_pump_material_factor_scales_base():
    base = c.cost_pump(50.0, 30.0, 10.0, material_factor=1.0)
    ss = c.cost_pump(50.0, 30.0, 10.0, material_factor=2.0)
    # material factor scales pump body cost, not the motor
    assert ss["pump_cost_usd"] == pytest.approx(2.0 * base["pump_cost_usd"], rel=1e-6)
    assert ss["motor_cost_usd"] == pytest.approx(base["motor_cost_usd"], rel=1e-9)


# --------------------------------------------------------------------------- #
# Project cost roll-up
# --------------------------------------------------------------------------- #
@pytest.fixture
def equipment():
    return [
        {"equipment": "Pump (centrifugal)", "purchase_cost_usd": 10000.0},
        {"equipment": "Shell Tube HX", "purchase_cost_usd": 20000.0},
    ]


def test_project_cost_reference_value(equipment):
    res = c.estimate_project_cost(equipment, design_phase="feed")
    # pinned to current engine behavior
    assert res["total_capex_usd"] == pytest.approx(319725.0, abs=1.0)
    assert res["accuracy_range"] == "+/- 20%"


def test_project_cost_thb_uses_exchange_rate(equipment):
    res = c.estimate_project_cost(equipment, design_phase="feed")
    assert res["total_capex_thb"] == pytest.approx(res["total_capex_usd"] * 36.0, rel=1e-9)


def test_project_cost_contingency_grows_toward_conceptual(equipment):
    detailed = c.estimate_project_cost(equipment, design_phase="detailed")["total_capex_usd"]
    feed = c.estimate_project_cost(equipment, design_phase="feed")["total_capex_usd"]
    conceptual = c.estimate_project_cost(equipment, design_phase="conceptual")["total_capex_usd"]
    # higher uncertainty phase -> higher contingency -> higher CapEx
    assert conceptual > feed > detailed


def test_project_cost_without_indirect_is_lower(equipment):
    with_ind = c.estimate_project_cost(equipment, design_phase="feed", include_indirect=True)
    without = c.estimate_project_cost(equipment, design_phase="feed", include_indirect=False)
    assert "total_capex_usd" not in without          # only direct costs reported
    assert without["direct_costs"]["direct_total"] < with_ind["total_capex_usd"]


def test_project_cost_custom_exchange_rate(equipment):
    res = c.estimate_project_cost(equipment, design_phase="feed", exchange_rate=40.0)
    assert res["total_capex_thb"] == pytest.approx(res["total_capex_usd"] * 40.0, rel=1e-9)


# --------------------------------------------------------------------------- #
# Annual OpEx build-up
# --------------------------------------------------------------------------- #
def test_opex_electricity_and_fixed_costs():
    res = c.estimate_annual_opex(electricity_kw=100.0, operating_hours_per_year=8000.0,
                                 electricity_cost_per_kwh=0.11, total_capex_usd=1_000_000.0)
    assert res["variable_costs"]["electricity"] == pytest.approx(88000.0, abs=1.0)  # 100*8000*0.11
    assert res["fixed_costs"]["maintenance"] == pytest.approx(30000.0, abs=1.0)     # 3% capex
    assert res["fixed_costs"]["insurance"] == pytest.approx(10000.0, abs=1.0)       # 1% capex
    assert res["total_annual_opex_usd"] == pytest.approx(135500.0, abs=2.0)


def test_opex_total_is_sum_of_components():
    res = c.estimate_annual_opex(electricity_kw=50.0, total_capex_usd=500_000.0,
                                 cooling_water_m3_h=10.0, steam_kg_h=200.0)
    parts = sum(res["variable_costs"].values()) + sum(res["fixed_costs"].values())
    assert res["total_annual_opex_usd"] == pytest.approx(parts, abs=2.0)


def test_opex_thb_conversion():
    res = c.estimate_annual_opex(electricity_kw=10.0)
    assert res["total_annual_opex_thb"] == pytest.approx(res["total_annual_opex_usd"] * 36.0, rel=1e-6)


def test_opex_scales_with_operating_hours():
    low = c.estimate_annual_opex(electricity_kw=100.0, operating_hours_per_year=4000.0)
    high = c.estimate_annual_opex(electricity_kw=100.0, operating_hours_per_year=8000.0)
    assert high["variable_costs"]["electricity"] == pytest.approx(
        2.0 * low["variable_costs"]["electricity"], rel=1e-9)
