---
description: Show status of process design runs
argument-hint: [NNNN | all]
---

Show status for: **$ARGUMENTS** (default: all).

Read `_shared/context.json` for each matching run under `runs/` and print a compact table:
`run | status | current_phase | phases_completed | gate1 | gate2 | updated_at`.
If a specific NNNN is given, also list the phase folders present and any `*_CHECKPOINT.json` statuses.
