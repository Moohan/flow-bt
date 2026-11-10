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
Each finished task leaves docs/handoffs/<ID>.md with: what was done, evidence
(hex dumps, logs, links), files touched, open questions, suggested next tasks.

## Research artifacts
Raw BLE captures go to tests/fixtures/*.hex (one notification per line, hex) plus
notes in docs/research/. Researcher scripts live in research/ (never in src/).

## Definition of done for a task
Code: tests pass from fixtures only, `ruff check` + `mypy` clean.
Research: reproducible script + recorded evidence + written findings.
Every task additionally requires a reviewer pass (Critical findings must be fixed).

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
