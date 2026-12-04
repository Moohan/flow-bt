# CI checks

- Linux Python 3.11–3.14, Windows/macOS Python 3.14: Ruff, Mypy, replay/unit
  tests and statement/branch coverage. Linux 3.11 validates the distributions
  and installs the wheel in isolation. A separate Linux 3.11 job pins Bleak
  0.19.0, the declared minimum; update that pin if the metadata floor changes.
- PR coverage: compare statement and branch rates with the exact base commit
  on Linux Python 3.14. A decrease exceeding 2 percentage points in either
  metric fails. No absolute coverage threshold.
- Desloppify: same-version objective score compared with exact PR base; a
  decrease exceeding 1 point fails. No subjective score gate.
- pip-audit: audit the resolved runtime, dev and scanner environments
  separately, excluding the unpublished editable project. The audit upgrades
  the bootstrap setuptools to the security-fixed minimum. Known vulnerabilities
  or failed audits fail the job. No blanket vulnerability exceptions.
- CodeQL: Python and GitHub Actions static security analysis; alerts are
  retained as SARIF artifacts. GitHub's existing default CodeQL setup rejects
  uploads from advanced configurations, so the explicit per-PR workflow does
  not upload to the Security tab. To switch to advanced upload, disable default
  setup in repository settings and restore security-events: write and normal
  upload behaviour. Alert-based merge restrictions require repository rules.

All checks are hardware-free. Scheduled workflows only run once the workflow
files are on the default branch (currently main); until then use PRs/pushes or
manual dispatch where available. Dependabot version updates target agent-harness.
