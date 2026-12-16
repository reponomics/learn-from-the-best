# Local checkbox timeout diagnostics

Use this harness to reproduce response-search failures through the production WSGI service under controlled resource limits. It measures the page and count endpoints separately, with the unchanged ten-second SQLite deadline. It does not deploy anything or modify the search database.

## Prepare the runtime

Start Docker and prepare the usual local data, generated catalog, Findings, and compiled frontend. Existing contributor setups can reuse these artifacts; see [Contributing](../CONTRIBUTING.md). The database must contain the default search counts required by the service. To compare revisions, use a snapshot compatible with both revisions.

```sh
make diagnostic-build
```

The diagnostic image uses the same pinned Python base, hashed service dependency lock, unprivileged user, and service entry point as the deployment. Application code and local artifacts are mounted read-only. By default the runner copies the database into a temporary Docker-managed volume, avoiding macOS host file-sharing overhead during queries. The volume and containers are removed after the run. This is a backend comparison: a selected Git revision supplies its Python scripts while the local catalog, frontend, Findings, and database remain fixed.

## Reproduce the reported Baseline selection

The supplied URL selects all metal levels, Baseline levels 1 and 2, and empty responses. Pass the URL directly; the runner extracts the fragment query and sends it only to the local container.

```sh
make diagnose-timeouts \
  DIAG_REF=423a4d426bbe4f22b0b12e6b49a1d3819209df40 \
  DIAG_CPUS=1,0.5,0.25 \
  DIAG_QUERY='https://best.reponomics.org/#responses?search=1&q=&metal_level=all&baseline_level=baseline-1%2Cbaseline-2&include_empty=1' \
  DIAG_REPORT=output/diagnostics/baseline-before.json
```

Repeat without `DIAG_REF` to measure the working-tree implementation against the same database and resource settings:

```sh
make diagnose-timeouts \
  DIAG_CPUS=1,0.5,0.25 \
  DIAG_QUERY='https://best.reponomics.org/#responses?search=1&q=&metal_level=all&baseline_level=baseline-1%2Cbaseline-2&include_empty=1' \
  DIAG_REPORT=output/diagnostics/baseline-after.json
```

Omit `DIAG_QUERY` to exercise all six single-level deselections: three metal cases and three Baseline cases. The other series remains fully selected. Each scenario and CPU quota gets a fresh service process. Each round requests a page followed by its count. The first count is absent from the filtered-count cache; subsequent successful counts can populate that cache. Failed counts are not cached. A process restart does not guarantee cold filesystem or Docker VM caches.

## Configuration

| Make variable | Default | Meaning |
| --- | --- | --- |
| `DIAG_CPUS` | `1` | Comma-separated CPU quotas, tested sequentially |
| `DIAG_MEMORY` | `512m` | RAM limit; swap is disabled |
| `DIAG_REF` | empty | Git revision for backend scripts; empty uses working-tree scripts |
| `DATABASE` | `data/search.sqlite` | Snapshot copied into the container volume |
| `DIAG_QUERY` | empty | One response URL or query string; empty uses the six checkbox scenarios |
| `DIAG_SCENARIO` | empty | Restrict the built-in scenarios by name; see `--help` |
| `ROUNDS` | `2` | First request and repeat measurements per scenario |
| `DIAG_PLATFORM` | `linux/amd64` | Deployment architecture; changing it requires rebuilding the diagnostic image |
| `DIAG_IMAGE` | `best-practices-data:diagnostics` | Diagnostic runtime image |
| `DIAG_REPORT` | `output/diagnostics/timeouts.json` | JSON evidence file |
| `DIAG_EXPECT_TIMEOUT` | `false` | Fail the command unless a database deadline interruption is reproduced |

For additional controls, run `venv/bin/python scripts/diagnose_timeouts.py --help`. Reports include the exact query, revision, database hash, runtime identity, HTTP results, server timings, and cgroup CPU/memory measurements. Response text is omitted. A diagnostic-only wrapper records SQLite error codes and rethrows errors into the service's existing handler; neither query logic nor the deadline is changed. HTTP 503 alone is insufficient evidence of a query timeout: count contention, database errors, and client transport failures must remain distinct.

## Interpret the measurements

Start with one CPU and 512 MiB, matching the configured resources of one deployment Machine. Lower quotas are sensitivity experiments for reduced CPU availability; they are not a calibrated model of Fly's shared-CPU scheduling. Docker's [CPU and memory constraint documentation](https://docs.docker.com/engine/containers/resource_constraints/) explains the limits. On Apple Silicon, AMD64 emulation also affects absolute timing. The report records the runtime architecture so this limitation remains visible.

The harness deliberately uses one client and one service instance to isolate the checkbox query. It does not reproduce Cloudflare, network latency, two-Machine routing, browser request cancellation, or concurrent production traffic. Cached repeats should not be presented as evidence that an uncached query is fast. Compare before and after using the same snapshot, architecture, quota, memory limit, and first-request measurements; investigate the page and count requests independently.
