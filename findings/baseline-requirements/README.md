# The last hurdle — Part II: Baseline Series

Which mechanically unsatisfied criteria occur most often among assessments close to their next Baseline badge? This companion to [Part I: Metal Series](../requirements/README.md) uses the same scoring, cohort verification, rankings, and presentation structure for Baseline levels 1, 2, and 3. Its focused criterion is **OSPS-QA-07.01**, which requires approval from a human other than the author before merging changes into the primary branch at Baseline Level 3.

## Method

The analysis applies Part I’s [mechanical scoring rules](../requirements/README.md#scoring) and [cohort and ranking definitions](../requirements/README.md#cohorts-and-statistics) to the Baseline levels. Prerequisites are the preceding Baseline levels, and score verification covers those levels and the target, independently of Metal progress. It uses Baseline-specific definitions from the reviewed catalog and normalizes upstream OSPS field aliases and integer status values before evaluating answers.

## Run and outputs

```sh
venv/bin/python findings/baseline-requirements/run.py --snapshot data/raw/daily/projects.json \
  --aggregate-only --output-dir output/research/baseline-requirements
```

The [aggregate outputs](../requirements/README.md#run-and-outputs) have the same structure as Part I. Without `--aggregate-only`, the runner also produces the internal analysis and `baseline-hurdles.json` runtime artifact with original response evidence. See the [shared output and publication guidance](../README.md).
