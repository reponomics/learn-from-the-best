# Maintenance

Operational reference for maintainers. See [CI policy](CI.md) for security commitments and [Deployment](DEPLOYMENT.md) for releases, refreshes, credentials, and image retention.

## Required checks

The intended ruleset configuration requires these GitHub Actions checks:

- `Python 3.12 — lint, types, tests and coverage`
- `Python 3.13 — lint, types, tests and coverage`
- `TypeScript and Vue — lint, types, tests, coverage and build`
- `OSV scan`, `CodeQL scan`, and `zizmor scan`
- `Fuzz project_conditions` and `Fuzz origin_auth`

The `quality / …` deployment variants do not run on PRs and must not be required. Scanner completion checks verify execution; code-scanning requirements for `CodeQL`, `osv-scanner`, and `zizmor` enforce the selected alert thresholds. Tools become selectable after uploading SARIF. Scorecard and Codecov comparisons remain informational.

## Reports and services

[Workflow files](../.github/workflows) define schedules and triggers. CodeQL uses advanced setup; GitHub's default setup should remain disabled. Security reports appear in GitHub code scanning. OSV fails PR checks on newly introduced vulnerabilities and full scans on any known vulnerability.

[Codecov](https://github.com/apps/codecov) needs app access and repository activation. Python 3.13 and frontend jobs upload directly using OIDC, or tokenless uploads for public fork PRs. Upload failures fail CI; coverage comparisons do not. Uploads run for PRs and default-branch pushes, not deployment calls. Coverage reports remain available as Actions artifacts for 14 days.

[Scorecard](../.github/workflows/scorecard.yml) publishes results for the README badge and retains SARIF artifacts for 14 days. If the badge is stale, check the job summary for publication failure: a successful scan does not guarantee publication. Manual runs must target the default branch.

Fuzz failures have [reproduction instructions](../fuzz/README.md). Workflow audits have [local instructions](../CONTRIBUTING.md#optional-checks-for-github-actions-changes). Action pin updates should preserve version comments; Dependabot groups routine minor/patch updates and security updates separately by ecosystem.

## Download the hosted snapshot

With Fly registry access, the hosted capture can replace a fresh upstream download. This requires the Fly CLI, running Docker, and an authenticated Fly session or `FLY_API_TOKEN`. After `make setup-dev`:

```sh
make data-download APP=YOUR_APP_NAME SNAPSHOT_DIR=data/raw/from-service
make refresh-index findings-refresh SNAPSHOT=data/raw/from-service/projects.json
make serve
```

The download extracts and validates `projects.json` and its original `acquisition.json` from the deployed image. Each download needs a new destination directory. The capture retains its original retrieval dates; downloading it again does not obtain newer upstream data. The first pull also downloads other image layers. If the image lacks a packaged capture, use `make fetch` or an existing export.
