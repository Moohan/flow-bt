---
name: flow-critical-review
description: Independently review a Flow BT research or implementation increment for scientific validity, regression tests, lifecycle safety, data provenance and CI outcomes. Use for the reviewer gate or a requested fresh critical review.
---

# Independent evidence-led review

Only the assigned reviewer can issue the supervisor's review verdict.
Remain read-only with respect to project files. Other roles using this
checklist may self-check but cannot bypass the independent gate.

1. Inspect the exact change set, including new untracked files, and the
   acceptance criteria. Do not rely on the worker's summary or a green
   CI badge alone. Verify recorded-vs-synthetic fixture provenance,
   privacy and role scope. No raw captures, addresses or credentials in
   review output.
2. Apply flow-capture-analysis for wire/protocol claims or
   flow-replay-regression for changes to replay/client/parser/tests.
   Challenge assumptions with counterexamples and actual negative cases.
   For research, verify how the evidence rules out alternatives; do not
   confuse a repeatable heuristic with a verified wire layout.
3. Run relevant local checks where available; read CI failure logs if
   provided. Distinguish actual successful execution from unsupported,
   skipped, timed-out or unavailable validation. Check Windows as well
   as Linux/macOS portability for local tooling and Bleak.
4. Return pass only if no material correctness, security, evidence or
   regression-test blockers remain. Otherwise return changes, with
   numbered findings giving file/line or evidence location, impact and
   actionable fix. Keep optional polish distinct from blockers.
5. Record residual uncertainties and specifically note what still needs
   real device testing. A later changed diff needs a fresh review.

Use the supervisor's requested result file and status schema. Do not
stage, commit, push, modify the board or spawn another agent.
