#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
UPDATE_CONTEXT = ROOT / "scripts" / "update_context.py"
VALIDATE_CONTEXT = ROOT / "scripts" / "validate_context.py"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.rstrip() + "\n", encoding="utf-8")


def run_update_context(project_dir: Path, args: list[str]) -> int:
    cmd = [sys.executable, str(UPDATE_CONTEXT), str(project_dir), *args]
    print(f"$ {' '.join(cmd)}")
    return subprocess.run(cmd, check=False).returncode


def project_label(project_dir: Path) -> str:
    ctx_path = project_dir / "_shared" / "context.json"
    if ctx_path.exists():
        try:
            ctx = load_json(ctx_path)
            label = str(ctx.get("project_name") or "").strip()
            if label:
                return label
        except Exception:
            pass
    return project_dir.name


def current_context(project_dir: Path) -> dict[str, Any]:
    ctx_path = project_dir / "_shared" / "context.json"
    if ctx_path.exists():
        try:
            return load_json(ctx_path)
        except Exception:
            return {}
    return {}


def ensure_no_other_gate_waiting(project_dir: Path, gate: str) -> None:
    ctx = current_context(project_dir)
    gate_state = ctx.get("gate_state") or {}
    other = "gate2" if gate == "gate1" else "gate1"
    if gate_state.get(other) == "awaiting_user":
        raise SystemExit(f"Cannot request {gate} while {other} is already awaiting user input")


def validate_context_path(ctx_path: Path) -> tuple[bool, list[dict[str, Any]]]:
    if not ctx_path.exists():
        return False, [{"level": "error", "code": "CONTEXT_MISSING", "message": "Missing _shared/context.json"}]
    result = subprocess.run(
        [sys.executable, str(VALIDATE_CONTEXT), str(ctx_path.parent.parent)],
        capture_output=True, text=True, check=False,
    )
    try:
        data = json.loads(result.stdout)
        messages = data.get("messages", [])
        errors = [m for m in messages if m.get("level") == "error"]
        return data.get("ok", False) and len(errors) == 0, messages
    except Exception:
        return False, [{"level": "error", "code": "VALIDATOR_ERROR", "message": result.stdout or result.stderr}]

def request_gate1(project_dir: Path, body_file: str | None) -> int:
    ensure_no_other_gate_waiting(project_dir, "gate1")

    ctx_path = project_dir / "_shared" / "context.json"
    ok, messages = validate_context_path(ctx_path)
    if not ok:
        print(json.dumps({"ok": False, "errors": messages}, ensure_ascii=False, indent=2))
        return 1
    path = project_dir / "01_concept" / "concept_approval_request.md"
    if body_file:
        content = Path(body_file).read_text(encoding="utf-8")
    else:
        concept = load_json(project_dir / "01_concept" / "concept_research.json")
        summary = concept.get("approval_summary") or {}
        concepts = concept.get("concepts") or []
        recommendation = str(summary.get("recommendation") or "[Recommendation missing]")
        justification = str(summary.get("justification") or "[Justification missing]")
        assumptions = summary.get("key_assumptions") or summary.get("assumptions") or []
        if not assumptions:
            assumptions = ["Assumed-basis dry run inputs remain provisional."]

        option_lines = []
        for idx, item in enumerate(concepts[:3], start=1):
            if not isinstance(item, dict):
                continue
            tech = item.get("technology") or item.get("name") or f"Option {idx}"
            trl = item.get("trl") or "-"
            feasibility = item.get("feasibility_score") or item.get("score") or "-"
            advantage = item.get("key_advantage") or item.get("advantage") or "-"
            risk = item.get("key_risk") or item.get("risk") or "-"
            option_lines.append(f"| {idx} | {tech} | {trl} | {feasibility} | {advantage} | {risk} |")
        if not option_lines:
            option_lines.append("| 1 | [Concept data missing] | - | - | - | - |")

        assumption_lines = "\n".join(f"- {item}" for item in assumptions[:5])
        content = f"""## 🔬 Technology Selection — Approval Required

**Project:** {project_label(project_dir)}

### Options Evaluated
| # | Technology | TRL | Feasibility | Key Advantage | Key Risk |
|---|-----------|-----|------------|---------------|----------|
{chr(10).join(option_lines)}

### Recommendation
**{recommendation}** — {justification}

### Key Assumptions
{assumption_lines}

---
Please reply with one of:
- **APPROVE** — proceed with the recommended technology
- **OVERRIDE [#]** — proceed with option number # instead
- **REJECT: [feedback]** — revise the research with your guidance
"""

    write_text(path, content)
    return run_update_context(project_dir, [
        "--gate", "gate1=awaiting_user",
        "--current-phase", "01_concept_gate",
        "--status", "waiting_for_user",
    ])


def request_gate2(project_dir: Path, body_file: str | None) -> int:
    ensure_no_other_gate_waiting(project_dir, "gate2")

    ctx = current_context(project_dir)
    gate_state = ctx.get("gate_state") or {}
    if gate_state.get("gate1") != "approved":
        print(json.dumps({
            "ok": False,
            "errors": [{"level": "error", "code": "GATE2_REQUIRES_GATE1", "message": "Gate 1 must be approved before requesting Gate 2"}],
        }, indent=2))
        return 1
    if gate_state.get("gate2") == "approved":
        print(json.dumps({
            "ok": False,
            "errors": [{"level": "error", "code": "GATE2_ALREADY_APPROVED", "message": "Gate 2 is already approved; cannot re-request an approved gate"}],
        }, indent=2))
        return 1

    ctx_path = project_dir / "_shared" / "context.json"
    ok, messages = validate_context_path(ctx_path)
    if not ok:
        print(json.dumps({"ok": False, "errors": messages}, ensure_ascii=False, indent=2))
        return 1
    path = project_dir / "_shared" / "gate2_alert.md"
    if body_file:
        content = Path(body_file).read_text(encoding="utf-8")
    else:
        safety = load_json(project_dir / "08_safety" / "safety_review.json")
        cost = load_json(project_dir / "09_cost" / "cost_estimate.json")
        requirements = load_json(project_dir / "00_requirements" / "requirements.json")

        risk_summary = safety.get("risk_summary") or {}
        hazards = safety.get("hazards") or []
        high_hazards = [h for h in hazards if isinstance(h, dict) and ((h.get("initial_risk") or 0) >= 15 or (h.get("residual_risk") or 0) >= 10)]
        safety_block = ""
        if high_hazards:
            rows = ["| Equipment | Hazard | Score | Current Safeguard |", "|-----------|--------|-------|-------------------|"]
            for h in high_hazards[:5]:
                rows.append(
                    f"| {h.get('equipment_id') or '-'} | {h.get('scenario') or h.get('hazard') or '-'} | {h.get('initial_risk') or h.get('residual_risk') or '-'} | {h.get('current_safeguards') or h.get('current_safeguard') or '-'} |"
                )
            rec = risk_summary.get("recommended_action") or "Review safeguards and redesign the highest-risk cases before finalization."
            safety_block = "\n".join([
                "### 🔴 Unacceptable Safety Risk",
                "The following hazard(s) scored above the allowed threshold:",
                *rows,
                "",
                f"Recommended action: {rec}",
            ])

        budget = (requirements.get("budget") or {}) if isinstance(requirements, dict) else {}
        budget_limit = budget.get("capex_limit_usd") or budget.get("target_capex_usd") or budget.get("budget_usd")
        total_capex = cost.get("total_capex_usd")
        budget_status = cost.get("budget_status") or "UNKNOWN"
        budget_block = ""
        if budget_status not in {"WITHIN_BUDGET", "UNKNOWN", None} or (budget_limit and total_capex and total_capex > budget_limit):
            drivers = cost.get("top_cost_drivers") or cost.get("cost_drivers") or []
            driver_text = ", ".join(str(x) for x in drivers[:3]) if drivers else "See cost estimate breakdown"
            over_pct = "-"
            if budget_limit and total_capex:
                try:
                    over_pct = f"{((float(total_capex) / float(budget_limit)) - 1) * 100:.1f}%"
                except Exception:
                    over_pct = "-"
            budget_block = "\n".join([
                "### 💰 Budget Exceeded",
                f"Estimated CapEx: USD {total_capex} vs budget USD {budget_limit} ({over_pct} over)",
                f"Top cost drivers: {driver_text}",
            ])

        combined = "\n\n".join(part for part in [safety_block, budget_block] if part)
        if not combined:
            combined = "### ⚠️ Review Trigger\nSafety/cost review requested, but no detailed trigger block was generated from current machine outputs."

        content = f"""## ⚠️ Design Review Alert — Input Required

**Project:** {project_label(project_dir)}

{combined}

---
Please reply with one of:
- **PROCEED** — accept the risk/cost and generate the final report as-is
- **REDESIGN: [guidance]** — loop back with specific changes
- **REDUCE SCOPE: [guidance]** — remove or simplify specific items
"""

    write_text(path, content)
    return run_update_context(project_dir, [
        "--gate", "gate2=awaiting_user",
        "--current-phase", "gate2_review",
        "--status", "waiting_for_user",
    ])


def main() -> int:
    ap = argparse.ArgumentParser(description="Write a gate request/alert artifact and sync waiting-state context.")
    ap.add_argument("project_dir")
    ap.add_argument("gate", choices=["gate1", "gate2"])
    ap.add_argument("--body-file", help="Optional markdown file to use verbatim instead of auto-generating content")
    args = ap.parse_args()

    project_dir = Path(args.project_dir)
    if args.gate == "gate1":
        return request_gate1(project_dir, args.body_file)
    return request_gate2(project_dir, args.body_file)


if __name__ == "__main__":
    raise SystemExit(main())
