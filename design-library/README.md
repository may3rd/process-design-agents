# Design Library — Practical Customer Designs

Curated collection of proven process designs used by Maetee's customers. Serves as a reference for new projects, providing realistic starting points, typical parameters, and lessons learned.

## Structure

- `petrochemical/` — Cracking, reforming, alkylation
- `refining/` — Distillation, hydrotreating, reforming  
- `polymer/` — Polymerization, extrusion, compounding
- `utility/` — Steam, cooling water, power generation
- `carbon-capture/` — VPSA, absorption, membranes
- `separation/` — Distillation, extraction, adsorption
- `heat-transfer/` — Heat exchangers, furnaces, boilers

## File Format

Each design is a Markdown file with YAML frontmatter for metadata:

```yaml
---
design_id: VPSA-CO2-001
customer: "[Anonymized]"
industry: Carbon Capture
application: CO₂ capture from flue gas
technology: VPSA with MIL-160(Al)
project_date: 2026-03-16
capacity: 62.5 m³/h feed
key_equipment: 
  - VPSA vessels (3 beds)
  - Feed compressor
  - Vacuum pump
  - Product compressor
design_parameters:
  feed_temperature: 400°C
  feed_pressure: 0 barg
  co2_concentration: 6%
  recovery: 90%
  purity: 95%
assumptions:
  - Feed dried to <30 ppm H₂O
  - SOx/NOx polished to <10 ppm
  - Containerized system
lessons_learned:
  - MIL-160 adsorbent sensitive to moisture
  - Hastelloy required for acid dew point protection
  - Cost exceeded initial estimate by 2.9×
cost_data:
  capex_thb: 43,120,000
  opex_annual_thb: 1,895,000
  cost_drivers: Hastelloy cooler, valves, adsorbent
tags:
  - vpsa
  - carbon-capture
  - adsorption
  - modular
---
```

## How to Use

### For Concept Researchers:
1. Search library by technology, capacity, or application
2. Adapt parameters for new project requirements
3. Note lessons learned to avoid repeating mistakes
4. Use cost data for preliminary estimates

### For Design Basis Analysts:
1. Reference typical design parameters
2. Check typical assumptions and constraints
3. Review material selection patterns

### For Equipment Sizing Specialists:
1. Reference equipment sizing approaches
2. Check typical safety margins
3. Review common design challenges

## Adding New Designs

After successful project completion:
1. Anonymize customer details
2. Extract key design parameters
3. Document assumptions and constraints
4. Note lessons learned (what worked, what didn't)
5. Include cost data if available
6. Add relevant tags for searchability

## Quality Control

- Designs must be from actual customer projects
- Parameters must be realistic and verified
- Lessons learned must be specific and actionable
- Cost data should include context (year, location, scope)