# Current research and development priorities

Status: as of 4 December 2026, based on the pushed evidence only.
Earlier task IDs and review records are preserved in
[the historical board](https://github.com/Moohan/flow-bt/blob/935f6b864d91e06cfc05d1db621fa02a9db5783c/docs/TASKS.md).
Do not restart completed or superseded probes; consult
[failed experiments](research/dead-ends.md) first.

| ID | Task | Status | Acceptance / dependency |
|---|---|---|---|
| R1/R2 | GATT / live stream | demonstrated | Real captures; verify additional channels separately |
| R3/R13/C7 | History initialisation | demonstrated, incomplete protocol | 540 bytes in positive control and reported CLI run; no completeness claim |
| R4 | Record framing | open | Byte accounting against multiple captures, compare to official export; retain rejected/ambiguous spans |
| R14 | Map type codes to channels and units | open, hardware needed | At least two independent anchors, not magnitude alone; compare timestamped live COMMAND and app export |
| R15 | Pagination and completion | open, hardware needed | Establish cursor origin and end marker; do not guess commands |
| R16 | AUTH validation and timezone | open, hardware needed | Compare when UTC differs from local time; ablations unrun, control pending history and possible side effects |
| R17 | Ordered characteristic-tagged replay fixtures | open | Extend existing DATA-only fixture format if needed; preserve raw ordered capture, then test multi-channel events and cross-event ordering |
| R5 | Reconnect/adapter differences/retention | open, hardware needed | Record actual disconnect/reconnect, CCCD and adapter behaviour; no mandatory pairing without evidence |
| C1–C9, PRs #12–26 | Python implementation and offline tests | consolidated | Current source and CI; 130 tests, 90% combined coverage at #26, not a hardware guarantee |

Prioritise framing before assigning units. Then reproduce the positive
control on current software, compare an official export, preserve raw
characteristic-labelled events and test hypotheses across independent
captures. No hardware results may be fabricated. Keep negative outcomes
in the dead-end register, and update the canonical protocol references
rather than create redundant reports.
