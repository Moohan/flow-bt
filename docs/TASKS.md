# Research and development priorities

Status: 11 December 2026, based on the pushed repository. The prior
[historical board](https://github.com/Moohan/flow-bt/blob/935f6b864d91e06cfc05d1db621fa02a9db5783c/docs/TASKS.md)
and [dead-end register](research/dead-ends.md) preserve earlier experiments.
Task IDs below are current work packages, not a promise that similarly
numbered local Cline experiments did the same work.

## Demonstrated baseline

| ID | Outcome |
|---|---|
| R1/R2 | GATT and live COMMAND readings demonstrated in historical hardware captures |
| R3/R13/C7 | Fresh time sync and history initiation demonstrated, 540 bytes captured; completeness unknown |
| C1–C9, PRs #12–28 | Existing Python client, offline tests, CI and consolidated research; see source and current checks |

## Actionable queue

| ID | Task | Status | Role / dependency and acceptance |
|---|---|---|---|
| Q1 | Reconcile later local evidence | open | researcher, offline: inventory local commits and ignored logs; compare any later R14–R17/C14 or APK/Ghidra work against canonical sources; promote only sanitized verifiable findings. If unavailable, report and move on. |
| Q2 | Ordered characteristic-tagged replay | open | coder, offline: extend replay format compatibly; preserve order across COMMAND/DATA, writes, notification identity and partial/short events; tests for mixed channels and legacy fixtures. |
| Q3 | Byte-accounting framing analysis | open | researcher then coder, offline: independent candidate layouts across multiple fixtures; explicit gaps, overlaps, ambiguity and raw offsets. Do not silently filter outliers or assume 13-byte framing. |
| Q4 | Cursor/progress investigation | open | researcher, offline first: examine R10 ordered command parameters and locally available app analysis; test possible relationships across captures, not one fitted example; an ACK alone is insufficient. No guessed device writes. |
| Q5 | Current hardware baseline | open | researcher, known-sequence permission required: validate consolidated probe with actual device, compare raw counts and channel labels to R13/C7. Preserve logs; no new command experiments. |
| Q6 | Verified record framing and channel/unit mapping | open | researcher, Q3 + independent anchors: compare official export/app values and live timestamps if available; unconfirmed types remain unmapped. Phone-dependent work may be deferred. |
| Q7 | Pagination and completion validation | open | researcher, Q4 + controlled hardware approval: establish cursor source, reproducible page advancement, duplicates/gaps, completion and retention. Require proof of actual new data, not acceptance of a command. |
| Q8 | Transport/reconnect and stable API | open | coder, offline first: edge cases, immutable raw download, cancellation and partial history semantics; avoid claiming full export. Real adapter follow-up separately. |
| Q9 | Timezone/freshness/adapter differences | open | researcher: compare when local time differs from UTC; ablations unrun and need explicit permission; no mandatory pairing or freshness limit claims. |
| Q10 | Home Assistant integration readiness | open | coder: only after reliable core and supported public API; define dependency boundary and fixtures, no premature integration or release. |

Q1 may be completed only for evidence actually accessible. Q2–Q4 and Q8
can proceed independently of the phone/device. Q5–Q7 and Q9 need
appropriate permissions and/or real hardware. Never mark the entire
protocol solved on completion of an offline subtask. Split tasks into
smaller reviewed increments if needed; keep stable IDs and record evidence
references and remaining blockers in this board.

Historical leads to check, not facts to implement: later local work may
have proposed record-channel mappings, successful cursor acknowledgements
and a CRC32 relationship. Reconcile original local evidence before using
them; do not treat an acknowledgement or a fitted checksum as proof.
