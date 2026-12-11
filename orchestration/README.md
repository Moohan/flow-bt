# Cline + LiteLLM coding harness

## Why serial sessions

The old SDK launcher assumed a team API and automatic role routing that were
not verified. Cline one-shot/YOLO mode can disable team spawning. Use the
installed CLI with explicitly assigned roles instead; no SDK or extra service
is needed. The four roles are routed to existing LiteLLM aliases:

| Phase | Model alias | Scope |
|---|---|---|
| Plan and finalise | agent-pm | task selection / board |
| Research | agent-researcher | evidence, tools, approved hardware |
| Implement | agent-coder | offline code and tests |
| Independent review | agent-reviewer | actual diff and findings |

The router (maintained separately on the OptiPlex) owns deployment ranking,
quota handling, timeouts and fallback. Do not hardcode individual providers,
model names, keys, or proxy configuration in this repository. Cline must
already have its OpenAI-compatible provider configured to the correct LiteLLM
endpoint (check with `cline auth` interactively and `cline --version`).
Verify the four aliases in the router before unattended use. The supervisor
does not inspect credentials, mutate Cline settings or call providers directly.
Cline CLI 3.0.75 previously used `--act --auto-approve true`; confirm
`--provider`, `--model`, `--timeout` and `--json` in your installed version.
See [Cline CLI reference](https://docs.cline.bot/cli/cli-reference)
and [upstream CLI README](https://github.com/cline/cline/tree/main/apps/cli).

## Task-specific skills

The version-controlled project skills under .cline/skills/ provide
repeatable procedures without loading all research instructions into
each session. See [Cline skills documentation](https://docs.cline.bot/customization/skills).

| Skill | Typical tasks |
|---|---|
| flow-evidence-reconciliation | Q1 and contradictory local findings |
| flow-capture-analysis | Q3/Q4/Q6, framing, cursor and channel analysis |
| flow-replay-regression | Q2/Q8, parser/replay/client changes |
| flow-hardware-probe | Q5 and explicitly approved positive controls |
| flow-critical-review | Independent review gate |

Check discovery with `cline config skills` on CLI versions that support it.
If automatic activation is unavailable, role briefs direct agents to read
the relevant SKILL.md explicitly. Skills are procedural guidance, not an
execution sandbox or permission grant. Keep shared rules authoritative;
do not duplicate role prompts or canonical evidence inside skills.

There is no need to install additional skills packages, MCP servers or
hooks for this workflow. The existing supervisor runs the review and
checks, and the maintained Python tools handle capture analysis locally.
Treat logs, ignored captures and provider configuration as sensitive;
avoid sending them wholesale to the router.

## Safe start on Windows

First reconcile local work: inspect `git status`, recent commits, and any
unpushed research logs. The remote does not contain all later local
experiments. Do not overwrite the local checkout or force-pull to match it.

On a clean dedicated local branch containing the reviewed harness:

```powershell
python -m pip install -e ".[dev]"
python -m orchestration.run --help
python -m orchestration.run --cycles 1
```

The default is offline and leaves reviewed edits uncommitted for inspection.
To allow unattended **local** commits of reviewed increments:

```powershell
python -m orchestration.run --cycles 6 --timeout 1800 --commit
```

No push, merge, release, branch switching or destructive Git cleanup. Each
cycle plans one scoped task, runs its assigned worker, obtains an independent
review (one bounded correction round if needed), runs real Ruff/mypy/pytest,
then finalises the board. Only the supervisor stages and commits if enabled.
These are cooperative role restrictions and Git checks, **not** a security
sandbox: Cline auto-approval permits local tool execution. Use a trusted
workspace and router, and don't run concurrent Cline sessions against it.

Hardware is off by default. Explicitly allow read-only or the documented
positive-control/live sequence, only when the adapter is attached and the
phone has released the sensor:

```powershell
python -m orchestration.run --cycles 1 --hardware read-only
python -m orchestration.run --cycles 1 --hardware known-sequence
```

The second mode can change device time/download state; only use with explicit
permission. No novel device writes, phone manipulation, pairing, guessed
cursor commands or automatic ablations. Hardware worker failures are not
automatically rerun. A missing sensor or phone blocks that experiment, not
independent offline tasks.

## Failure handling

Each session gets a unique result file and transcript under ignored
`.harness/<run-id>/`. Success requires exit code zero **and** a valid
structured result. A failed/missing-result session may retry the same alias
once if no project edits remain and the phase is offline. No unbounded
retry loops, no provider bypass, no assertion of successful scientific work
from a model's final message alone. Unreviewed edits, changes to HEAD/index,
unexpected paths, failed checks or remaining review blockers halt the run
without resetting the workspace. A clean blocked task can move to another
task; attempted IDs are excluded in that run.

Inspect the local logs before sharing: they may contain sensitive material.
The lock prevents another supervisor process on the same checkout; if a
process was killed and the lock remains, verify no Cline/hardware process is
still running before removing it. CLI timeouts and the outer watchdog are
separate from LiteLLM provider and stream timeouts; use the router logs to
diagnose quota/fallback issues, not repeated BLE experiments.

## Manual mode

Run a single Cline role on the existing configured provider, for example:

```powershell
cline --act --auto-approve true --provider openai-compatible --model agent-researcher "Read orchestration/roles/researcher.md and docs/TASKS.md. Work on Q1 offline only. Report evidence and blockers; do not commit."
```

Then route a fresh reviewer session through `agent-reviewer`. Use the role
briefs and canonical docs; no new dispatch file for each experiment.

## Local validation

```powershell
python -m ruff check src tests research orchestration
python -m mypy src tests research orchestration --ignore-missing-imports
python -m pytest -q
```

The launcher is testable without Cline, LiteLLM or BLE. Actual Cline invocation,
provider failover, local artifacts and device availability require a local
smoke test; CI does not make external model calls or run hardware probes.
