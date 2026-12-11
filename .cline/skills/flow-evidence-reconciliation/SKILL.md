---
name: flow-evidence-reconciliation
description: Reconcile local Cline research, unpushed commits, historical captures, APK analysis and canonical Flow 2 evidence before repeating an experiment. Use for Q1, contradictory observations or research handoffs.
---

# Reconcile evidence before repeating work

Read the assigned role and hardware permission first. This is an offline
procedure; it does not authorise BLE, ADB, phone changes or Git mutations.

1. Read docs/TASKS.md, docs/research/evidence.md and dead-ends.md. Locate
   the exact observation to reconcile, not merely its historical task ID.
2. Inspect `git status --short`, recent `git log --oneline`, and local
   branch history. Inventory local ignored captures by filename, size and
   date without dumping contents. Do not pull, reset, switch or publish.
3. Use research/README.md and the maintained analysis commands to obtain
   bounded, anonymised summaries. Do not send raw HCI dumps, private
   addresses, secrets, unrelated device traffic or full transcripts to
   the model or external services. Prefer local deterministic analysis.
4. Check observation provenance (capture, session, characteristic, exact
   command order, relevant offsets). Distinguish a reported experiment
   from a verified artifact; check whether the result supersedes or merely
   repeats a known negative result. Later local research is not confirmed
   solely by a task title or completion claim.
5. Update the relevant canonical section with evidence, confidence,
   confounders and limitations. Link to the dead-end register when an
   explanation is contradicted. If evidence is inaccessible, record the
   missing artifact and defer; do not reconstruct plausible bytes.
6. Promote only necessary sanitised new fixtures, without editing existing
   captured fixtures. The reviewer must be able to reproduce the claim
   from the recorded evidence or see an explicit local-only limitation.

Outcome: a compact list of verified additions, superseded hypotheses,
unresolved contradictions and next experiment. Use the supervisor's
requested result schema, not a new handoff format.
