---
description: Start a new process design run from a problem statement
argument-hint: <problem statement>
---

Start a new process design run for: **$ARGUMENTS**

Follow the orchestrator methodology in `${CLAUDE_PLUGIN_ROOT}/CLAUDE.md`:

1. Determine the next sequence number — the lowest unused 4-digit prefix in `runs/`.
2. Derive a lowercase-hyphenated project name (<=50 chars) from the brief.
3. Create the run folder structure under `runs/{NNNN}-{name}/` (all phase folders + `_shared`, `_output`).
4. Write initial `_shared/context.json` (status `active`, current_phase `00_requirements`, gate_state gate1 `pending`) and an empty `_shared/execution_log.jsonl`. Normalize with `${CLAUDE_PLUGIN_ROOT}/engine/scripts/update_context.py` if available.
5. Spawn `requirements-specialist` via the Task tool, passing the absolute `project_folder` path and the problem statement.
6. After it returns, verify outputs with `${CLAUDE_PLUGIN_ROOT}/engine/scripts/validate_outputs.py "<PROJECT_DIR>" 00_requirements`, then continue the loop toward Gate 1.
7. Report the run folder path and the first phase result.
