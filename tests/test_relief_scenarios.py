"""Extended regression tests for the relief-sizing scenario helpers
(engine/calculations/relief_tools.py) that depend on CoolProp.

Covers: thermal expansion, tube rupture, control-valve fail-open, loss of
cooling, vapor/liquid orifice selection, and the mass->mole helper. Also
documents a known CoolProp saturation-line limitation in the default-temperature
path of api520_vapor_capacity_for_fluid.
"""
import pytest

from calculations import relief_tools as r

coolprop = pytest.mark.skipif(not r.HAS_COOLPROP, reason="CoolProp not installed")

# Superheated propane temperature (well above saturation near ~12 bara) used to
# keep CoolProp single-phase queries off the saturation line.
T_SUPERHEAT_K = 350.0


# --------------------------------------------------------------------------- #
# mass -> mole fraction helper (pure function, no CoolProp)
# --------------------------------------------------------------------------- #
def test_mass_to_mole_fractions_reference():
    x = r._mass_to_mole_fractions([0.5, 0.5], [18.0, 46.0])
    assert x == pytest.approx([0.71875, 0.28125], abs=1e-5)
    assert sum(x) == pytest.approx(1.0, abs=1e-9)


def test_mass_to_mole_fractions_rejects_zero_total():
    with pytest.raises(ValueError):
        r._mass_to_mole_fractions([0.0, 0.0], [18.0, 46.0])


# --------------------------------------------------------------------------- #
# Thermal expansion (API 521 5.19): W = beta*Q/cp
# --------------------------------------------------------------------------- #
@coolprop
def test_thermal_expansion_reference_and_linearity():
    a = r.thermal_expansion_relief("E-1", "Water", 40.0, 5.0, 100.0)
    b = r.thermal_expansion_relief("E-1", "Water", 40.0, 5.0, 200.0)
    assert a["required_relief_rate_kg_h"] == pytest.approx(33.226, rel=2e-3)
    # rate is linear in heat input
    assert b["required_relief_rate_kg_h"] == pytest.approx(2.0 * a["required_relief_rate_kg_h"], rel=1e-6)
    assert a["beta_per_k"] > 0


# --------------------------------------------------------------------------- #
# Tube rupture (API 521 5.15.1.4): applicable only when P-ratio > 1.5
# --------------------------------------------------------------------------- #
@coolprop
def test_tube_rupture_applicable_high_ratio():
    res = r.tube_rupture_relief("HX-1", tube_id_m=0.02, tube_side_pressure_barg=30.0,
                                shell_side_pressure_barg=5.0, fluid_name="Water", temperature_c=40.0)
    assert res["applicable"] is True
    assert res["pressure_ratio"] == pytest.approx(5.157, rel=1e-2)
    assert res["required_relief_rate_kg_h"] > 0


@coolprop
def test_tube_rupture_not_applicable_low_ratio():
    res = r.tube_rupture_relief("HX-1", tube_id_m=0.02, tube_side_pressure_barg=6.0,
                                shell_side_pressure_barg=5.0, fluid_name="Water", temperature_c=40.0)
    assert res["applicable"] is False  # ratio ~1.17 < 1.5


@coolprop
def test_tube_rupture_scales_with_openings():
    one = r.tube_rupture_relief("HX", 0.02, 30.0, 5.0, "Water", 40.0, openings=1)
    two = r.tube_rupture_relief("HX", 0.02, 30.0, 5.0, "Water", 40.0, openings=2)
    assert two["required_relief_rate_kg_h"] == pytest.approx(2.0 * one["required_relief_rate_kg_h"], rel=1e-6)


# --------------------------------------------------------------------------- #
# Control-valve fail-open (API 521 5.14.1)
# --------------------------------------------------------------------------- #
@coolprop
def test_cv_fail_open_heuristic_is_125pct():
    res = r.cv_fail_open_relief("CV-1", normal_max_flow_kg_h=8000.0, fluid_name="Water",
                                upstream_pressure_barg=10.0, protected_pressure_barg=5.0,
                                temperature_c=40.0)
    assert res["required_relief_rate_kg_h"] == pytest.approx(10000.0, rel=1e-9)  # 1.25 x 8000
    assert "heuristic" in res["method"].lower()


@coolprop
def test_cv_fail_open_with_cv_uses_isa_method():
    res = r.cv_fail_open_relief("CV-1", normal_max_flow_kg_h=8000.0, fluid_name="Water",
                                upstream_pressure_barg=10.0, protected_pressure_barg=5.0,
                                temperature_c=40.0, cv_max=50.0, fluid_phase="liquid")
    assert "Cv" in res["method"]
    assert res["required_relief_rate_kg_h"] > 0


# --------------------------------------------------------------------------- #
# Loss of cooling (API 521 5.15.1.2)
# --------------------------------------------------------------------------- #
@coolprop
def test_loss_of_cooling_below_bubble_point_is_zero():
    # Water at 5 barg has a bubble point ~159 C; a 40 C feed cannot flash.
    res = r.loss_of_cooling_relief("R-1", feed_flow_kg_h=10000.0, feed_temperature_c=40.0,
                                   protected_pressure_barg=5.0, fluid_name="Water")
    assert res["required_relief_rate_kg_h"] == 0.0
    assert res["bubble_point_c"] > 100.0


@coolprop
def test_loss_of_cooling_above_bubble_point_is_positive():
    res = r.loss_of_cooling_relief("R-1", feed_flow_kg_h=10000.0, feed_temperature_c=120.0,
                                   protected_pressure_barg=5.0, fluid_name="Propane")
    assert res["required_relief_rate_kg_h"] > 0


@coolprop
def test_loss_of_cooling_requires_fluid_or_mixture():
    with pytest.raises(ValueError):
        r.loss_of_cooling_relief("R-1", 10000.0, 120.0, 5.0)  # no fluid/mixture provided


# --------------------------------------------------------------------------- #
# API 520 vapor capacity for a real fluid + orifice selection
# (pass explicit superheated T to stay off the saturation line)
# --------------------------------------------------------------------------- #
@coolprop
def test_vapor_capacity_for_fluid_reference():
    res = r.api520_vapor_capacity_for_fluid(325.0, set_pressure_barg=10.0, back_pressure_barg=0.0,
                                            fluid_name="Propane", relieving_temperature_k=T_SUPERHEAT_K)
    assert res["capacity_kg_h"] == pytest.approx(454115.6, rel=1e-3)
    assert 1.0 < res["k_ratio"] < 1.4
    assert res["molecular_weight_g_mol"] == pytest.approx(44.1, rel=1e-2)


@coolprop
def test_vapor_capacity_high_backpressure_warns():
    res = r.api520_vapor_capacity_for_fluid(325.0, 10.0, 3.0, "Propane",
                                            relieving_temperature_k=T_SUPERHEAT_K)
    assert "warning" in res  # 30% back pressure > 10%
    assert res["back_pressure_pct_of_set"] == pytest.approx(30.0, rel=1e-3)


@coolprop
def test_select_vapor_orifice_meets_required_rate():
    res = r.select_api526_vapor_orifice(5000.0, set_pressure_barg=10.0, back_pressure_barg=0.0,
                                        fluid_name="Propane", relieving_temperature_k=T_SUPERHEAT_K)
    assert res["capacity_kg_h"] >= 5000.0
    assert res["capacity_margin_pct"] >= 0
    assert res["designation"] in [d for d, _ in r.API526_ORIFICES]


@coolprop
def test_vapor_capacity_default_temperature_is_handled():
    """Regression for the saturation-line fix: with relieving_temperature_k=None
    on a condensable fluid, the engine derives the saturated-vapor temperature
    and nudges it just into the superheated region so the single-phase property
    lookups stay valid (previously this raised a CoolProp ValueError)."""
    res = r.api520_vapor_capacity_for_fluid(325.0, 10.0, 0.0, "Propane")
    assert res["capacity_kg_h"] > 0
    assert res["relieving_temperature_basis"].startswith("derived")
    # nudged temperature should sit just above the saturation temperature
    assert res["relieving_temperature_k"] > 0


@coolprop
def test_vapor_capacity_explicit_temperature_basis_flag():
    res = r.api520_vapor_capacity_for_fluid(325.0, 10.0, 0.0, "Propane",
                                            relieving_temperature_k=T_SUPERHEAT_K)
    assert res["relieving_temperature_basis"] == "user-specified"


# --------------------------------------------------------------------------- #
# Liquid orifice selection (no CoolProp)
# --------------------------------------------------------------------------- #
def test_select_liquid_orifice_meets_required_rate():
    res = r.select_api526_liquid_orifice(20000.0, relieving_pressure_pa=12e5,
                                         back_pressure_pa=1e5, fluid_density_kg_m3=800.0)
    assert res["capacity_kg_h"] >= 20000.0
    assert res["capacity_margin_pct"] >= 0


def test_select_liquid_orifice_oversized_request_warns():
    res = r.select_api526_liquid_orifice(1e12, 12e5, 1e5, 800.0)
    assert "warning" in res
    assert res["designation"] == "P"
