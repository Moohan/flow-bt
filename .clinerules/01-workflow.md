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
