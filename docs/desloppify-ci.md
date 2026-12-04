# Desloppify in CI

The separate Desloppify workflow runs a full-project Python mechanical scan on
pull requests, pushes to main or agent-harness, and manual dispatches. It uses
the upstream CI profile: no LLM credentials, subjective review, autofix, badge
generation or repository writes are needed.

A low absolute score does not fail the workflow. On PRs, the same scanner
version scans the exact base commit in a fresh checkout, and a decrease of
more than one objective point fails the check. Tool failures also fail the job. Each run uploads a JSON snapshot for 30 days. Compare
snapshots using the same scanner version and scan scope; clean CI state does
not contain locally accumulated subjective assessments or triage decisions.

Run locally from the repository root:

```sh
python -m pip install -r requirements-ci.txt
python -m pip install -e ".[dev]"
desloppify --lang python scan --path . --profile ci --no-badge
desloppify --lang python status --json
```

The root scan includes the experimental Python research scripts as well as
library code and tests. Findings in exploratory scripts require judgement;
do not delete or rewrite hardware evidence solely to improve a score.
Do not compare it directly to a full subjective local score.

See [upstream CI documentation](https://github.com/peteromallet/desloppify#ci).
