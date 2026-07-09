---
description: Record a gate decision and continue the run
argument-hint: <NNNN> <DECISION> [notes]
---

Record a gate decision for run **$ARGUMENTS**.

Parse: first token = NNNN, second = decision, rest = notes.
- Gate 1 decisions: `APPROVE` | `OVERRIDE #` | `REJECT [feedback]`
- Gate 2 decisions: `PROCEED` | `REDESIGN [guidance]` | `REDUCE_SCOPE [guidance]`

Steps:
1. Validate the named gate is actually pending in `_shared/context.json`.
2. Record the decision with `${CLAUDE_PLUGIN_ROOT}/engine/scripts/resume_from_gate.py "<PROJECT_DIR>" <gate> "<DECISION>" [--selected-concept ...] [--notes ...]` (or `apply_gate_decision.py`).
3. On APPROVE/OVERRIDE/PROCEED: continue the orchestration loop into the next phase.
4. On REJECT/REDESIGN/REDUCE_SCOPE: re-spawn the appropriate specialist with the feedback.
