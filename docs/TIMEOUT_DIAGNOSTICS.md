# Local query timeout diagnostics

Use the diagnostic harness to reproduce response-query timeouts under controlled resource limits and compare proposed fixes against a consistent baseline. It measures page and count requests separately through the production WSGI service, preserving the ten-second SQLite deadline.

## Requirements

The harness requires Docker, a local search database with prepared default counts, the generated criterion catalog, Findings, and a compiled frontend. Use locally generated artifacts or artifacts already available to you. Access to private Fly deployment images is limited to maintainers; it is not required by the harness.

Build the diagnostic runtime once, rebuilding when the Python base, service dependencies, or target architecture changes:

```sh
make diagnostic-build
```

The image uses the deployment's pinned Python base and service dependencies. Application files are mounted read-only; the database is copied into a temporary Docker-managed volume to avoid host file-sharing overhead during queries. Containers and the volume are removed after each run.

## Compare revisions

Run the same workload and resource settings against a baseline revision and the working tree:

```sh
make diagnose-timeouts DIAG_REF=main DIAG_CPUS=1,0.5,0.25 \
  DIAG_REPORT=output/diagnostics/before.json
make diagnose-timeouts DIAG_CPUS=1,0.5,0.25 \
  DIAG_REPORT=output/diagnostics/after.json
```

`DIAG_REF` selects backend Python scripts only. Both runs retain the local database, catalog, Findings, and frontend; these artifacts must be compatible with both revisions. For repeatable comparisons over time, use a commit hash instead of a moving branch name.

By default, the workload unchecks each metal and Baseline level in turn. Set `DIAG_QUERY` to a response URL or query string to investigate another selection. Pasted URLs supply query parameters only; requests go to the local container.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DIAG_CPUS` | `1` | Sequential CPU-quota sweep |
| `DIAG_MEMORY` | `512m` | RAM limit, with swap disabled |
| `DATABASE` | `data/search.sqlite` | Fixed input snapshot |
| `DIAG_SCENARIO` | all | Select one built-in case instead of a custom query |
| `ROUNDS` | `2` | First request and repeats |
| `DIAG_PLATFORM` | `linux/amd64` | Runtime architecture |
| `DIAG_EXPECT_TIMEOUT` | `false` | Fail unless a SQL interruption is observed |

Run `venv/bin/python scripts/diagnose_timeouts.py --help` for scenario names and additional controls.

## Interpret results

Each scenario and CPU quota starts a fresh service process. Successful filtered counts can be cached for subsequent requests; failed counts are not cached. Process restarts do not clear filesystem caches. Evaluate first requests separately from repeats, and distinguish slow page retrieval from slow counting.

JSON reports record queries, revisions, database hashes, runtime identity, HTTP results, timings, and CPU/memory measurements. A diagnostic wrapper observes SQLite errors without changing query behavior. Confirm `SQLITE_INTERRUPT` before calling an HTTP 503 a query timeout; count contention and other failures are reported separately.

Compare runs with identical snapshots, architectures, and resource limits. Lower CPU quotas test sensitivity to constrained CPU availability; they do not reproduce Fly's shared-CPU scheduling exactly. AMD64 emulation on Apple Silicon affects absolute timings. The single-client harness also excludes production routing and concurrent traffic. Retain reports as experimental evidence rather than treating local timing as a hosted-capacity estimate.
