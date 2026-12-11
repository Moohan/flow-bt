# Workflow: one explicitly assigned role at a time

These shared rules are loaded for every Cline session. Role briefs live in
`orchestration/roles/`, outside .clinerules so conflicting roles are not
automatically injected together. Read only the role assigned in the prompt.

## Execution

- Normal path: orchestration/run.py launches independent Cline sessions
  with the agent-pm, agent-researcher, agent-coder and agent-reviewer aliases.
  No nested delegation, team spawning, background/Zen tasks or recursive
  supervisor invocations. LiteLLM owns model routing and fallback.
- Manual Cline sessions use the same role briefs and review gates. Native
  teams are optional only if the installed version and routing are verified;
  do not assume team tools are available in one-shot/YOLO mode.
- One bounded task at a time. Read current Git status, branch, recent
  commits and evidence. Never reset, clean, stash, rebase, pull, switch
  branches, push, merge or release on behalf of the user. Preserve
  pre-existing changes. Automated runs require a clean dedicated branch.
  The supervisor alone may create an explicitly enabled local commit.

## Task-specific skills

Project skills are in .cline/skills/. Use the relevant procedure when
the task matches; if skill discovery is unavailable in the CLI, read its
SKILL.md directly. Skills supplement the assigned role and hardware
ceiling, never override them. Do not install external skills or MCP
servers automatically.

## Evidence and completion

- Research records facts, inference, confidence and limitations separately.
  Keep original bytes and channel/order metadata under ignored captures.
  Derive sanitized fixtures, preserve existing recorded fixtures; do not
  rewrite them to suit a hypothesis. Update canonical research docs and
  dead-end register, not duplicate reports.
- Coder can implement transport, tests and analysis tooling from existing
  evidence before protocol research is complete. Never add guessed framing,
  units or pagination as fact. Write tests for actual claims, failures and
  cancellation. Hardware-free tests and CI must not access BLE.
- Reviewer is a fresh role-routed session; inspect actual diff, evidence and
  test results independently. A worker's self-review is not a substitute.
  Check source/fixture provenance, scope, security and regressions; fix all
  correctness or evidence blockers, re-review changed work.
- A task is done only when the deliverable exists, review has passed, checks
  have actually passed and the board reflects residual uncertainty. Distinguish
  partial/offline validation from real-hardware verification. Report concrete
  blockers, not invented results. Temporary router/CLI failures are not
  scientific conclusions or evidence of task failure.
- For an unavailable device or provider, preserve partial work and logs.
  Continue an independent offline task if safe; do not repeatedly dispatch
  the same blocked task in a run. If edits remain unreviewed, stop without
  discarding them. Do not claim that a failed process left no changes until
  checked.
