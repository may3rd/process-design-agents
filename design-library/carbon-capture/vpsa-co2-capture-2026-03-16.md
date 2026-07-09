---
design_id: VPSA-CO2-001
customer: "Thai Industrial Plant"
industry: Carbon Capture
application: CO₂ capture from flue gas for utilization
technology: VPSA with MIL-160(Al) adsorbent
project_date: 2026-03-16
capacity: 62.5 m³/h flue gas (79.1 kg/h)
key_equipment:
  - VPSA adsorption vessels (3 beds)
  - Feed gas compressor (multi-stage)
  - Vacuum pump (liquid ring)
  - Product CO₂ compressor (reciprocating)
  - Shell & tube heat exchangers (Hastelloy tubes)
  - SOx/NOx wet scrubber (NaClO₂)
  - TSA feed dryers
design_parameters:
  feed_temperature: 400°C
  feed_pressure: 0 barg (atmospheric)
  co2_concentration: 6%
  adsorption_pressure: 5 barg
  desorption_pressure: 0.1 barg (vacuum)
  recovery_target: 90%
  purity_target: 95%
  bed_diameter: 300 mm
  bed_height: 450 mm
  adsorbent_inventory: 36 kg MIL-160(Al)
assumptions:
  - Feed dried to <30 ppm H₂O (critical for MIL-160)
  - SOx/NOx polished to <10 ppm before adsorption
  - No liquid condensation in pre-treatment
  - 40-foot container footprint constraint
  - Zero liquid discharge requirement
constraints:
  - Container dimensions: 12.2m × 2.4m × 2.6m
  - Available cooling water: 32°C supply
  - Electrical supply: 380V/3ph/50Hz
  - Ambient temperature: up to 40°C
lessons_learned:
  - MIL-160 adsorbent highly sensitive to moisture — feed drying critical
  - Acid dew point in cooler requires Hastelloy or coated CS
  - Container heat management challenging — need forced ventilation
  - Adsorbent cost significant portion of CapEx
  - NaClO₂ supply chain limited in Thailand
cost_data:
  capex_thb: 43,120,000
  opex_annual_thb: 1,895,000
  cost_drivers: Hastelloy heat exchanger, valves/instrumentation, adsorbent
  note: "Cost 2.9× higher than initial 15M THB target"
tags:
  - vpsa
  - carbon-capture
  - adsorption
  - modular
  - containerized
  - mil-160
---

# VPSA CO₂ Capture System — Design Summary

## Overview
Modular VPSA system for capturing CO₂ from 62.5 m³/h flue gas at 6% concentration. Designed for containerized deployment at an industrial plant in Thailand. System achieves 90% recovery at >95% purity using MIL-160(Al) adsorbent in a 3-bed, 6-step dual reflux cycle.

## Process Flow
1. **Pre-treatment:** 400°C flue gas cooled to 50°C → particulate filtration → SOx/NOx wet scrubbing → compression to 6 barg → after-cooling → KO drum → TSA drying to <30 ppm H₂O
2. **VPSA Section:** 3-bed adsorption at 5 barg, vacuum desorption at 0.1 barg, 6-step cycle with heavy reflux
3. **Product Handling:** CO₂-rich gas compressed to 40 barg for utilization/storage

## Key Design Decisions
- **VPSA over MEA:** Lower energy, no solvent losses, compact footprint
- **MIL-160 over zeolite:** Higher CO₂/N₂ selectivity at operating pressures
- **3-bed configuration:** Allows continuous operation with 15-minute cycles
- **Hastelloy tubes in primary cooler:** Protection against acid dew point corrosion
- **Liquid ring vacuum pump:** Handles wet gas, reliable for continuous operation

## Performance
- **Capacity:** 6.85 kg/h CO₂ product (90% recovery from feed)
- **Purity:** 95% CO₂ (achievable)
- **Energy:** ~8 kW total (compression dominated)
- **Footprint:** Fits 40-foot container with maintenance access
- **Availability:** >95% (dual dryers, redundant instruments)

## Challenges & Solutions
1. **Acid dew point in cooler:** SOx + H₂O → sulfuric acid at <150°C. **Solution:** Hastelloy tubes, temperature control >50°C.
2. **Adsorbent moisture sensitivity:** MIL-160 performance degrades with water. **Solution:** TSA dryers to <30 ppm, moisture monitors.
3. **Container heat buildup:** Compressor heat in confined space. **Solution:** Forced ventilation, insulation, air-cooled exchangers.
4. **Cost overrun:** Initial 15M THB target vs 43M THB actual. **Root cause:** Material upgrades (Hastelloy), valve/instrumentation costs, adsorbent price.

## Recommendations for Future Projects
1. **Consider coated carbon steel** instead of Hastelloy if acid concentration is low
2. **Evaluate alternative adsorbents** with lower moisture sensitivity
3. **Size for higher capacity** to improve economics (scale helps)
4. **Localize supply chain** for chemicals and adsorbent
5. **Include detailed HAZOP** early — safety systems added significant cost

## References
- `state/vpsa-cc-test/report.md` — Full design report
- MIL-160(Al) vendor data sheets
- ASME Section VIII, B31.3 design codes
- NaClO₂ scrubbing technical papers

---

*Based on Process Design Orchestrator test run, March 2026*