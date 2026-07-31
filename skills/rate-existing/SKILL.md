---
name: rate-existing
description: >
  Rate a piece of equipment that already exists against new or current
  conditions -- brownfield, revamp and troubleshooting work. Use for "can
  E-101 handle the new duty", "is this pump still OK at the higher flow",
  "will the existing PSV still be adequate after the debottleneck", "why is
  the dP in this line so high", "how much heat am I losing from this tank",
  "is the control valve big enough for the new case", "what is limiting this
  exchanger". Answers with a verdict -- adequate, marginal or inadequate --
  the margin, and the limiting mechanism. Do NOT use to size new equipment
  from a duty (that is quick-size) or to run a full design study (that is
  process-design).
---

# Rate Existing

The equipment is already installed. The question is never "how big should it
be" — it is **"does what I have still work, and if not, what runs out first?"**

## The one rule that separates this from sizing

**No design margins.** Sizing adds 10% because you are buying steel and want
headroom. Rating asks what the installed item actually does — adding 10% to a
rating answer makes it wrong in the dangerous direction. Report the true number
and let the margin against requirement be the answer.

Two more that follow from it:

- **As-built data, not design data.** Fouled U, not clean U. Actual tube count
  after the last retube, not the datasheet's. Current insulation condition, not
  the specified thickness. When you don't know which you've been handed, ask —
  "is that the clean or the fouled U?" changes the verdict.
- **The rating case is the case that hurts.** Summer ambient, end-of-run
  fouling, maximum turndown, whichever applies. Rating at the comfortable case
  answers nothing.

## 1. Load the tools

One ToolSearch call, comma-separated:

```
select:mcp__pes__size_shell_tube_exchanger,mcp__pes__rate_pipe_pressure_drop,mcp__pes__size_control_valve,mcp__pes__estimate_fluid_properties
```

## 2. Pick the tool

| Question | Tool | How to drive it for rating |
|---|---|---|
| Can this exchanger still make the duty? | `mcp__pes__size_shell_tube_exchanger` | `mode: "rating"` with the **as-built** geometry — solves outlet temperatures, over-surface %, NTU/effectiveness/Cr |
| Is the pump still OK at the new flow? | `mcp__pes__size_pump` | Recompute the duty point and NPSHa at the new condition, then compare against the pump curve's NPSHr — **the tool does not know NPSHr**, get it from the curve |
| Is the control valve big enough? | `mcp__pes__size_control_valve` | Pass the installed `ratedCv` and **all** operating cases (min / normal / max) in one call; read travel % per case |
| Why is the dP so high? | `mcp__pes__rate_pipe_pressure_drop` | One segment at a time; read the per-cause breakdown to see whether it is friction, fittings or static head |
| Is the separator still knocking droplets out? | `mcp__pes__size_separator` | Pass the installed `vesselID` and the new gas rate; the gas-capacity check is the answer |
| Is the existing PSV still adequate? | `mcp__pes__size_relief_valve` | Recompute the required area at the new relief load, compare against the **installed** orifice area, not the next standard size up |
| How much heat is being lost? | `mcp__pes__rate_pipe_heat_loss`, `rate_tank_heat_loss`, `rate_horizontal_tank_heat_loss` | Outlet temperature, cooling rate degC/hr, time to ambient |
| A property you don't have | `mcp__pes__estimate_fluid_properties` | Single-phase at T/P; it does **not** flash |

Nothing rates a compressor, column, reactor or fired heater. Say so rather than
substituting a sizing calculation and calling it a rating.

## 3. Unit traps specific to these tools

The shared sizing traps are in `${CLAUDE_PLUGIN_ROOT}/skills/quick-size/SKILL.md`
section 3 — read it. The rating tools add their own, and they disagree with the
sizing tools:

- `rate_pipe_pressure_drop` — **full SI**: metres, kg/s, **kelvin**, **pascals
  absolute**. Not the kPa/degC convention the sizing tools use. `direction:
  "forward"` means `pressure` is the inlet; `"backward"` means it is the outlet
  and the tool solves for the inlet you'd need.
- `rate_pipe_heat_loss` and the tank heat-loss tools — diameters and thicknesses
  in **mm**, flow in **kg/h**, temperatures in **degC**, viscosity in Pa.s.
- `size_control_valve` — `valve.unit_system` picks the system. Choose one and
  express **every** number in it. Mixing bar into a `metric_kpa` call produces a
  confident, wrong Cv.

Two engine defects to work around, both real and both ported deliberately:

- `rate_pipe_heat_loss` on a **rectangular or square duct with `side_b`
  omitted** divides an already-converted dimension by 1000 a second time. The
  duct comes out near-zero and the heat loss is materially wrong. Always pass
  `side_b` explicitly, and tell the user if they asked for a duct without one.
- `rate_tank_heat_loss` treats the **roof and floor as uninsulated** even when
  the wall carries insulation. On a well-insulated tank that is most of the
  remaining loss — say so rather than presenting the total as if the whole
  envelope were modelled.

## 4. What the tools will not tell you

`rate_pipe_pressure_drop` returns erosional velocity (API RP 14E) and Mach
number at both ends, **and does not flag either**. Make the comparison yourself,
every time, and state it:

- outlet velocity vs `erosionalVelocityMs`
- Mach vs ~0.3 for compressible service

A line that meets its dP target while running above erosional velocity is not a
pass. Similarly, `size_control_valve` reports cavitation sigma and choked flow
in `detail` — a valve that makes the Cv but cavitates is a failed rating.

## 5. Fouling is usually the answer

When something "used to work and now doesn't", rate it twice — clean and at the
stated fouling — and show both. If the clean case makes duty and the fouled case
does not, the finding is not "the exchanger is undersized"; it is "you are
fouling faster than the design allowance", which is a completely different
action. If no fouling resistance is available, say what you assumed and how
sensitive the verdict is to it.

## 6. Answer format

- **Verdict** first, one line: adequate / marginal / inadequate, at what
  condition.
- **The margin** — over-surface %, travel %, NPSHa minus NPSHr, capacity vs
  required. A number, not an adjective.
- **What runs out first** — the limiting mechanism. "Adequate on area, limited
  by tube-side dP at 1.8 bar against a 1.0 bar allowance" is the useful answer;
  "adequate" alone is not.
- **Basis** — as-built inputs used, which were assumed, the `references` and
  `equations` the tool returned.
- **Sensitivity** — the one input that would flip the verdict. On a rating this
  is nearly always fouling, ambient, or an assumed as-built dimension.

## 7. Rules

- Never apply a design margin to a rating result.
- `mode: "rating"` on the exchanger is Kern: shell-side dP is over-predicted
  (~1.6-2.6x in gas service) and U is within roughly 40%. A rating that fails
  **only** on shell dP, by less than that band, is "inconclusive — needs a
  rigorous method", not "fails".
- A PES `status: "error"` still returns numbers, and the heat-loss tools return
  a **zeroed** summary on error. Read `warnings` before reporting anything.
- `size_control_valve` intercepts steam, two-phase, slurry and non-Newtonian
  service and returns a warning rather than a fabricated Cv. Pass that on; do
  not substitute the liquid path.
- Travel above 100% on any case is an undersized valve for that case, and comes
  back as `status: "error"` with results attached. Report which case.
- If the item has no rating path in PES or the engine, say the rating cannot be
  done here and name what it would need. Do not improvise one from a sizing
  correlation.
