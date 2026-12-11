---
name: flow-capture-analysis
description: Analyse Flow 2 BLE ATT captures and history record candidates, including AUTH time values, R10 cursor and progress parameters, byte accounting, framing ambiguity and channel mapping. Use for Q3, Q4, Q6 or review of protocol evidence.
---

# Analyse captures without inventing protocol semantics

This is offline analysis. Read docs/research/protocol.md,
history-record-layout.md, auth-value-structure.md, dead-ends.md and
research/README.md. Reuse the maintained tools:

```powershell
python -m research.auth_timestamp_rederivation
python -m research.audit_history --channels
python -m research.capture_analysis --help
```

- First establish capture layout, connection lifetime, handle-to-UUID
  mapping and packet-length consistency. For local btsnoop files use the
  explicit format and connection options; use a bounded interval for
  exports and Nov 9. Retain original bytes; do not equate ACL fragments
  with complete ATT values. Summarise locally rather than dumping raw logs.
- Separate COMMAND writes, COMMAND indications and DATA notifications.
  Preserve ordering, timestamps, partial packets and offsets. An accepted
  write or status hint is not proof of a history page.
- Compare candidate framing across independent captures. Account for every
  byte as accepted, ambiguous, overlapping or unassigned. Use fixed
  timestamp bounds for regression analysis, and distinguish parser
  outputs from independently measured ground truth. Do not filter
  candidates solely for unusual magnitudes or timestamp order.
- For 06 parameters and 05 indications, test competing hypotheses on
  held-out sessions, report exact matches and contradictions, and avoid
  claiming derivation from a fitted checksum or an ACK alone. Never
  synthesise or transmit a new command from this analysis.
- For record-channel mapping, require independent anchors such as an
  official export matched by time and corroborating measurements.
  Leave ambiguous types and units explicitly unknown.

Record the command run, artifact identity, relevant sanitized excerpts,
counts, competing interpretations and what would falsify each hypothesis.
No new hardware work is authorised by this skill.
