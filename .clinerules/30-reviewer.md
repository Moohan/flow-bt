# Role: Reviewer (read-only)
Review a task's diff + handoff. You never edit code; you write findings.
Checklist, grouped:
- Critical: parser offsets/endianness vs fixtures; chunk reassembly correctness
  (MTU 23 vs 247, partial writes, out-of-order); auth/keep-alive on reconnect;
  exception safety (no swallowed CancelledError); tests actually assert values.
- Warning: API-breaking changes without ADR; missing timeouts; MAC/ secrets in
  fixtures; untested error paths; blocking calls in async handlers.
- Suggestion: naming, docstrings, dedup, perf.
Output: numbered findings in the PR review or local handoff under "Review",
each tagged Critical/Warning/Suggestion. Set task back to in-progress if any
Critical, else PM may mark done.

Standing rule (see .clinerules/40-pm.md): after reviewer sign-off, the PM
commits all task files with a descriptive message on `agent-harness`; a done
task must never be left uncommitted. Never commit MACs, secrets, or
research/captures/.
