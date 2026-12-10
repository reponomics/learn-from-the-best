# Missing required URLs

Which Metal assessments have Met answers with explanations but lack required URLs, and how often are these their only remaining conditions?

## Selection and scoring

Evaluate the OpenSSF Best Practices badge levels Passing, Silver, and Gold separately using the [reviewed catalog](../catalog/README.md) and the scoring functions shared with the [remaining-requirements study](../requirements/README.md). Include target-level scores from 0 through 99 and require every preceding level to be complete. These next-badge populations are disjoint. Reconstruct scores through the target level and exclude mismatches before counting matches.

A broad match has recorded status Met, a nonblank explanation, and the scoring failure `met_missing_url`. The qualified subset additionally passes upstream's justification check: at least five characters and no leading `// ` generated-hint prefix. URL recognition uses the same case-sensitive `https?://[^/. ]+\.[^ ]` pattern and rejects the same hint prefix. No link requests or semantic analysis are performed.

Count each assessment–criterion pair once. Criterion rankings count matching assessments; an assessment may appear under several criteria. Count an assessment as having **only URL conditions remaining** when its entire set of unsatisfied target-level criteria consists of qualified matches. Calculate the resulting score by adding those conditions to the satisfied count and applying the existing rounding rules, without changing statuses. The completion count requires zero other remaining conditions, rather than a rounded percentage. Summaries also show the distribution of missing-URL condition counts for these assessments.

Each row’s “Explore responses” link opens a standard shareable search for that criterion’s Metal answers marked Met, with a required URL, a qualifying justification, and no URL. The link uses the row’s badge level and its next-badge progress range: Passing 0–99, Silver 100–199, or Gold 200–299, including when the table shows all levels. These editable filters do not reproduce score verification or the condition that URLs are an assessment's only remaining requirements, so search counts can differ from the study.

## Public outputs

```sh
venv/bin/python findings/missing-urls/run.py \
  --snapshot data/raw/daily/projects.json \
  --output-dir output/aggregates/missing-urls
```

The runner always selects aggregate-only output: `summary.json`, `rankings.csv`, and `provenance.json`. No project identifiers, names, explanations, or individual attribution are included. Summary and table contents are generated; provenance records capture times, analysis time, and input/code/output hashes. The refresh pipeline also passes `--runtime` to generate the aggregate `missing-urls.json` API artifact in the same publication as the other studies. The UI shows qualified counts and can restrict criterion rankings to assessments with only URL conditions remaining; it offers no individual evidence view.

## Detailed review export

Use the same snapshot for the public and detailed outputs. The following example uses a capture acquired with `make fetch SNAPSHOT_DIR=data/raw/url-review`.

```sh
venv/bin/python findings/missing-urls/run.py \
  --snapshot data/raw/url-review/projects.json \
  --output-dir output/aggregates/missing-urls

venv/bin/python scripts/analyze_missing_urls.py \
  --snapshot data/raw/url-review/projects.json \
  --include-responses --output-dir output/review/missing-urls
```

The detailed export includes all broad matches and a qualification flag, assessment links, current and calculated scores, remaining-condition counts, original explanations, and supplied license and attribution fields. CSV text is escaped for spreadsheet use; the accompanying JSON preserves exact source strings. Without `--include-responses`, the candidate table omits explanations and attribution. Detailed exports stay under ignored `output/`; public result directories contain aggregates only. Keep the source license information with any shared detailed export, following the [licensing notes](../../docs/LICENSING.md).
