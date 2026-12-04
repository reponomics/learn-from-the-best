# Project mentions

Which projects holding at least Passing are referenced in assessment explanations? Targets have recorded integer `tiered_percentage >= 100`. Sources include all assessments and every nonblank `*_justification` field, including retired criteria; names and descriptions outside those fields are not searched. Inclusion does not depend on scoring credit.

## Units and matching

A response is an assessment ID plus canonical criterion ID. Collapse known aliases and shared-level fields using the [reviewed catalog](../catalog/README.md); conflicting aliases fail generation. Preserve unknown and retired IDs. Count each target once per matching response, count non-overlapping occurrences separately, and count distinct citing assessment IDs. These are three different measures.

| Mode | Rule |
| --- | --- |
| URL | Match explicit HTTP(S) URLs against recorded repository, homepage, and badge-assessment identities. |
| Name | Match reviewed aliases or eligible complete names outside URL spans, case-insensitively with Unicode word boundaries. |
| Combined | Union of URL and name matches without counting the same response twice. |

Self means source and target assessment IDs are equal; external means they differ. Related repositories with different IDs remain external. The finding uses only `scope=external` and defaults to name matching. Its “Count by” control chooses matching responses or distinct mentioning project IDs: several responses from one source assessment count once per target in the project view. Charts, tables, comparisons, and UI exports use this external scope. The analysis scripts and API support all scopes; API callers omitting parameters retain `url`/`all` defaults. Specify both parameters when reproducing a selected view.

## URL identities

Normalize scheme, host case, leading `www.`, trailing slash and `.git`, and percent-encoded paths. GitHub paths are case-insensitive; other paths preserve case. Ignore fragments and query strings. Require host equality and a complete path boundary, so a repository identity matches files beneath it but not a similarly prefixed repository name.

Exclude common placeholder/service roots and GitHub, GitLab, or Bitbucket account roots with fewer than two path segments. When several identities match, the longest path wins. If that identity belongs to multiple eligible targets, leave it unattributed without falling back to a broader parent identity. No redirects or external enrichment are performed; bare domains without HTTP(S) are not matched.

## Name candidates

Skip every extracted URL span, including URLs that match no target. Nested aliases for the same target count once. Automatic attribution excludes unreviewed names with fewer than four word characters, names shared by any assessments, and the explicit generic-name list in `scripts/mention_matching.py`. Those targets remain eligible for URL matching.

[aliases.json](aliases.json) defines reviewed target IDs, expected repositories, aliases, and limitations. A changed repository identity fails generation until reviewed. Matching is not fuzzy. Broad language or ecosystem names can remain ambiguous even when a unique badged target is assigned.

## Run and outputs

```sh
venv/bin/python findings/mentions/run.py --snapshot data/raw/daily/projects.json \
  --aggregate-only --output-dir findings/mentions/results/example
```

`rankings.csv` contains all nine combinations of matching mode and self/external scope, with response, occurrence, and citing-assessment counts. `summary.json` contains population counts and ranked-target totals for each mode and scope; `provenance.json` records the acquisition, reviewed input identities, and output checksums. Omit `--aggregate-only` for the runtime bundle and separate original-response evidence stream. See [shared reproduction and retention rules](../README.md).
