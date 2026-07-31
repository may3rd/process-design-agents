---
name: quick-size
description: >
  Size or check ONE piece of process equipment on the spot, with no design run,
  no phases and no approval gates. Use for "size the pump for this duty", "what
  PSV orifice do I need", "size this separator / control valve / restriction
  orifice / tank vent / shell-and-tube exchanger", "how big a motor", "check
  this vendor's pump datasheet", "what's the dP in this line". Answers in chat
  with a compact datasheet, applies design margins, and cites the standard the
  calculation actually came from. Do NOT use for a full design study, FEED
  package, plant or unit design, or anything needing a flowsheet, HAZOP or cost
  estimate -- that is the process-design skill.
---

# Quick Size

One item, one answer. No run folder, no phases, no gates. The user wants a
number they can act on in the next five minutes.

If the request is really a study — several linked units, a flowsheet, a mass
balance, a cost estimate — stop and offer `/design:start` instead. Sizing three
items in a row is still this skill; designing a unit is not.

Two neighbours: if the equipment **already exists** and the question is whether
it still copes, that is `rate-existing` (and it applies no design margins). If
you are **checking someone else's number**, that is `design-check`.

## 1. Load the tools

The PES MCP tools are deferred. Load everything you expect to need in **one**
ToolSearch call, comma-separated, before you start:

```
select:mcp__pes__size_pump,mcp__pes__size_relief_valve,mcp__pes__estimate_fluid_properties
```

## 2. Pick the tool

| What is being sized | Tool |
|---|---|
| Centrifugal or PD pump | `mcp__pes__size_pump` |
| Shell & tube exchanger | `mcp__pes__size_shell_tube_exchanger` |
| Air cooler | `mcp__pes__size_air_cooler_exchanger` |
| Gas/liquid or gas/oil/water separator, KO drum | `mcp__pes__size_separator` |
| PSV / rupture disc orifice | `mcp__pes__size_relief_valve` |
| Atmospheric tank breather vent (API 2000) | `mcp__pes__size_tank_vent` |
| Blowdown valve | `mcp__pes__size_blowdown_valve` |
| Control valve Cv | `mcp__pes__size_control_valve` |
| Restriction orifice | `mcp__pes__size_restriction_orifice` |
| Vessel / head volume | `mcp__pes__calc_vessel_volume` |
| Line pressure drop | `mcp__pes__rate_pipe_pressure_drop` |
| Pipe or tank heat loss | `mcp__pes__rate_pipe_heat_loss`, `rate_tank_heat_loss`, `rate_horizontal_tank_heat_loss` |
| A fluid property you are missing | `mcp__pes__estimate_fluid_properties` |

No PES tool exists for compressors, distillation or absorption columns,
reactors, storage tanks, surge drums, filters or dryers. Those go to the
plugin's Python engine:

```bash
"${CLAUDE_PLUGIN_ROOT}/engine/scripts/py" -c "import sys; sys.path.insert(0,'${CLAUDE_PLUGIN_ROOT}/engine');
from calculations.interface import equipment_sizing;
print(equipment_sizing('compressor_sizing', inlet_flow_m3_min=50, inlet_pressure_kpa=101.3, outlet_pressure_kpa=400))"
```

`engine/scripts/py` resolves to the repo `.venv` when there is one and system
`python3` otherwise. It needs the engine deps:
`"${CLAUDE_PLUGIN_ROOT}/engine/scripts/py" -c "import CoolProp" 2>/dev/null ||
pip install --break-system-packages -r "${CLAUDE_PLUGIN_ROOT}/requirements.txt"`.

## 3. Units — where this actually goes wrong

**Every PES tool has fixed units, and they are not consistent between tools.**
Read the tool description and pass its units. Do not convert to units you find
more natural, and do not assume the last tool's convention carries over.

The ones that bite:

- `size_pump` — flow m3/h, pressure **kPa absolute** (not barg), head and
  elevation m, efficiency and margins as **0-100, not fractions** (75, not 0.75).
- `size_relief_valve` — kg/h, degC, **barg**, and `pressure` is the
  **relieving** pressure with accumulation already added, *not* the set
  pressure. Viscosity in **cP**.
- `size_separator` — SI, and viscosity in **Pa.s** — the opposite of the relief
  tool. Densities must be ordered correctly (liquid > gas; water > oil) or the
  tool errors out with nothing computed.
- `size_shell_tube_exchanger` — SI throughout, temperatures in **kelvin**,
  fouling in m2.K/W.

Missing an input? Ask for it. The one exception is a genuine standard
engineering default (pump efficiency 75%, PSV overpressure 10%, fire-case
environmental factor 1.0 uninsulated) — use it, but label it as assumed in the
answer. Never invent a process condition.

## 4. Margins

Apply margins only when the user wants a **design** size. When they are checking
an existing item or a vendor quote, the raw number is the answer.

Defaults when margins are wanted and none were stated: +10% on duty, volume and
flow; +20% on motor power. Report the raw result and the margined result as two
separate numbers. Never quietly hand back an inflated figure.

## 5. Answer format

A compact datasheet in chat — not a file, unless the user asks for one:

- **Inputs used**, with anything you assumed marked as assumed.
- **Headline results** — the two or three numbers they asked for.
- **Selected standard size** where the tool gives one (API 526 orifice letter,
  IEC motor frame) plus its margin over requirement.
- **Warnings**, verbatim from the tool. Do not summarise a warning away.
- **Basis** — the `references` and `equations` the tool returned. Cite those,
  never a code clause you remember.
- **What would change this** — the one or two inputs the answer is most
  sensitive to. This is usually the most useful line in the whole reply.

## 6. Rules

- A PES `status: "error"` **still returns numbers.** Read `warnings` and do not
  present the result as final. `size_separator` is the one exception — on error
  its `summary` is empty and nothing was computed.
- `size_relief_valve` with `method: "two_phase"` always errors, by design (the
  underlying Omega implementation is unverified). Size the gas and liquid phases
  separately, or do API 520 Annex C by hand and say that is what you did.
- `size_shell_tube_exchanger` is Kern, not Bell-Delaware. Shell-side dP is
  over-predicted (~1.6-2.6x in gas service) and U is within roughly 40%. Say so
  every time — this is a screening number, never a datasheet number.
- `size_pump` above 20 cP does **not** apply Hydraulic Institute viscosity
  corrections, so power is understated. Flag it.
- `size_relief_valve`'s gas Kb always assumes a conventional valve regardless of
  `valve_type`. Above 10% back-pressure on a gas PSV, state that limitation
  rather than reporting the area as final.
- Non-positive NPSHa from `size_pump` means the suction side cannot support the
  pump. Report that, not the power numbers.
