# Languages across badge levels

Which implementation languages are most common at each badge level? This method uses the recorded free-text field rather than inspecting repositories.

The web finding, **Languages across badge levels**, compares recorded languages across the highest-badge groups: Passing, Silver, and Gold. **Compare a language** starts with Shell and lets readers choose another recorded label to compare across the same groups. All counts come from the loaded publication. Response links open the current searchable archive with the selected language and highest-badge range; that archive may have a different capture date from this analysis.

## Population and normalization

Each assessment ID is one unit. Highest-badge cohorts are disjoint: Passing has `tiered_percentage` 100–199, Silver 200–299, and Gold 300. The cumulative alternative uses at least Passing (≥100), Silver (≥200), or Gold (=300). Records below Passing (0–99) are excluded; projects working toward Silver or Gold remain in their highest achieved badge group. The study uses recorded progress and does not reconstruct criterion scores.

The parser in `scripts/project_languages.py` splits comma-separated fields, trims surrounding whitespace, case-folds comparison keys, applies a small explicit alias map, and deduplicates each assessment's labels. It removes `(CII estimate)` while retaining that annotation in runtime evidence. Display spelling is canonical where defined; otherwise use the most frequent spelling among badge holders, with a lexical tie-break.

Blank or null fields are unknown. Exactly `-` after trimming means no implementation language. Other content remains reported, including qualifiers and punctuation. The parser does not split `C/C++`, merge `Shell`, `Bash`, and `sh`, strip arbitrary annotations, repair punctuation, or reinterpret `-(None)` as `-`. Category labels can therefore include build formats, markup, ambiguous composites, and short freeform descriptions.

## Counts and ranks

Each assessment counts once per normalized label. Percentages divide by every assessment in the selected badge cohort, including unknown and explicitly absent language fields. Multilingual records contribute to multiple rows, so shares need not sum to 100%; an empty cohort has null percentages.

Ranks use competition ranking: equal counts share a rank and subsequent positions skip ties (1, 1, 3). Zero counts are unranked. Compute ranks across all labels before search, display filtering, or truncation. Highest-badge and cumulative cohorts must not be mixed.

## Run and outputs

```sh
venv/bin/python findings/languages/run.py --snapshot data/raw/daily/projects.json \
  --aggregate-only --output-dir findings/languages/results/example
```

`rankings.csv` contains all labels and both grouping modes, with denominators and percentages. `summary.json` contains population and cohort totals; `provenance.json` identifies the inputs and files. Spreadsheet-formula-like labels receive a leading apostrophe in CSV only. Omit `--aggregate-only` for the runtime bundle retaining original per-project language entries. See [shared reproduction and retention rules](../README.md).
