# Remaining badge requirements

Which mechanically unsatisfied conditions occur most often among assessments close to their next Metal badge? The unit is an assessment ID; the analysis reconstructs scoring before defining cohorts.

The web finding, **The last hurdle — Part I: Metal Series**, compares the leading final conditions at each badge level, shows the Silver access-continuity count alongside the criterion's wording, and compares the overlapping one-to-three and one-to-five Silver groups. A full table provides badge and remaining-count selections, sorting, criterion wording, CSV export, and shareable links into Responses filtered by criterion, badge level, and corresponding tiered progress. Counts and shares come from five cohort responses pinned to the same published analysis. The scoring and cohort definitions below also support percentage-based API queries.

The companion study, [Part II: Baseline Series](../baseline-requirements/README.md), uses the same structure for Baseline levels and focuses on independent human approval before Level 3.

## Scoring

The analysis reconstructs scoring in BadgeApp, the software behind the OpenSSF Best Practices badge website, using the level-specific definitions in the [reviewed catalog](../catalog/README.md). Shared criterion IDs can have different rules at different levels. A different catalog revision requires review of the scoring implementation.

The [API export](https://github.com/ossf/best-practices-badge/blob/32447ea1c63d44c6b8bb749779979d5781d5a773/app/views/projects/_project.json.jbuilder#L12) includes individual answers and aggregate percentages, but not each criterion's scoring result. Applying BadgeApp's rules identifies the remaining criteria; comparison with its recorded percentage checks consistency. The site's [“Show only incomplete criteria” toggle](https://github.com/ossf/best-practices-badge/blob/32447ea1c63d44c6b8bb749779979d5781d5a773/app/assets/javascripts/project-form.js#L338) has different semantics: it also retains some Unmet answers that receive credit, such as a justified Unmet SHOULD answer.

| Recorded answer | Condition for scoring credit |
| --- | --- |
| Met | Any required URL and justification pass BadgeApp’s mechanical tests. |
| Unmet, MUST | Never sufficient. |
| Unmet, SHOULD | A qualifying justification is present. |
| Unmet, SUGGESTED | Sufficient without a justification. |
| N/A | Any required justification is present. |
| `?` or absent | Unsatisfied and classified as unanswered. |

A qualifying justification is at least five characters, is non-null, and does not start with literal `// `. Whitespace is not stripped. URL recognition uses case-sensitive `https?://[^/. ]+\.[^ ]` and also rejects that prefix. BadgeApp input validation handles whether N/A is permitted; scoring does not recheck it. Unexpected statuses fail the analysis. See the pinned [upstream scoring rules](https://github.com/ossf/best-practices-badge/blob/32447ea1c63d44c6b8bb749779979d5781d5a773/app/models/project.rb#L1831).

For `s` sufficient conditions among `n` active criteria, the score is zero when `s=0`, 100 when `s=n`, and otherwise `min(round_half_up(100*s/n), 99)`. Preserve recorded prerequisite answers when reconstructing scores. Cohort eligibility separately requires every previous level's recorded score to equal 100; attainment timestamps are not used as evidence of current attainment.

## Cohorts and statistics

Percentage cohorts use target scores 90–99, 95–99, or 98–99. Remaining-count cohorts use one, one-to-three, or one-to-five unsatisfied conditions, without a percentage cutoff. Completed records are excluded. These slices overlap; counts across slices must not be added.

Response links use the ordinary search filters. For a group with one to `k` criteria remaining out of `n`, the progress bounds are the rounded scores for `n-k` and `n-1` sufficient conditions, using the scoring rule above, plus the tier offset (0 for Passing, 100 for Silver, 200 for Gold). The criterion count comes from the loaded finding. With the current catalog's 67 Passing, 55 Silver, and 23 Gold criteria, the bounds are:

| Criteria remaining | Passing | Silver | Gold |
| --- | --- | --- | --- |
| 1 | 99–99 | 198–198 | 296–296 |
| 1–3 | 96–99 | 195–198 | 287–296 |
| 1–5 | 93–99 | 191–198 | 278–296 |

These links search the current response archive and can be refined or shared through the UI. They do not carry a Findings generation or a stored project group. The search includes all answer statuses for the selected criterion within the progress range; it does not repeat the study's scoring verification or restrict results to assessments where that particular criterion is unsatisfied. Search results can therefore differ from the study's counts.

Every cohort excludes unfinished prerequisites and any mismatch between reconstructed and recorded scores through the target level. Counts reconcile as `candidates = prerequisite_excluded + eligible` and `eligible = score_mismatch_excluded + verified`. A percentage cutoff can yield an empty cohort because scores are discrete.

For each criterion, count affected assessments once and divide by the verified cohort size. Count cases where it is the sole remaining condition, and retain reason categories: MUST Unmet, unanswered, missing required Met URL, missing Met justification, missing N/A justification, and insufficient Unmet SHOULD justification. Rank by affected count descending, then criterion ID. Zero-count criteria remain; empty-denominator percentages are null. An assessment may contribute to several criteria, so shares need not total 100%.

## Run and outputs

```sh
venv/bin/python findings/requirements/run.py --snapshot data/raw/daily/projects.json \
  --aggregate-only --output-dir findings/requirements/results/example
```

`rankings.csv` contains percentage-cohort counts; `remaining-rankings.csv` contains remaining-count cohorts. `summary.json` records aggregate population and cohort checks; `provenance.json` identifies the inputs and files. Omit `--aggregate-only` for runtime bundles with original evidence. See [shared reproduction and retention rules](../README.md).
