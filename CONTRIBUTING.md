# Contributing

Code, documentation, bug reports, data and Findings corrections, and ideas for new searches or research questions are welcome.

These instructions prepare a local environment for developing and testing changes to the hosted application. Production operations are documented separately in [Deployment](docs/DEPLOYMENT.md).

## Before starting

- Search existing issues and pull requests to avoid duplicating active work.
- For a larger change, such as a new Finding or a change to search semantics, open an issue first so the approach can be discussed before you invest in it.
- Report security vulnerabilities through the confidential route in [SECURITY.md](SECURITY.md), not in a public issue.
- Follow the [Code of Conduct](CODE_OF_CONDUCT.md) in every project space.
- Questions about using the site belong in [Discussions](https://github.com/reponomics/learn-from-the-best/discussions).

## Set up local data and run the application

Use Python 3.12 or later and Node 24 with npm. From the repository root:

```sh
make setup-dev
make fetch
make refresh-index findings-refresh
make serve
```

Open <http://127.0.0.1:8765>. The Python server serves the compiled Vue application. The fetch downloads public project records from the OpenSSF Best Practices badge API at bestpractices.dev and records the retrieval interval. Each fetch needs a fresh output directory. For subsequent acquisitions, use `make fetch refresh-index findings-refresh SNAPSHOT_DIR=data/raw/new-capture` so both search and Findings use the newly downloaded capture.

If an export already exists, skip fetching and build both search and Findings from its `projects.json` file:

```sh
make refresh-index findings-refresh SNAPSHOT=path/to/projects.json
```

Keep the matching `acquisition.json` alongside it, then run `make serve`. Local code changes do not require another acquisition; rebuild the index or Findings when their inputs or implementation change.

### Download the hosted capture

With access to the hosted app's private Fly registry, you can reuse its current capture instead of running `make fetch`. Install the Fly CLI and Docker, start Docker, and use an authenticated Fly session or supply `FLY_API_TOKEN` through your environment. After `make setup-dev`, run:

```sh
make data-download APP=YOUR_APP_NAME SNAPSHOT_DIR=data/raw/from-service
make refresh-index findings-refresh SNAPSHOT=data/raw/from-service/projects.json
make serve
```

The target authenticates Docker through the Fly CLI, pulls the deployed image, and extracts and validates its capture. It writes `projects.json` and the original `acquisition.json` into the requested directory. Choose a new directory for each download; existing destinations are never overwritten. Downloading the same deployed image gives the same capture, not newer upstream data. The transfer may be faster than downloading the records through the API, but a first pull also downloads the other image layers.

The deployed image must contain a packaged capture for this download to work. Otherwise, use `make fetch` or an existing export. See [deployment operations](docs/DEPLOYMENT.md) for the GitHub workflows and image retention.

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
