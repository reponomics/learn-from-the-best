# Baseline-to-Metal mappings

Where do recorded answers agree with or differ from the OpenSSF Best Practices badge project’s directional criterion mappings? The study compares proposed target statuses with recorded target statuses. An Unmet SHOULD answer is compared as Unmet even when it earns scoring credit.

## Inputs and rules

Use the reviewed mapping, mapping engine, and source hashes under `upstream/`, with the matching [criterion catalog](../catalog/README.md). Each mapping defines a source criterion, target criterion, and separate rules for Met, Unmet, and N/A.

An integer rule gives confidence 0–3 and proposes the same target status. A two-element `[confidence, target_status]` rule proposes the specified status. Zero skips inference; 1, 2, and 3 are ordinal weak, moderate, and strong judgments, not probabilities. Unknown source answers yield no proposal. Empty, absent, null, and `?` normalize to unknown; other unexpected statuses fail the analysis. N/A is an answered status with its own rule.

Resolve canonical IDs and documented aliases through the catalog; conflicting alias statuses or explanations fail generation. Shared Metal fields are counted once per mapping pair. The method examines every declared pair, not the mapping engine's selection of one strongest proposal among multiple sources for a target.

## Population and denominator

The default population has at least one answered current Baseline criterion, whether mapped or not; the alternative includes all assessments. For each pair, the full 4×4 matrix retains Met, Unmet, N/A, and unknown after the reuse filter. Confidence filtering affects eligible comparisons, not matrix contents.

| Outcome | Rule |
| --- | --- |
| No source | Source is unknown. |
| Skipped | Source is answered but its rule is zero or below the selected minimum confidence. |
| Missing target | Source qualifies but target is unknown. |
| Agreement | Source qualifies and the answered target matches the proposal. |
| Discrepancy | Source qualifies and the answered target differs from the proposal. |

Comparable observations equal agreements plus discrepancies. Rates divide by that number and are null when it is zero. Totals across pairs count assessment–mapping observations, not distinct assessments or independent samples. The default minimum confidence is 1; exports also contain thresholds 2 and 3.

## Reuse sensitivity

Flag a pair-record if either explanation contains the other's exact bracketed criterion ID or documented alias. Matching is case-sensitive and can occur anywhere in the text. The unmarked view excludes these pair-records before computing matrices and counts; marker totals can include unknown or skipped records. Identical explanations alone are not marked.

## Run and outputs

```sh
venv/bin/python findings/mappings/run.py --snapshot data/raw/daily/projects.json \
  --aggregate-only --output-dir findings/mappings/results/example
```

`rankings.csv` contains all pairs across populations, confidence thresholds, and reuse views. `summary.json` contains population and default-comparison totals; `provenance.json` identifies inputs and output files. Omit `--aggregate-only` for the compressed runtime bundle containing per-assessment statuses and explanations. See [shared reproduction and retention rules](../README.md).
