# Team workflow

## Roles (one Cline chat each, started with its role file)
- Researcher (10-researcher.md) — hardware experiments, protocol discovery, fixtures
- Coder (20-coder.md) — implements package code + tests from fixtures
- Reviewer (30-reviewer.md) — read-only review gate before any task is "done"
- PM (40-pm.md) — owns docs/TASKS.md, sequences work, writes handoff missions

## Task board: docs/TASKS.md
Table columns: ID   Task | Role | Status | Notes. Statuses: todo / in-progress / blocked / in-review / done.
PM updates it at the start and end of every session. Everyone else only moves
their own tasks, and only todo->in-progress->in-review.

## Handoffs
Update canonical docs/research/ references, evidence index and dead-end register.
Each task requires an evidence-linked review record (in its PR or a short
handoff when working locally). Record the decision on the task board; do not
duplicate canonical findings or leave obsolete plans as active instructions.

## Research artifacts
Raw BLE captures go to ignored research/captures/. Sanitised reviewed fixtures
belong in tests/fixtures/*.hex. The current hex format is DATA-only for
history (legacy live fixtures may hold COMMAND readings); it cannot represent
interleaved characteristic-labelled events. Preserve the full ordered raw log
and derive separate replay fixtures. Do not silently merge channels. Research scripts live in research/ (never in src/).

## Definition of done for a task
Code: tests pass from fixtures only, `ruff check` + `mypy` clean.
Research: reproducible script + recorded evidence + written findings.
Every task additionally requires a reviewer pass (Critical findings must be fixed).

## Dispatch protocol (single-chat reality)
- James dispatches one Cline chat at a time with a task prompt.
- Every dispatched prompt names the role to play. The FIRST action in any
  session is to read .clinerules/00-project.md, 01-workflow.md, and the
  named role file, then act strictly within that role.
- If a task needs more than one role, finish the first role completely
  (handoff written, task in-review) before switching, and do the reviewer
  pass last, reading 30-reviewer.md at that point.
- Do not re-explore the directory structure at session start: 00-project.md
  describes it (src/flow_bt package, tests/ + tests/replay/, research/
  scripts, research/captures/ gitignored evidence, docs/).

## Task completion integrity (HARD RULES — overrides any instruction to keep going)
- Mark a task completed ONLY if ALL three are true:
  1. The teammate run for it finished with status completed.
  2. The deliverable files exist on disk (verify with read_files or ls — never assume).
  3. The reviewer teammate has signed off in the task notes.
- If a run fails (model error, rate limit, timeout): set the task to `blocked` with
  the error text, tell the user, and stop. `blocked` is a VALID and expected end state.
- NEVER fabricate handoffs, findings, fixtures or "representative" documentation.
  If work did not happen, write "not done — blocked by <reason>" instead.
- Do not treat board completeness as a goal. Truthfulness > progress.
