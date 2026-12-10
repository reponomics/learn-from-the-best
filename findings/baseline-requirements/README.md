# The last hurdle — Part II: Baseline Series

Which mechanically unsatisfied criteria occur most often among assessments close to their next Baseline badge? This companion to [Part I: Metal Series](../requirements/README.md) uses the same scoring, cohort verification, rankings, and presentation structure for Baseline levels 1, 2, and 3. Its focused criterion is **OSPS-QA-07.01**, which requires approval from a human other than the author before merging changes into the primary branch at Baseline Level 3.

The unit is an assessment ID. For each target level, remaining-count groups include assessments with one, one-to-three, or one-to-five mechanically unsatisfied criteria. Every previous Baseline level must be complete. Recorded and reconstructed percentages must agree through the target level; mismatches are excluded. Percentage cohorts of 90–99, 95–99, and 98–99 are also available. These groups overlap and must not be added together.

## Scoring

The analysis applies the same [mechanical scoring rules](../requirements/README.md#scoring) as Part I, using the Baseline-specific definitions from the reviewed catalog. It normalizes upstream OSPS field aliases and integer status values before evaluating answers. Missing required justifications count as unsatisfied conditions even when the recorded answer is Met or N/A; this is not an assessment of evidence quality.

Rankings count affected assessments and divide by the verified cohort size. Ties are ordered by criterion ID. Counts of sole remaining criteria and failure reasons accompany each row.

Links into Responses are temporarily omitted until the search interface can reproduce the counted criterion failures.

## Run and outputs

```sh
venv/bin/python findings/baseline-requirements/run.py --snapshot data/raw/daily/projects.json \
  --aggregate-only --output-dir output/research/baseline-requirements
```

The aggregate outputs are `summary.json`, `rankings.csv`, `remaining-rankings.csv`, and `provenance.json`. Without `--aggregate-only`, the runner also produces the internal analysis and `baseline-hurdles.json` runtime artifact with original response evidence. These runtime files are not advertised as downloadable public provenance. See the [shared retention rules](../README.md).
