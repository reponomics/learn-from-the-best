# Findings

Each study directory contains one `README.md` defining the method, a `run.py` entry point, and any required reviewed inputs. Its `results/<run>/` directories contain generated aggregate tables and metadata.

| Study | Question |
| --- | --- |
| [Requirements](requirements/README.md) | Which scoring conditions remain before the next Metal badge? |
| [Languages](languages/README.md) | Which reported language labels occur at each Metal badge level? |
| [Mappings](mappings/README.md) | How do recorded answers compare with upstream's directional Baseline-to-Metal map? |
| [Coupling](coupling/README.md) | Which criterion answers tend to occur together? |
| [Mentions](mentions/README.md) | Which badge holders are referenced in assessment explanations? |
| [Missing URLs](missing-urls/README.md) | Which Met answers lack required URLs, and when are these the only remaining conditions? |

## Reproduce outputs

Use Python's project `venv` (`make setup-catalog` installs the pinned analysis dependency). Every runner accepts `--snapshot`, `--catalog-dir`, and `--output-dir`. The export must have its matching `acquisition.json` beside it. Runners verify checksums and record counts; the [reviewed catalog](catalog/README.md) fixes criterion semantics independently of the application's search catalog.

```sh
# Regenerate aggregate files suitable for retaining in Git:
venv/bin/python findings/coupling/run.py --snapshot data/raw/daily/projects.json \
  --aggregate-only --output-dir findings/coupling/results/example

# Build all current runtime studies, including their evidence:
make findings-refresh SNAPSHOT=data/raw/daily/projects.json

# Check study calculations and publication behavior:
make research-test
```

Replace `coupling` with another study name to run that method. The corresponding Make target accepts `AGGREGATE_ONLY=true`; for example, `make finding-coupling SNAPSHOT=data/raw/daily/projects.json AGGREGATE_ONLY=true FINDING_REPORT_DIR=output/aggregates` writes to `output/aggregates/coupling/`. Individual runners do not change the application's selected publication. The combined refresh runs all six studies, validates their common acquisition and evidence hashes, then atomically selects the complete generation. A failed analysis preserves the previously selected findings.

| Aggregate file | Contents |
| --- | --- |
| `summary.json` | Computed population totals, default selections, and summary statistics. |
| `rankings.csv` | Complete aggregate comparison table; requirements also emits `remaining-rankings.csv`. |
| `provenance.json` | Input identities, retrieval timestamps, code/runtime versions, and output checksums. |

Keep the tables with their provenance file. Summary values and tables are generated; update the method or inputs and rerun instead of editing results. Identical inputs and code produce identical summaries and tables; provenance records the actual `analyzed_at` datetime of each run. Preserving an aggregate output does not guarantee that its original source data will remain available for exact historical recalculation.

## Refresh timing

The missing-URL study always publishes aggregate-only results. Detailed review exports use a separate opt-in command documented in its methodology and are not served by the application.

The [workflow](../.github/workflows/refresh.yml) refreshes the search database and recalculates all six Findings studies daily at 07:23 UTC using the same capture. Findings recalculation can be disabled independently through the [refresh controls](../docs/DEPLOYMENT.md#refresh-controls). Data-only refreshes retain the deployed Findings publication and its original retrieval dates, so search and Findings can have different capture dates.

The UI presents only the current analysis. It shows one analysis datetime and discloses retrieval start/end. Reloading the page loads published results; viewers do not initiate acquisition or analysis.

## Data use and retention

Source: [bestpractices.dev](https://www.bestpractices.dev/en). Credit: **OpenSSF Best Practices badge contributors**, with individual assessment credit as supplied upstream. Newer assessment content uses CDLA-Permissive-2.0; older content uses CC BY 3.0 or CC BY 3.0 or later. Provenance describes source-data terms, not a blanket license for computed results. See [licensing and attribution](../docs/LICENSING.md) for the transition dates and the discrepancy in upstream API metadata. Copied criterion definitions and code retain their upstream MIT notice in the shared catalog and mapping input directories.

Acquisition follows [upstream's API guidance](https://github.com/ossf/best-practices-badge/blob/main/docs/api.md#downloading-the-database): paginated JSON, at most one request per second, both retrieval timestamps, and identified inputs and methods. Records can change during collection; count reconciliation is not proof of completeness. Scheduled updates are not immediate synchronization with upstream edits or removals.

Aggregate results, including demographic category labels and project identifiers, may be retained in Git. Original response content requires review before historical retention because contributors can edit or remove it upstream. Runtime bundles can mix statistics with original explanations, so raw acquisitions and `analysis/published/` remain ignored. Daily deployments replace the search data; completed analyses replace the Findings publication. `--aggregate-only` keeps response-bearing working files temporary and writes only the aggregate files listed above. The workflow retains limited operational metadata for 30 days, without response text, runtime bundles, or a database cache; it does not commit aggregate results.
