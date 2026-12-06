# Continuous integration

Changes to `main` go through a pull request and a squash merge. The CI workflow checks Python 3.12 and 3.13 and Node.js 24. Follow [contributor development setup](../CONTRIBUTING.md), then run `make check` to run the application checks locally. `make workflow-security` audits workflow security with an installed `zizmor`; its executable can be overridden with `ZIZMOR`. Use the version pinned in `.github/workflows/zizmor.yml` to match CI. CI enables online audits with its GitHub token; local runs without a token perform offline audits only. Local runs fail on findings; CI uploads them to GitHub code scanning for triage and ruleset enforcement.

## Checks and reports

| Check | When it runs | Result |
| --- | --- | --- |
| Application CI | Pushes, pull requests, and the refresh workflow | Lint, types, tests, coverage floors, and frontend build must pass. |
| OSV Scanner | Pull requests; full scans on `main` pushes, merge queues, manual runs, and daily at 08:29 UTC | Pull requests fail on newly introduced known vulnerabilities. Full scans fail on any known vulnerability. Incomplete scans also fail. |
| zizmor | Pull requests to `main`, `main` pushes, and manual runs | Audits workflow security and uploads SARIF to GitHub code scanning. Unparseable inputs fail the scan. |
| CodeQL | Pull requests, `main` pushes, manual runs, and Mondays at 05:17 UTC | Advanced configuration analyzes Python, JavaScript/TypeScript including Vue, and GitHub Actions using the `security-extended` query suite. Results appear in GitHub code scanning. |
| Scorecard | `main` pushes, branch protection changes, manual runs on `main`, and Tuesdays at 09:41 UTC | Repository-practice findings are retained as a SARIF artifact and uploaded to code scanning when available. There is no aggregate-score threshold or external results publication. |
| Fuzz testing | Pull requests and `main` pushes; longer campaigns on Sundays at 04:41 UTC and manual runs | Coverage-guided synthetic-input campaigns fail on crashes or invariant violations. See the [targets, reproduction commands, and corpus policy](../fuzz/README.md). |
| Codecov | At the end of successful Python 3.13 and TypeScript CI jobs for pull requests and pushes to `main` | Separate Python and TypeScript coverage reports and informational coverage changes. Local coverage floors remain enforced by CI. |

The OSV and CodeQL schedules also check for newly disclosed vulnerabilities or updated analysis rules when source code has not changed. Review findings individually; a successful scanner execution does not mean its report contains no findings. OSV explicitly gates on its vulnerability results, while zizmor, CodeQL, and Scorecard publish findings for review.

## Service configuration

GitHub code scanning is available for public repositories and for private repositories with GitHub Code Security enabled. For a private repository with that service enabled, set the Actions repository variable `CODE_SCANNING_ENABLED=true`. Without access, the CodeQL workflow reports that analysis did not run and its completion check fails; OSV and Scorecard still run and retain their reports without uploading to code scanning. Public repositories enable those analyses and uploads automatically. Use advanced CodeQL setup with the committed workflow; do not enable a competing default setup. The zizmor workflow requires code-scanning access and uploads through `zizmorcore/zizmor-action`; it does not fall back to annotations when uploads are unavailable.

Install the [Codecov GitHub App](https://github.com/apps/codecov) for the repository and enable it in Codecov. Python 3.13 and TypeScript CI jobs upload their reports directly, using OIDC for same-repository runs and Codecov’s tokenless public-fork support for fork pull requests. No stored Codecov upload token is required. The action derives commit and pull request association from the triggering CI event. Uploads are skipped for pushes to other branches and deployment workflow calls. An upload failure fails its CI job; reported coverage changes remain informational. Coverage artifacts are also retained for 14 days for inspection.

Required status checks must correspond to jobs that actually run on pull requests. The application checks are named `Python 3.12 — lint, types, tests and coverage`, `Python 3.13 — lint, types, tests and coverage`, and `TypeScript and Vue — lint, types, tests, coverage and build`. The `quality / …` variants belong to the deployment workflow and must not be required for PR merging.

For scanner status checks, select `CodeQL scan` and `OSV scan` from GitHub Actions. These stable completion checks fail if a required analysis fails, is cancelled, or is unexpectedly skipped. `CodeQL scan` requires all three language analyses; `OSV scan` requires the PR differential scan or the full scan, according to the triggering event. The individual analysis jobs are diagnostic details and do not need separate required status checks. Configure the ruleset's code-scanning requirement for `CodeQL` and `osv-scanner` to enforce alert severity; CodeQL's completion check verifies successful analysis, not the absence of alerts.

Require `zizmor scan`, `Fuzz project_conditions`, and `Fuzz origin_auth`, with GitHub Actions as the expected source. For zizmor, the status check verifies successful analysis and upload; configure a code-scanning requirement for `zizmor` at the desired alert thresholds to enforce findings. The tool becomes selectable after its first SARIF upload. Scorecard and Codecov coverage comparisons remain informational.

## Permissions and maintenance

Workflow defaults are read-only. Code-scanning jobs request `security-events: write` for SARIF uploads; the application CI jobs request `id-token: write` for Codecov OIDC. Deployment workflows grant that scope only to their reusable CI calls; their deployment jobs retain read-only GitHub permissions. Repository metadata and artifact reads are limited to the jobs that need them. Pull request code is not executed through `pull_request_target`, and these checks do not receive deployment credentials.

External actions and reusable workflows use full commit pins. The zizmor executable version is pinned separately in its workflow. Dependabot checks weekly for GitHub Actions, npm, and Python updates. Routine version updates have a seven-day release cooldown; security updates are exempt. Minor and patch version updates are grouped by ecosystem; major version updates remain separate. Security updates use separate groups per ecosystem. Maintainers review update PRs and their checks before squash merging. Preserve version comments when updating pins, and inspect nested actions when replacing reusable workflows. Scanner suppressions, if needed, should identify the advisory, applicability decision, and review condition rather than disabling the scan.
