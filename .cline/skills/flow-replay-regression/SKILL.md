---
name: flow-replay-regression
description: Build or review deterministic Flow BT parser, replay, async transport and public API regression tests. Use for Q2, Q8, recorded fixtures, mixed characteristic order, partial history or cancellation.
---

# Replay-first implementation and regression testing

Read the coder/reviewer role brief and relevant evidence. No physical BLE,
ADB or phone access. The shipped library must remain usable without the
research utilities.

1. Inspect tests/replay/fixture_loader.py, tests/replay/bleak_replay.py
   and the existing tests before changing the format. Keep legacy
   fixtures readable and captured files immutable. Add clearly labelled
   synthetic fixtures for edge cases; never present them as captures.
2. Where relevant, preserve ordered DATA/COMMAND events, writes, raw
   bytes, timestamps, lengths and connection/subscription identity.
   Do not discard short or live-shaped history fragments. Do not invent
   sequence markers, completeness guarantees or record type mappings.
3. Assert exact bytes, offsets, characteristic routing and event ordering
   rather than only counts or successful function calls. Include failure
   paths: write errors, missing subscriptions, timeouts, disconnect,
   cancellation, late/stale events and callback exceptions as appropriate.
   Keep tests deterministic; synchronise with events or bounded waits.
4. Preserve public API compatibility and the explicit HistoryDownload
   termination reasons. Separate transport recovery from unverified
   history pagination; never treat silence as complete data.
5. Run focused tests first, then the shared validation commands in
   orchestration/README.md. Review the actual diff and test outcomes;
   record real results and unresolved hardware validation.

Do not expand scope to speculative protocol fixes. A reviewer using this
skill remains read-only and reports findings rather than modifying files.
