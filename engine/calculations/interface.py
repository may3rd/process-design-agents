from __future__ import annotations

from .preliminary import (
    prelim_absorption_column_sizing,
    prelim_air_cooler_sizing,
    prelim_basic_heat_exchanger_sizing,
    prelim_compressor_sizing,
    prelim_distillation_column_sizing,
    prelim_dryer_vessel_sizing,
    prelim_filter_vessel_sizing,
    prelim_knockout_drum_sizing,
    prelim_pump_sizing,
    prelim_reactor_vessel_sizing,
    prelim_separator_vessel_sizing,
    prelim_storage_tank_sizing,
    prelim_surge_drum_sizing,
)

SIZING_TOOL_METHODS = {
    "basic_heat_exchanger_sizing": prelim_basic_heat_exchanger_sizing,
    "air_cooler_sizing": prelim_air_cooler_sizing,
    "pump_sizing": prelim_pump_sizing,
    "compressor_sizing": prelim_compressor_sizing,
    "distillation_column_sizing": prelim_distillation_column_sizing,
    "absorption_column_sizing": prelim_absorption_column_sizing,
    "separator_vessel_sizing": prelim_separator_vessel_sizing,
    "storage_tank_sizing": prelim_storage_tank_sizing,
    "surge_drum_sizing": prelim_surge_drum_sizing,
    "reactor_vessel_sizing": prelim_reactor_vessel_sizing,
    "knockout_drum_sizing": prelim_knockout_drum_sizing,
    "filter_vessel_sizing": prelim_filter_vessel_sizing,
    "dryer_vessel_sizing": prelim_dryer_vessel_sizing,
}


def equipment_sizing(method: str, *args, **kwargs) -> str:
    """Simple local router for workspace-owned equipment sizing methods."""
    if method not in SIZING_TOOL_METHODS:
        supported = ", ".join(sorted(SIZING_TOOL_METHODS))
        raise ValueError(f"Method '{method}' not supported. Supported: {supported}")
    return SIZING_TOOL_METHODS[method](*args, **kwargs)
