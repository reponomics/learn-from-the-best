# Contributing

Thank you for taking the time to contribute to this project, and for reading this document. This project welcomes contributions of all sorts, including: code, documentation, bug reports, data and Findings corrections, and ideas for new searches or research questions.

## Before starting

- Search existing issues and pull requests to avoid duplicating active work.
- For a larger change, such as a new Finding or a change to search semantics, open an issue first so the approach can be discussed before you invest in it.
- Report security vulnerabilities through the confidential route in [SECURITY.md](SECURITY.md), not in a public issue.
- Follow the [Code of Conduct](CODE_OF_CONDUCT.md) in every project space.
- Contributions are made in accordance with the [Developer Certificate of Origin (DCO v1.1)](docs/DCO.txt), which asserts that you have the right to submit the contents of your contribution.
- All commits must be cryptographically signed.

## Set up local data and run the application

Use Python 3.13 and Node 24 with npm. The Makefile creates `venv` with `python3.13`; set `PYTHON_BOOTSTRAP` to the interpreter path if needed. For the time being, development processes require you to download the full BadgeApp (bestpractices.dev) dataset, which is over 200MB. It takes about 15 minutes to retrieve the full dataset, as requests are spaced at least one second apart. The following commands handle installation of the projects development dependencies, and retrieval of the upstream dataset. From the repository root:

```sh
make setup-dev
make fetch
make refresh-index findings-refresh
make serve
```

Open <http://127.0.0.1:8765>. The Python server serves the compiled Vue application and uses the same search application as production, including count caches, query deadlines, and error handling. It binds only to loopback and does not require origin authentication. The fetch downloads public project records from the OpenSSF Best Practices badge API at bestpractices.dev and records the retrieval interval. Each fetch needs a fresh output directory. For subsequent acquisitions, use `make fetch refresh-index findings-refresh SNAPSHOT_DIR=data/raw/new-capture` so both search and Findings use the newly downloaded capture.

If an export already exists, skip fetching and build both search and Findings from its `projects.json` file:

```sh
make refresh-index findings-refresh SNAPSHOT=path/to/projects.json
```

Keep the matching `acquisition.json` alongside it, then run `make serve`. Local code changes do not require another acquisition; rebuild the index or Findings when their inputs or implementation change.

## Frontend development

For frontend work, leave the Python server running and run `make frontend-dev` in a second terminal. Open the Vite address printed in that terminal for live reload; API requests go to the Python server on port 8765. See [UI conventions](docs/UI.md) for component, styling, and interaction guidance.

## Check changes

Run `make check` for the Python and frontend quality checks. Use `make python-check`, `make frontend-check`, or `make research-test` while iterating on the corresponding parts of the project. [Findings](findings/README.md) documents the study runners and analysis-specific checks.

If a check cannot be run, explain why in the pull request.

### Optional checks for GitHub Actions changes

This section applies to contributions that change workflows, local actions, Dependabot configuration, or scripts executed by Actions in ways that affect permissions, credentials, or handling of untrusted input. It is not part of the routine checks for application or documentation changes.

With `zizmor` installed, run `make workflow-security` to audit the workflow configuration. Use the version pinned in [the zizmor workflow](.github/workflows/zizmor.yml) to match CI; the executable can be overridden with `ZIZMOR`. Local runs fail on findings. Runs without a GitHub token perform offline audits only, while CI enables online audits and uploads results to GitHub code scanning.

The audit examines workflow configuration; changes to scripts called by workflows also need their relevant tests. [CI policy](docs/CI.md) describes security commitments; [Maintenance](docs/MAINTENANCE.md) covers service configuration and required checks.

## Open a pull request

Changes to `main` go through a pull request and are squash merged, so a clear PR title and description matter more than individual commit messages. Keep each pull request focused on one change when practical. Describe what changed, why it is useful, and how it was checked. A maintainer may suggest adjustments or decide that a proposal is not the right fit; the discussion should remain respectful and constructive either way.

Changes that affect how data is attributed or licensed should follow [docs/LICENSING.md](docs/LICENSING.md). Changes to a Finding's method should update that study's `README.md`.
