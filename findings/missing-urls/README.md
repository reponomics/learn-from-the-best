# Missing required URLs

Which Metal assessments have Met answers with explanations but lack required URLs, and how often are these their only remaining conditions?

## Selection and scoring

The “Most common missing links” table counts assessments with a Met answer to a criterion that requires a URL at the selected Metal badge level, a justification of at least five characters, and no recognized URL. The justification must contain non-whitespace text and must not begin with the exact generated-hint prefix `// `. These are the same conditions used by the response search. Include assessments in the selected badge’s recorded tiered-progress range: Passing 0–99, Silver 100–199, or Gold 200–299. Exclude Gold-complete assessments at 300 and assessments with no recorded tiered progress. Within each range, other unfinished criteria and disagreement between recorded and reconstructed scores do not exclude an assessment. Count each assessment–criterion–level combination once; one assessment can appear in several rows.

Each row’s “Explore responses” link uses the same criterion, Metal badge level, Met status, URL requirement, justification presence and length, and missing-URL filters. It uses the same recorded tiered-progress range as the row. With the same snapshot and catalog, its response and assessment counts match that row’s count.

The opening figures answer a separate question: how many assessments have **only URL conditions remaining** before their next badge? For this subset, evaluate Passing, Silver, and Gold separately using the [reviewed catalog](../catalog/README.md) and the scoring functions shared with the [remaining-requirements study](../requirements/README.md). Include target-level scores from 0 through 99 and require every preceding level to be complete. These next-badge populations are disjoint. Reconstruct scores through the target level and exclude mismatches.

Within that next-badge population, a broad candidate has recorded status Met, a nonblank explanation, and the scoring failure `met_missing_url`. The qualified subset additionally passes upstream’s justification check: at least five characters and no leading `// ` generated-hint prefix. An assessment has only URL conditions remaining when its entire set of unsatisfied target-level criteria consists of qualified matches. Calculate the resulting score by adding those conditions to the satisfied count and applying the existing rounding rules, without changing statuses. The completion count requires zero other remaining conditions, rather than a rounded percentage. Summaries also show the distribution of missing-URL condition counts for these assessments.

Both analyses recognize URLs using the case-sensitive `https?://[^/. ]+\.[^ ]` pattern. No link requests or semantic analysis are performed.

## Public outputs

```sh
venv/bin/python findings/missing-urls/run.py \
  --snapshot data/raw/daily/projects.json \
  --output-dir output/aggregates/missing-urls
```

The runner always selects aggregate-only output: `summary.json`, `missing-link-rankings.csv`, `rankings.csv`, and `provenance.json`. The missing-link rankings cover assessments in each badge’s in-progress range; the legacy `rankings.csv` contains the separate next-badge candidate and completion-subset counts. No project identifiers, names, explanations, or individual attribution are included. Summary and table contents are generated; provenance records capture times, analysis time, and input/code/output hashes. The refresh pipeline also passes `--runtime` to generate the aggregate `missing-urls.json` API artifact in the same publication as the other studies. The UI shows completion-subset figures followed by missing-link rankings for assessments progressing toward each badge. Individual answers are accessible through each row’s matching response-search link. Older version 1 runtime artifacts remain readable but do not supply the new rankings; refresh the publication to populate them.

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
