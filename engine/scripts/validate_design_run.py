#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from workflow_state import PHASE_ORDER

try:
    from jsonschema import Draft202012Validator  # type: ignore
except Exception:
    Draft202012Validator = None

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas" / "process_design"

FILE_TO_SCHEMA = {
    "00_requirements/requirements.json": "requirements.schema.json",
    "01_concept/concept_research.json": "concept_research.schema.json",
    "02_components/component_list.json": "component_list.schema.json",
    "03_design_basis/design_basis_key.json": "design_basis_key.schema.json",
    "04_flowsheet/flowsheet_streams.json": "flowsheet_streams.schema.json",
    "05_equipment_catalog/equipment_catalog.json": "equipment_catalog.schema.json",
    "06_stream_properties/stream_properties.json": "stream_properties.schema.json",
    "07_sizing/sizing_results.json": "sizing_results.schema.json",
    "08_safety/safety_review.json": "safety_review.schema.json",
    "09_cost/cost_estimate.json": "cost_estimate.schema.json",
}

PHASE_FILE_SCOPE = {
    "00_requirements": ["00_requirements/requirements.json"],
    "01_concept": [
        "00_requirements/requirements.json",
        "01_concept/concept_research.json",
    ],
    "02_components": [
        "00_requirements/requirements.json",
        "01_concept/concept_research.json",
        "02_components/component_list.json",
    ],
    "03_design_basis": [
        "00_requirements/requirements.json",
        "01_concept/concept_research.json",
        "02_components/component_list.json",
        "03_design_basis/design_basis_key.json"
    ],
    "04_flowsheet": [
        "00_requirements/requirements.json",
        "01_concept/concept_research.json",
        "02_components/component_list.json",
        "03_design_basis/design_basis_key.json",
        "04_flowsheet/flowsheet_streams.json",
    ],
    "05_equipment_catalog": [
        "00_requirements/requirements.json",
        "01_concept/concept_research.json",
        "02_components/component_list.json",
        "03_design_basis/design_basis_key.json",
        "04_flowsheet/flowsheet_streams.json",
        "05_equipment_catalog/equipment_catalog.json",
    ],
    "06_stream_properties": [
        "00_requirements/requirements.json",
        "01_concept/concept_research.json",
        "02_components/component_list.json",
        "03_design_basis/design_basis_key.json",
        "04_flowsheet/flowsheet_streams.json",
        "05_equipment_catalog/equipment_catalog.json",
        "06_stream_properties/stream_properties.json",
    ],
    "07_sizing": [
        "00_requirements/requirements.json",
        "01_concept/concept_research.json",
        "02_components/component_list.json",
        "03_design_basis/design_basis_key.json",
        "04_flowsheet/flowsheet_streams.json",
        "05_equipment_catalog/equipment_catalog.json",
        "06_stream_properties/stream_properties.json",
        "07_sizing/sizing_results.json",
    ],
    "08_relief": [
        "00_requirements/requirements.json",
        "01_concept/concept_research.json",
        "02_components/component_list.json",
        "03_design_basis/design_basis_key.json",
        "04_flowsheet/flowsheet_streams.json",
        "05_equipment_catalog/equipment_catalog.json",
        "06_stream_properties/stream_properties.json",
        "07_sizing/sizing_results.json",
    ],
    "08_safety_review": [
        "00_requirements/requirements.json",
        "01_concept/concept_research.json",
        "02_components/component_list.json",
        "03_design_basis/design_basis_key.json",
        "04_flowsheet/flowsheet_streams.json",
        "05_equipment_catalog/equipment_catalog.json",
        "06_stream_properties/stream_properties.json",
        "07_sizing/sizing_results.json",
        "08_safety/safety_review.json",
    ],
    "09_cost": [
        "00_requirements/requirements.json",
        "01_concept/concept_research.json",
        "02_components/component_list.json",
        "03_design_basis/design_basis_key.json",
        "04_flowsheet/flowsheet_streams.json",
        "05_equipment_catalog/equipment_catalog.json",
        "06_stream_properties/stream_properties.json",
        "07_sizing/sizing_results.json",
        "08_safety/safety_review.json",
        "09_cost/cost_estimate.json",
    ],
    "final": list(FILE_TO_SCHEMA.keys()),
}


@dataclass
class ValidationMessage:
    level: str
    code: str
    message: str
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class ValidationResult:
    ok: bool = True
    messages: list[ValidationMessage] = field(default_factory=list)

    def add(self, level: str, code: str, message: str, **context: Any) -> None:
        self.messages.append(ValidationMessage(level, code, message, context))
        if level == "error":
            self.ok = False

    def merge(self, other: "ValidationResult") -> None:
        self.messages.extend(other.messages)
        if not other.ok:
            self.ok = False


class MiniSchemaValidator:
    """Tiny subset validator for offline use when jsonschema is unavailable."""

    def validate(self, schema: dict[str, Any], instance: Any, path: str = "$", result: ValidationResult | None = None) -> ValidationResult:
        result = result or ValidationResult()
        self._validate_node(schema, instance, path, result)
        return result

    def _validate_node(self, schema: dict[str, Any], instance: Any, path: str, result: ValidationResult) -> None:
        expected_type = schema.get("type")
        if expected_type is not None:
            if not self._check_type(expected_type, instance):
                result.add("error", "SCHEMA_TYPE", f"Expected {expected_type} at {path}, got {type(instance).__name__}")
                return

        if "enum" in schema and instance not in schema["enum"]:
            result.add("error", "SCHEMA_ENUM", f"Value at {path} not in enum: {instance!r}")
            return

        if isinstance(instance, dict):
            required = schema.get("required", [])
            for key in required:
                if key not in instance:
                    result.add("error", "SCHEMA_REQUIRED", f"Missing required key at {path}: {key}")

            properties = schema.get("properties", {})
            for key, subschema in properties.items():
                if key in instance:
                    self._validate_node(subschema, instance[key], f"{path}.{key}", result)

            if schema.get("additionalProperties") is False:
                allowed = set(properties.keys())
                extra = set(instance.keys()) - allowed
                for key in sorted(extra):
                    result.add("warning", "SCHEMA_EXTRA_KEY", f"Unexpected key at {path}: {key}")

        elif isinstance(instance, list):
            item_schema = schema.get("items")
            if item_schema:
                for idx, item in enumerate(instance):
                    self._validate_node(item_schema, item, f"{path}[{idx}]", result)

        elif isinstance(instance, str):
            min_length = schema.get("minLength")
            if min_length is not None and len(instance) < min_length:
                result.add("error", "SCHEMA_MIN_LENGTH", f"String too short at {path}")

        elif isinstance(instance, (int, float)):
            minimum = schema.get("minimum")
            maximum = schema.get("maximum")
            if minimum is not None and instance < minimum:
                result.add("error", "SCHEMA_MINIMUM", f"Value below minimum at {path}: {instance}")
            if maximum is not None and instance > maximum:
                result.add("error", "SCHEMA_MAXIMUM", f"Value above maximum at {path}: {instance}")

    def _check_type(self, expected: str | list[str], instance: Any) -> bool:
        expected_list = expected if isinstance(expected, list) else [expected]
        for item in expected_list:
            if item == "object" and isinstance(instance, dict):
                return True
            if item == "array" and isinstance(instance, list):
                return True
            if item == "string" and isinstance(instance, str):
                return True
            if item == "integer" and isinstance(instance, int) and not isinstance(instance, bool):
                return True
            if item == "number" and isinstance(instance, (int, float)) and not isinstance(instance, bool):
                return True
            if item == "boolean" and isinstance(instance, bool):
                return True
            if item == "null" and instance is None:
                return True
        return False


class DesignRunValidator:
    def __init__(self, project_dir: Path, phase: str | None = None):
        self.project_dir = project_dir
        self.phase = phase
        self.result = ValidationResult()
        self.loaded: dict[str, Any] = {}
        self.mini_validator = MiniSchemaValidator()

    def load_json(self, rel_path: str) -> Any | None:
        path = self.project_dir / rel_path
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            self.result.add("error", "JSON_INVALID", f"Invalid JSON in {rel_path}: {exc}")
            return None
        self.loaded[rel_path] = data
        return data

    def load_schema(self, filename: str) -> dict[str, Any] | None:
        path = SCHEMA_DIR / filename
        if not path.exists():
            self.result.add("error", "SCHEMA_MISSING", f"Schema file missing: {filename}")
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            self.result.add("error", "SCHEMA_INVALID", f"Invalid schema JSON {filename}: {exc}")
            return None

    def validate_all(self) -> ValidationResult:
        self.validate_context_state()
        self.validate_schemas()
        self.validate_gate_rules()
        self.validate_cross_checks()
        self.validate_report_hooks()
        return self.result

    def validate_context_state(self) -> None:
        ctx = self.load_json("_shared/context.json")
        if ctx is None:
            self.result.add("error", "CONTEXT_MISSING", "Missing _shared/context.json")
            return

        schema = self.load_schema("context.schema.json")
        if schema is not None:
            if Draft202012Validator is not None:
                validator = Draft202012Validator(schema)
                errors = sorted(validator.iter_errors(ctx), key=lambda e: list(e.absolute_path))
                for err in errors:
                    path = ".".join(str(x) for x in err.absolute_path) or "$"
                    self.result.add(
                        "error",
                        "CONTEXT_SCHEMA",
                        f"_shared/context.json failed schema validation at {path}: {err.message}",
                    )
            else:
                self.result.add(
                    "warning",
                    "JSONSCHEMA_UNAVAILABLE",
                    "python package 'jsonschema' not installed, using built-in subset validator",
                    file="_shared/context.json",
                )
                mini = self.mini_validator.validate(schema, ctx)
                for msg in mini.messages:
                    self.result.add(msg.level, msg.code, f"_shared/context.json: {msg.message}", **msg.context)

        gate_state = ctx.get("gate_state") if isinstance(ctx, dict) else None
        phases_completed = ctx.get("phases_completed") if isinstance(ctx, dict) else None
        current_phase = ctx.get("current_phase") if isinstance(ctx, dict) else None
        selected_concept = ctx.get("selected_concept") if isinstance(ctx, dict) else None
        status = ctx.get("status") if isinstance(ctx, dict) else None

        if isinstance(phases_completed, list):
            ordered = [p for p in phases_completed if p in PHASE_ORDER]
            if ordered != sorted(ordered, key=PHASE_ORDER.index):
                self.result.add("warning", "CONTEXT_PHASE_ORDER_NONMONOTONIC", "context.json phases_completed is not in canonical phase order")

        if isinstance(gate_state, dict):
            if gate_state.get("gate1") == "approved" and not selected_concept:
                self.result.add("error", "CONTEXT_SELECTED_CONCEPT_REQUIRED", "context.json selected_concept is required when gate1=approved")
            if gate_state.get("gate2") == "approved" and gate_state.get("gate1") != "approved":
                self.result.add("error", "CONTEXT_GATE_APPROVAL_ORDER", "context.json gate2 cannot be approved before gate1 is approved")
            if current_phase == "01_concept_gate" and gate_state.get("gate1") != "awaiting_user":
                self.result.add("warning", "CONTEXT_GATE1_PHASE_MISMATCH", "context.json current_phase=01_concept_gate but gate1 is not awaiting_user")
            if current_phase == "gate2_review" and gate_state.get("gate2") != "awaiting_user":
                self.result.add("warning", "CONTEXT_GATE2_PHASE_MISMATCH", "context.json current_phase=gate2_review but gate2 is not awaiting_user")

        if status == "waiting_for_user" and isinstance(gate_state, dict):
            if gate_state.get("gate1") != "awaiting_user" and gate_state.get("gate2") != "awaiting_user":
                self.result.add("warning", "CONTEXT_WAITING_WITHOUT_GATE", "context.json status=waiting_for_user but no gate is awaiting_user")

    def validate_schemas(self) -> None:
        for rel_path in self._target_files():
            schema_name = FILE_TO_SCHEMA.get(rel_path)
            if not schema_name:
                continue
            data = self.load_json(rel_path)
            if data is None:
                self.result.add("error", "FILE_MISSING", f"Required JSON file not found for phase scope: {rel_path}")
                continue
            schema = self.load_schema(schema_name)
            if schema is None:
                continue
            if Draft202012Validator is not None:
                validator = Draft202012Validator(schema)
                errors = sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path))
                for err in errors:
                    path = ".".join(str(x) for x in err.absolute_path) or "$"
                    self.result.add(
                        "error",
                        "SCHEMA_VALIDATION",
                        f"{rel_path} failed schema validation at {path}: {err.message}",
                    )
            else:
                self.result.add(
                    "warning",
                    "JSONSCHEMA_UNAVAILABLE",
                    "python package 'jsonschema' not installed, using built-in subset validator",
                    file=rel_path,
                )
                mini = self.mini_validator.validate(schema, data)
                for msg in mini.messages:
                    self.result.add(msg.level, msg.code, f"{rel_path}: {msg.message}", **msg.context)

    def validate_gate_rules(self) -> None:
        context = self._load_optional_json("_shared/context.json")
        requirements = self.loaded.get("00_requirements/requirements.json")
        concept = self.loaded.get("01_concept/concept_research.json")
        components = self.loaded.get("02_components/component_list.json")
        design_basis = self.loaded.get("03_design_basis/design_basis_key.json")
        safety = self.loaded.get("08_safety/safety_review.json")

        gate1_path = self.project_dir / "01_concept" / "concept_approval.md"
        gate2_path = self.project_dir / "_shared" / "gate2_approval.md"

        if self._phase_at_least("01_concept") and concept:
            approval_summary = concept.get("approval_summary", {}) if isinstance(concept, dict) else {}
            if not approval_summary.get("recommendation"):
                self.result.add("error", "GATE1_MISSING_RECOMMENDATION", "Gate 1 concept package missing recommendation")
            if not approval_summary.get("justification"):
                self.result.add("error", "GATE1_MISSING_JUSTIFICATION", "Gate 1 concept package missing justification")
            top_risks = approval_summary.get("top_risks", [])
            if not isinstance(top_risks, list) or len(top_risks) == 0:
                self.result.add("error", "GATE1_MISSING_RISKS", "Gate 1 concept package missing top_risks")

        if self._phase_at_least("02_components"):
            if not gate1_path.exists():
                self.result.add("error", "GATE1_APPROVAL_MISSING", "Downstream phases require 01_concept/concept_approval.md")
            else:
                gate1_text = gate1_path.read_text(encoding="utf-8", errors="ignore")
                if not any(token in gate1_text.upper() for token in ["APPROVE", "OVERRIDE"]):
                    self.result.add("error", "GATE1_APPROVAL_INVALID", "Concept approval file exists but does not record APPROVE or OVERRIDE")
                if concept and isinstance(concept, dict):
                    recommendation = ((concept.get("approval_summary") or {}).get("recommendation") or "").strip()
                    if recommendation and recommendation.lower() not in gate1_text.lower():
                        self.result.add("warning", "GATE1_APPROVAL_TEXT_MISMATCH", "Approved concept text does not clearly match concept recommendation")

        if self._phase_at_least("03_design_basis") and design_basis and concept:
            basis_concept = (((design_basis.get("selected_concept") or {}).get("name")) or "").strip()
            recommended = (((concept.get("approval_summary") or {}).get("recommendation")) or "").strip()
            if basis_concept and recommended and basis_concept != recommended:
                self.result.add("error", "BASIS_CONCEPT_MISMATCH", "Design basis selected concept does not match Gate 1 concept recommendation")

            fuel = (((design_basis.get("design_conditions") or {}).get("fuel")) or {})
            steam = (((design_basis.get("design_conditions") or {}).get("steam")) or {})
            feedwater = (((design_basis.get("design_conditions") or {}).get("feedwater")) or {})
            for key in ["type", "lhv_as_fired_mj_kg"]:
                if fuel.get(key) in (None, ""):
                    self.result.add("error", "BASIS_FUEL_INCOMPLETE", f"Design basis fuel missing required field: {key}")
            for key in ["normal_kg_h", "design_kg_h", "pressure_normal_barg"]:
                if steam.get(key) in (None, ""):
                    self.result.add("error", "BASIS_STEAM_INCOMPLETE", f"Design basis steam missing required field: {key}")
            for key in ["temperature_normal_c", "pressure_normal_barg"]:
                if feedwater.get(key) in (None, ""):
                    self.result.add("error", "BASIS_FEEDWATER_INCOMPLETE", f"Design basis feedwater missing required field: {key}")

        if self._phase_at_least("final") and safety and isinstance(safety, dict):
            gate2_trigger = bool(safety.get("gate2_trigger", False))
            if gate2_trigger:
                if not gate2_path.exists():
                    self.result.add("error", "GATE2_APPROVAL_MISSING", "Finalization blocked because gate2_trigger=true and _shared/gate2_approval.md is missing")
                else:
                    gate2_text = gate2_path.read_text(encoding="utf-8", errors="ignore")
                    if not any(token in gate2_text.upper() for token in ["PROCEED", "APPROVE"]):
                        self.result.add("error", "GATE2_APPROVAL_INVALID", "Gate 2 approval file exists but does not record PROCEED/APPROVE")

        if context:
            gate_state = context.get("gate_state", {}) if isinstance(context, dict) else {}
            if gate1_path.exists() and gate_state.get("gate1") not in {"approved", "rework_requested"}:
                self.result.add("warning", "CONTEXT_GATE1_STALE", "context.json gate_state.gate1 does not reflect concept approval file")
            if gate2_path.exists() and gate_state.get("gate2") not in {"approved", "rework_requested", "not_applicable"}:
                self.result.add("warning", "CONTEXT_GATE2_STALE", "context.json gate_state.gate2 does not reflect gate2 approval file")
            if gate1_path.exists() and not context.get("selected_concept"):
                self.result.add("warning", "CONTEXT_SELECTED_CONCEPT_MISSING", "context.json selected_concept not set despite concept approval file")

        if self._phase_at_least("02_components") and requirements and components:
            req_project = str(requirements.get("project_name", "")).strip()
            comp_project = str(components.get("project", "")).strip()
            if req_project and comp_project and req_project != comp_project:
                self.result.add("error", "PROJECT_ID_MISMATCH", "Requirements and component list project names do not match")

    def validate_cross_checks(self) -> None:
        flowsheet = self.loaded.get("04_flowsheet/flowsheet_streams.json")
        stream_props = self.loaded.get("06_stream_properties/stream_properties.json")
        equipment_catalog = self.loaded.get("05_equipment_catalog/equipment_catalog.json")
        sizing = self.loaded.get("07_sizing/sizing_results.json")
        safety = self.loaded.get("08_safety/safety_review.json")
        cost = self.loaded.get("09_cost/cost_estimate.json")

        flowsheet_stream_ids = self._flowsheet_stream_ids(flowsheet)
        stream_prop_ids = self._stream_property_ids(stream_props)
        equipment_items = equipment_catalog.get("equipments", []) if isinstance(equipment_catalog, dict) else []
        equipment_ids = {str(eq.get("id")) for eq in equipment_items if eq.get("id")}
        sizing_items = sizing.get("equipments", []) if isinstance(sizing, dict) else []
        sizing_ids = {str(eq.get("id")) for eq in sizing_items if eq.get("id")}

        if flowsheet_stream_ids and stream_prop_ids:
            missing = sorted(flowsheet_stream_ids - stream_prop_ids)
            extra = sorted(stream_prop_ids - flowsheet_stream_ids)
            for stream_id in missing:
                self.result.add("error", "STREAM_MISSING_PROPERTIES", f"Flowsheet stream missing in stream properties: {stream_id}")
            for stream_id in extra:
                self.result.add("warning", "STREAM_ORPHAN_PROPERTIES", f"Stream properties contain stream not referenced by flowsheet: {stream_id}")

        if equipment_items and stream_prop_ids:
            for eq in equipment_items:
                eq_id = eq.get("id")
                for stream_id in (eq.get("streams_in") or []) + (eq.get("streams_out") or []):
                    if stream_id not in stream_prop_ids:
                        self.result.add(
                            "error",
                            "EQUIPMENT_STREAM_UNKNOWN",
                            f"Equipment {eq_id} references stream not present in stream properties: {stream_id}",
                        )

        if equipment_items and sizing_items:
            required_sized = {
                str(eq.get("id"))
                for eq in equipment_items
                if eq.get("id") and "equipment-sizing-specialist" in str(eq.get("sizing_owner", ""))
            }
            missing_sizing = sorted(required_sized - sizing_ids)
            orphan_sizing = sorted(sizing_ids - equipment_ids)
            for eq_id in missing_sizing:
                self.result.add("error", "SIZING_MISSING_REQUIRED_EQUIPMENT", f"Required equipment not found in sizing results: {eq_id}")
            for eq_id in orphan_sizing:
                self.result.add("warning", "SIZING_ORPHAN_EQUIPMENT", f"Sizing result has unknown equipment id: {eq_id}")

            for eq in sizing_items:
                eq_id = eq.get("id")
                validation = eq.get("validation", {})
                if isinstance(validation, dict):
                    placeholders = validation.get("placeholders_remaining")
                    if isinstance(placeholders, int) and placeholders > 0:
                        self.result.add(
                            "warning",
                            "SIZING_PLACEHOLDERS_REMAIN",
                            f"Sizing result for {eq_id} still has placeholders_remaining={placeholders}",
                        )

        if safety and equipment_ids:
            hazards = safety.get("hazards", []) if isinstance(safety, dict) else []
            for hazard in hazards:
                equipment_ref = str(hazard.get("equipment_id", "")).strip()
                if not equipment_ref:
                    continue
                unknown_tokens = [
                    token for token in self._split_equipment_refs(equipment_ref)
                    if not self._equipment_ref_known(token, equipment_ids)
                ]
                if unknown_tokens:
                    self.result.add(
                        "warning",
                        "SAFETY_UNKNOWN_EQUIPMENT_REF",
                        f"Safety hazard references equipment not found in equipment catalog: {', '.join(unknown_tokens)}",
                        hazardId=hazard.get("id"),
                    )

        if cost and equipment_ids:
            cost_items = cost.get("equipment_costs", []) if isinstance(cost, dict) else []
            matched = 0
            unmatched: list[str] = []
            allowed_package_refs = {"PKG-201", "ELEC-CTRL-201", "SAFE-ALLOW-201", "PSV-VV-TRV"}
            for item in cost_items:
                ref = str(item.get("id", "")).strip()
                if not ref:
                    continue
                if ref in allowed_package_refs:
                    continue
                tokens = self._split_equipment_refs(ref)
                if any(token in equipment_ids for token in tokens):
                    matched += 1
                else:
                    unmatched.append(ref)
            if unmatched:
                for ref in unmatched:
                    self.result.add("warning", "COST_UNMATCHED_EQUIPMENT_REF", f"Cost item id does not map cleanly to equipment catalog: {ref}")
            if cost_items and matched == 0:
                self.result.add("warning", "COST_NO_EQUIPMENT_MATCHES", "No cost items matched equipment catalog ids")

    def validate_report_hooks(self) -> None:
        if self.phase != "final":
            return
        safety = self.loaded.get("08_safety/safety_review.json")
        report_path = self.project_dir / "_output" / "final_report.md"
        if not report_path.exists():
            self.result.add("warning", "REPORT_MISSING", "Final report markdown not found for report hooks")
            return

        report_text = report_path.read_text(encoding="utf-8", errors="ignore").lower()
        if not safety or not isinstance(safety, dict):
            return

        gate2_trigger = bool(safety.get("gate2_trigger", False))
        if gate2_trigger and not any(token in report_text for token in ["gate 2", "gate2", "safety", "hazard"]):
            self.result.add(
                "warning",
                "REPORT_MISSING_GATE2_LANGUAGE",
                "Final report does not appear to mention Gate 2 / safety escalation despite safety_review gate2_trigger=true",
            )

        high_hazards = []
        for hazard in safety.get("hazards", []):
            residual = hazard.get("residual_risk")
            if isinstance(residual, (int, float)) and residual >= 10:
                high_hazards.append(hazard)

        if high_hazards:
            mentioned = 0
            for hazard in high_hazards[:5]:
                hazard_id = str(hazard.get("id", "")).lower()
                equipment_id = str(hazard.get("equipment_id", "")).lower()
                if hazard_id and hazard_id in report_text:
                    mentioned += 1
                    continue
                if equipment_id and any(token.lower() in report_text for token in self._split_equipment_refs(equipment_id)):
                    mentioned += 1
            if mentioned == 0:
                self.result.add(
                    "warning",
                    "REPORT_MISSING_HIGH_HAZARD_TRACEABILITY",
                    "Final report does not reference any high residual-risk hazards or their equipment ids",
                )

    def _target_files(self) -> list[str]:
        if self.phase and self.phase in PHASE_FILE_SCOPE:
            return PHASE_FILE_SCOPE[self.phase]
        return list(FILE_TO_SCHEMA.keys())

    def _phase_at_least(self, phase: str) -> bool:
        if not self.phase:
            return True
        try:
            return PHASE_ORDER.index(self.phase) >= PHASE_ORDER.index(phase)
        except ValueError:
            return False

    def _load_optional_json(self, rel_path: str) -> Any | None:
        path = self.project_dir / rel_path
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            self.result.add("warning", "JSON_INVALID_OPTIONAL", f"Could not parse optional JSON {rel_path}: {exc}")
            return None

    def _flowsheet_stream_ids(self, flowsheet: Any) -> set[str]:
        stream_ids: set[str] = set()
        if not isinstance(flowsheet, dict):
            return stream_ids
        for equipment in flowsheet.get("equipment", []):
            if not isinstance(equipment, dict):
                continue
            for key in ("streams_in", "streams_out"):
                for stream_id in equipment.get(key, []) or []:
                    stream_ids.add(str(stream_id))
        for stream in flowsheet.get("streams", []):
            if isinstance(stream, dict) and stream.get("id"):
                stream_ids.add(str(stream["id"]))
        return stream_ids

    def _stream_property_ids(self, stream_props: Any) -> set[str]:
        ids: set[str] = set()
        if not isinstance(stream_props, dict):
            return ids
        for stream in stream_props.get("streams", []):
            if isinstance(stream, dict) and stream.get("id"):
                ids.add(str(stream["id"]))
        return ids

    def _equipment_ref_known(self, token: str, equipment_ids: set[str]) -> bool:
        if token in equipment_ids:
            return True
        if token.endswith("A") or token.endswith("B"):
            combined = token[:-1] + "A/B"
            if combined in equipment_ids:
                return True
        if token.endswith("A-B"):
            combined = token[:-3] + "A/B"
            if combined in equipment_ids:
                return True
        return False

    def _split_equipment_refs(self, ref: str) -> list[str]:
        raw = ref.strip()
        if not raw or raw.upper() in {"GENERAL", "N/A"}:
            return []

        tokens: list[str] = []
        for group in raw.replace("+", ",").split(","):
            group = group.strip()
            if not group:
                continue
            if "/" not in group:
                tokens.append(group)
                continue

            last_prefix: str | None = None
            for part in [p.strip() for p in group.split("/") if p.strip()]:
                if len(part) == 1 and part.isalpha() and last_prefix:
                    tokens.append(last_prefix + part)
                    continue
                if part.endswith("A-B"):
                    base = part[:-3]
                    tokens.append(base + "A")
                    tokens.append(base + "B")
                    last_prefix = base
                    continue
                tokens.append(part)
                if "-" in part and part[-1].isalpha():
                    last_prefix = part[:-1]
                elif "-" in part:
                    last_prefix = part

        normalized = []
        for token in tokens:
            token = token.strip()
            if not token or token.upper() in {"GENERAL", "N/A"}:
                continue
            normalized.append(token)
        return list(dict.fromkeys(normalized))


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate process-design project outputs with schemas and cross-check hooks.")
    ap.add_argument("project_dir", help="Path to process-design project directory")
    ap.add_argument("--phase", choices=PHASE_ORDER, help="Limit validation to the artifacts expected through this phase")
    ap.add_argument("--fail-on-warning-code", action="append", default=[], help="Treat matching warning code(s) as fatal")
    args = ap.parse_args()

    validator = DesignRunValidator(Path(args.project_dir), phase=args.phase)
    result = validator.validate_all()

    fail_codes = set(args.fail_on_warning_code or [])
    fatal_warning_hit = any(m.level == "warning" and m.code in fail_codes for m in result.messages)

    print(json.dumps({
        "project_dir": str(Path(args.project_dir).resolve()),
        "phase": args.phase,
        "ok": result.ok and not fatal_warning_hit,
        "messages": [
            {
                "level": m.level,
                "code": m.code,
                "message": m.message,
                "context": m.context,
            }
            for m in result.messages
        ],
        "fatal_warning_codes": sorted(fail_codes),
    }, indent=2))
    return 0 if result.ok and not fatal_warning_hit else 1


if __name__ == "__main__":
    raise SystemExit(main())
