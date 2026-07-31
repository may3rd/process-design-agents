# Process Design Agents (Claude Code plugin)

A multi-agent system for preliminary chemical process design, packaged as a **Claude Code / Cowork plugin**. An **orchestrator** decomposes a design brief into phased work packages, delegates each to a **specialist subagent**, enforces two human approval gates, verifies every output against a JSON-Schema contract, and synthesizes a final engineering report.

Ported from an OpenClaw implementation to native Claude Code / Cowork subagents. Deterministic engineering math lives in Python (`engine/`); LLM reasoning handles planning, interpretation, and writing.

## Install

This repo is both a **plugin** and a single-plugin **marketplace**.

```
/plugin marketplace add may3rd/process-design-agents      # or a local path to this folder
/plugin install process-design-agents@process-design-marketplace
```

After install, run the one-time Python setup below, then use `/design:start`.

Plugin-relative paths in the agents and orchestrator resolve through `${CLAUDE_PLUGIN_ROOT}`. Design runs are written to `./runs/` in **your current working directory**, not inside the plugin.

## How it works

```
/design:start "<brief>"
        │
        ▼  orchestrator (CLAUDE.md) drives the loop
00 requirements → 01 concept ──[GATE 1: concept approval]──►
02 components ∥ 03 design-basis ∥ 04 flowsheet →
05 equipment-catalog → 06 stream-properties → 07 sizing →
08 relief → 08 safety-review ∥ 09 cost ──[GATE 2: safety/budget]──►
final report (.md + .docx)
```

Each phase writes a machine-readable `*.json` (the contract) plus a human `*.md`, and a `*_CHECKPOINT.json`. The **run folder is the single source of truth** — state lives on disk, so a run survives a session reset and resumes from files.

> Subagents are single-shot and stateless: the orchestrator (not the subagent) owns state, verification, and resumption. See `CLAUDE.md`.

## Layout

```
.claude-plugin/plugin.json      # plugin manifest
.claude-plugin/marketplace.json # single-plugin marketplace
CLAUDE.md                       # orchestrator methodology + phase model + gates
agents/*.md                     # 12 specialist subagents
commands/*.md                   # /design:start /status /resume /gate
skills/process-design/          # the full pipeline, as an invocable skill
skills/quick-size/              # one-item sizing, no run folder, no gates
skills/rate-existing/           # rate installed equipment at new conditions
skills/design-check/            # verify someone else's calculation
engine/calculations/            # CoolProp sizing, relief (API 521), cost, properties
engine/scripts/                 # 20 state/gate/validation scripts (take PROJECT_DIR arg)
engine/scripts/py               # interpreter resolver: repo .venv if present, else python3
engine/schemas/                 # 12 JSON-Schema phase contracts
engine/references/              # U-values, material selection
design-library/                 # prior-run knowledge for recall
tests/                          # regression tests for the engine
```

Design runs are created at `/design:start` under `./runs/{NNNN}-{name}/` in your current working directory.

## Setup

One-time Python setup, run **from the plugin's install folder** (the value of `${CLAUDE_PLUGIN_ROOT}`; for a locally added marketplace this is just this folder):

```bash
cd "$CLAUDE_PLUGIN_ROOT"        # or cd into this plugin folder
uv venv                          # or: python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt      # or: uv pip install -r requirements.txt
./engine/scripts/py engine/runtime_doctor.py     # verify the scientific stack imports
```

Every prompt calls Python through **`${CLAUDE_PLUGIN_ROOT}/engine/scripts/py`**, a 4-line resolver that execs the repo `.venv` when one exists and system `python3` otherwise. `.venv/` is gitignored, so a plugin installed from git has none — that is why nothing hardcodes `.venv/bin/python3`. Without a venv, install the deps into the interpreter that will run them:

```bash
pip install --break-system-packages -r requirements.txt
```

## Skills

| Skill | Use it for |
|---|---|
| `process-design` | A full study — brief in, gated pipeline, `.docx` report out. Same methodology as `CLAUDE.md`. |
| `quick-size` | One item, right now. "Size the pump for this duty", "what PSV orifice". No run folder, no gates. |
| `rate-existing` | Brownfield. "Can E-101 handle the new duty", "why is the dP so high", "is the existing PSV still adequate". Verdict + margin + what runs out first. No design margins applied. |
| `design-check` | Someone else's numbers. Vendor datasheet, colleague's sizing, squad check. Recomputes on their inputs, tabulates every difference, explains each before judging it. |

**PES MCP (optional, recommended).** If a `pes` MCP server is connected, the sizing and relief specialists prefer its tools over the Python engine for pumps, shell & tube and air-cooled exchangers, separators, control valves, restriction orifices, PSV orifices, tank vents and blowdown valves — they return the selected standard size (API 526 orifice letter, IEC motor frame) with its capacity margin, plus the standard each number came from. Everything else stays on the engine. Without the server the plugin still runs; the specialists fall back to `engine/calculations/`.

**PFD drawings (optional).** If the `pfd-dxf` skill is installed, `report-writer` turns the flowsheet into a CAD-editable DXF plus a review PDF for Section 5 of the report. Missing skill = a note in Limitations, not a failed run.

## Usage

In Claude Code / Cowork, once the plugin is installed (runs land in `./runs/` in your current directory):

```
/design:start Design a VPSA CO2 capture unit for a 100 tpd cement plant.
              Feed 15% CO2 / 85% N2, product 95% CO2 at 15 barg, budget USD 1.2M.
/design:status
/design:gate 0001 APPROVE          # approve the recommended concept at Gate 1
/design:resume 0001                # resume after a reset
```

## Tests

Regression tests for the safety-critical math live in `tests/` (run from the plugin folder):

```bash
cd "$CLAUDE_PLUGIN_ROOT"
./engine/scripts/py -m pytest
```

- `tests/test_relief.py` — relieving pressure, API 526 orifice selection, API 520 vapor capacity, liquid orifice flow, fire case (API 521 Eq. 5) geometry/duty, and governing-scenario logic.
- `tests/test_relief_scenarios.py` — thermal expansion, tube rupture, control-valve fail-open, loss of cooling, vapor/liquid orifice selection for real fluids, and the mass→mole helper (CoolProp-dependent).
- `tests/test_sizing.py` — pump (head/power from first principles), heat exchanger (LMTD/Ft/area), compressor, storage tank, surge drum, plus router and power-chain invariants.
- `tests/test_cost.py` — pump cost correlation, project roll-up (phase contingency + THB conversion), and annual OpEx build-up (electricity/maintenance/insurance).

Pump and heat-exchanger results are checked against hand calculations; other equipment against pinned reference values and physical invariants. CoolProp-dependent tests skip automatically if CoolProp is absent. Current suite: **73 tests**.

Fixed during testing: `api520_vapor_capacity_for_fluid` with the default (None) relieving temperature used to derive the saturation temperature and then query a single-phase property exactly on the saturation line, which CoolProp rejects for condensable fluids. The engine now nudges the derived temperature just into the superheated region and reports `relieving_temperature_basis`; the relief agent prompt is updated to prefer an explicit `relieving_temperature_k`. Regression: `tests/test_relief_scenarios.py::test_vapor_capacity_default_temperature_is_handled`.

## Status

This is a port of a mature design. Carried over intact: the Python engine (~5,200 lines), 12 JSON schemas, and 20 validation scripts. Added in the port: declared dependencies, repo-relative paths (no hardcoded user paths), and this orchestration layer rebuilt for stateless subagents.

Known follow-ups (inherited from the source): `advanced_*` heat-exchanger paths need review before relying on them; no code-limit checks against ASME/API/TEMA; `equipment_costs.json` correlations file to be added. (Regression tests now cover the core relief and sizing math — see Tests above.) See `Process-Design-Agents_Audit-and-Port-Plan.md` for the full audit.
