# Criterion coupling

Which recorded criterion answers tend to occur together? Compare every unordered pair of distinct catalog fields, deduplicating IDs shared across levels and excluding `achieve_passing` and `achieve_silver`. Populations are all assessments, at least Passing (`tiered_percentage >= 100`), or in progress (`< 100`).

## Association and denominators

Normalize empty, absent, null, and `?` answers to unknown. Preserve N/A separately. A full 4×4 matrix retains Met, Unmet, N/A, and unknown; binary association uses only observations where both answers are Met or Unmet.

| | B Met | B Unmet |
| --- | ---: | ---: |
| A Met | MM | MU |
| A Unmet | UM | UU |

```text
n = MM + MU + UM + UU
phi = (MM*UU - MU*UM) / sqrt((MM+MU)*(UM+UU)*(MM+UM)*(MU+UU))
agreement = (MM + UU) / n
P(B Met | A Met) = MM / (MM + MU)
P(B Unmet | A Unmet) = UU / (UM + UU)
P(A Met | B Met) = MM / (MM + UM)
P(A Unmet | B Unmet) = UU / (MU + UU)
```

Phi is signed binary correlation in [−1, +1]. It is undefined if either criterion is constant within the paired observations; omit such pairs from rankings instead of assigning zero. A conditional rate with a zero denominator is null. An Unmet SHOULD remains Unmet here regardless of scoring credit: this is a status comparison. High raw agreement can coexist with weak association when one answer is common. Conditional directions can differ even when phi is high.

Default screening requires `n >= 100` and `min(MM+MU, UM+UU, MM+UM, MU+UU) >= 20`, so both answers of each criterion have support in the actual paired denominator. These adjustable thresholds filter the displayed rankings. Default ranking uses descending phi, then greater support, then pair ID. Agreement, inverse association, and support are alternative orderings.

## Scope and reuse sensitivity

Within-level pairs share a catalog level. Cross-level pairs share a track but no level; cross-track pairs contain one Baseline and one Metal criterion. Track filters can restrict both criteria to Metal or Baseline.

A pair-record is marked when either explanation contains the other's exact bracketed criterion ID or catalog alias. The unmarked view removes marked observations before recomputing matrices and statistics.

## Run and outputs

```sh
venv/bin/python findings/coupling/run.py --snapshot data/raw/daily/projects.json \
  --aggregate-only --output-dir findings/coupling/results/example
```

`rankings.csv` contains every pair for all three populations and both reuse views, including undefined phi values; it is not truncated by the UI's screening defaults. `summary.json` contains population totals and default-ranking statistics. `provenance.json` records the snapshot identity once for the whole table and hashes the output files. Omit `--aggregate-only` for the runtime bundle and separate original-explanation evidence stream. See [shared reproduction and retention rules](../README.md).
