# CI policy

## Least privilege

Workflows default to read-only GitHub permissions. Additional permissions are granted only to jobs that need them. OIDC authenticates Codecov uploads and Scorecard publication without stored upload tokens. Pull request checks receive no deployment credentials and do not execute contribution code through `pull_request_target`.

## Validation and reporting

Application checks enforce lint, types, tests, coverage floors, and frontend builds. OSV gates dependency vulnerabilities; CodeQL and zizmor report security findings for code-scanning enforcement. Fuzz tests fail on crashes or invariant violations. Scheduled scans reassess the repository between code changes. Scorecard results and Codecov comparisons are informational.

## Dependency and exception policy

External actions and reusable workflows are pinned to full commit SHAs. Dependabot checks daily with a seven-day cooldown for routine updates; security updates are exempt. Maintainers review dependency changes and CI results before merging, including nested actions when replacing reusable workflows.

Scanner suppressions must document their scope, rationale, and conditions for review.

See [maintenance](MAINTENANCE.md) for service configuration and required checks, and [Contributing](../CONTRIBUTING.md#check-changes) for local checks.
