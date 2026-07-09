---
description: Resume an interrupted process design run
argument-hint: <NNNN>
---

Resume run **$ARGUMENTS**.

1. Read `runs/$ARGUMENTS-*/_shared/context.json`.
2. Read all phase `*_CHECKPOINT.json` files in order; find the first phase that is missing its checkpoint or has status `yielding`/`error`/`blocked`.
3. Rebuild state from existing files — do NOT re-run phases whose checkpoint is `complete`.
4. If stopped at a gate, re-present the gate request and wait.
5. Otherwise validate phase entry and spawn the next phase's specialist, then continue the orchestration loop.
