from __future__ import annotations

PHASE_ORDER = [
    "00_requirements",
    "01_concept",
    "02_components",
    "03_design_basis",
    "04_flowsheet",
    "05_equipment_catalog",
    "06_stream_properties",
    "07_sizing",
    "08_relief",
    "08_safety_review",
    "09_cost",
    "final",
]

# Timeout in seconds for each phase (used in sessions_spawn calls)
PHASE_TIMEOUT = {
    "00_requirements": 300,
    "01_concept": 600,
    "02_components": 300,
    "03_design_basis": 300,
    "04_flowsheet": 600,
    "05_equipment_catalog": 300,
    "06_stream_properties": 600,
    "07_sizing": 900,
    "08_relief": 600,
    "08_safety_review": 600,
    "09_cost": 300,
    "final": 300,
}

PHASE_AGENT = {
    "00_requirements": "requirements-specialist",
    "01_concept": "concept-researcher",
    "02_components": "component-list-researcher",
    "03_design_basis": "design-basis-analyst",
    "04_flowsheet": "flowsheet-designer",
    "05_equipment_catalog": "equipment-catalog",
    "06_stream_properties": "stream-property-estimator",
    "07_sizing": "equipment-sizing-specialist",
    "08_relief": "relief-sizing-specialist",
    "08_safety_review": "safety-risk-analyst",
    "09_cost": "cost-estimator",
    "final": "report-writer",
}

PHASE_REQUIRED_FILES = {
    "01_concept": ["00_requirements/requirements.json"],
    "02_components": ["01_concept/concept_research.json", "01_concept/concept_approval.md"],
    "03_design_basis": ["02_components/component_list.json"],
    "04_flowsheet": ["03_design_basis/design_basis_key.json"],
    "05_equipment_catalog": ["04_flowsheet/flowsheet_streams.json"],
    "06_stream_properties": ["05_equipment_catalog/equipment_catalog.json"],
    "07_sizing": ["06_stream_properties/stream_properties.json"],
    "08_relief": ["07_sizing/sizing_results.json"],
    "08_safety_review": ["08_safety/relief_sizing.json", "08_safety/relief_sizing.md"],
    "09_cost": ["07_sizing/sizing_results.json", "08_safety/relief_sizing.json"],
    "final": ["08_safety/safety_review.json", "09_cost/cost_estimate.json"],
}

GATE_RESUME_PHASE = {
    "gate1": "02_components",
    "gate2": "final",
}

DOWNSTREAM_GATE1_PHASES = {
    "02_components",
    "03_design_basis",
    "04_flowsheet",
    "05_equipment_catalog",
    "06_stream_properties",
    "07_sizing",
    "08_relief",
    "08_safety_review",
    "09_cost",
    "final",
}


def phase_agent(phase: str) -> str:
    return PHASE_AGENT[phase]


def gate_resume_phase(gate: str) -> str:
    return GATE_RESUME_PHASE[gate]


def gate_resume_agent(gate: str) -> str:
    return phase_agent(gate_resume_phase(gate))


def phase_index(phase: str) -> int:
    return PHASE_ORDER.index(phase)


def phase_before(a: str, b: str) -> bool:
    return phase_index(a) < phase_index(b)
