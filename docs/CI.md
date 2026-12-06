# Continuous integration maintenance

This document is for maintainers responsible for CI services, repository rulesets, workflow permissions, and dependency updates. Contributor checks are described in [Contributing](../CONTRIBUTING.md#check-changes), with optional guidance for [changes affecting GitHub Actions](../CONTRIBUTING.md#optional-checks-for-github-actions-changes).

## Checks and reports

| Check | When it runs | Result |
| --- | --- | --- |
| Application CI | Pushes, pull requests, and deployment workflow calls | Lint, types, tests, coverage floors, and frontend build must pass. |
| OSV Scanner | Pull requests; full scans on `main` pushes, merge queues, manual runs, and daily at 08:29 UTC | Pull requests fail on newly introduced known vulnerabilities. Full scans fail on any known vulnerability. Incomplete scans also fail. |
| zizmor | Pull requests to `main`, `main` pushes, and manual runs | Audits workflow security and uploads SARIF to GitHub code scanning. Unparseable inputs fail the scan. |
| CodeQL | Pull requests, `main` pushes, manual runs, and Mondays at 05:17 UTC | Advanced configuration analyzes Python, JavaScript/TypeScript including Vue, and GitHub Actions using the `security-extended` query suite. Results appear in GitHub code scanning. |
| Scorecard | `main` pushes, branch protection changes, manual runs on `main`, and Tuesdays at 09:41 UTC | Repository-practice findings are retained as a SARIF artifact and uploaded to code scanning when available. There is no aggregate-score threshold or external results publication. |
| Fuzz testing | Pull requests and `main` pushes; longer campaigns on Sundays at 04:41 UTC and manual runs | Coverage-guided synthetic-input campaigns fail on crashes or invariant violations. See the [targets, reproduction commands, and corpus policy](../fuzz/README.md). |
| Codecov | At the end of successful Python 3.13 and TypeScript CI jobs for pull requests and pushes to `main` | Separate Python and TypeScript coverage reports and informational coverage changes. Local coverage floors remain enforced by CI. |

The OSV and CodeQL schedules also check for newly disclosed vulnerabilities or updated analysis rules when source code has not changed. Scanner findings require individual review; a successful scanner execution does not mean its report contains no findings. OSV explicitly gates on its vulnerability results, while zizmor, CodeQL, and Scorecard publish findings for review.

## Service configuration

GitHub code scanning is available for public repositories and for private repositories with GitHub Code Security enabled. Private repositories with that service enabled require the Actions repository variable `CODE_SCANNING_ENABLED=true`. Without access, the CodeQL workflow reports that analysis did not run and its completion check fails; OSV and Scorecard still run and retain their reports without uploading to code scanning. Public repositories enable those analyses and uploads automatically. CodeQL uses advanced setup with the committed workflow; a competing default setup should remain disabled. The zizmor workflow requires code-scanning access and uploads through `zizmorcore/zizmor-action`; it does not fall back to annotations when uploads are unavailable.

Codecov requires the [Codecov GitHub App](https://github.com/apps/codecov) to have repository access and the repository to be enabled in Codecov. Python 3.13 and TypeScript CI jobs upload their reports directly, using OIDC for same-repository runs and Codecov’s tokenless public-fork support for fork pull requests. No stored Codecov upload token is required. The action derives commit and pull request association from the triggering CI event. Uploads are skipped for pushes to other branches and deployment workflow calls. An upload failure fails its CI job; reported coverage changes remain informational. Coverage artifacts are also retained for 14 days for inspection.

Required status checks must correspond to jobs that actually run on pull requests. The application checks are named `Python 3.12 — lint, types, tests and coverage`, `Python 3.13 — lint, types, tests and coverage`, and `TypeScript and Vue — lint, types, tests, coverage and build`. The `quality / …` variants belong to the deployment workflow and must not be required for PR merging.

The scanner status checks intended for ruleset enforcement are `CodeQL scan` and `OSV scan`, with GitHub Actions as the expected source. These stable completion checks fail if a required analysis fails, is cancelled, or is unexpectedly skipped. `CodeQL scan` requires all three language analyses; `OSV scan` requires the PR differential scan or the full scan, according to the triggering event. The individual analysis jobs are diagnostic details and do not need separate required status checks. The ruleset's code-scanning requirements for `CodeQL` and `osv-scanner` enforce alert severity; CodeQL's completion check verifies successful analysis, not the absence of alerts.

The ruleset should also require `zizmor scan`, `Fuzz project_conditions`, and `Fuzz origin_auth`, with GitHub Actions as the expected source. For zizmor, the status check verifies successful analysis and upload; a code-scanning requirement for `zizmor` enforces the alert thresholds selected by maintainers. The tool becomes selectable after its first SARIF upload. Scorecard and Codecov coverage comparisons remain informational.

## Permissions and maintenance

Workflow defaults are read-only. Code-scanning jobs request `security-events: write` for SARIF uploads; the application CI jobs request `id-token: write` for Codecov OIDC. Deployment workflows grant that scope only to their reusable CI calls; their deployment jobs retain read-only GitHub permissions. Repository metadata and artifact reads are limited to the jobs that need them. Pull request code is not executed through `pull_request_target`, and these checks do not receive deployment credentials.

External actions and reusable workflows use full commit pins. The zizmor executable version is pinned separately in its workflow. Dependabot checks every day, including weekends, for GitHub Actions, npm, and Python updates. Routine version updates have a seven-day release cooldown; security updates are exempt. Minor and patch version updates are grouped by ecosystem; major version updates remain separate. Security updates use separate groups per ecosystem. Maintainers review update PRs and their checks before squash merging. Pin updates should preserve version comments, and reusable workflow replacements require review of their nested actions. Scanner suppressions, if needed, should identify the advisory, applicability decision, and review condition rather than disabling the scan.
