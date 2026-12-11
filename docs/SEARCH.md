# Response search

BadgeApp is the OpenSSF Best Practices badge assessment software running at [bestpractices.dev](https://www.bestpractices.dev).

A "response," here, generally refers to the text that is entered by a bestpractices.dev user into the "justification" field that typically accompanies a criterion in the assessment UI. For criteria that have a non-"?" value, it is also used to refer to the assessment's "status," especially when the justification is absent. More broadly, it can easily be read as: "whatever the user has submitted for this criterion, if they have submitted anything."

## Search and filters

An empty search browses responses with or without justification; entering text matches justification text. The filter tabs apply narrowing conditions over the result set. Multiple selections within one field match any selected value (OR). Separate constraints intersect (AND), including Metal and Baseline score ranges and criterion and category selections, even when they share a tab. The **Criterion**, **Language**, and **Project** filter tabs accept multiple selections, shown as individually removable chips.

**Responses** matches literal, case-insensitive substrings of 3–200 characters. With justifications required, global results preserve project order from the snapshot (starting from 1, ascending; this generally corresponds to the date that the project was registered on the website) and follow upstream criterion presentation order within each project, with 30 responses per page. If a criterion ID is shared across multiple levels, it will appear in the order of its lowest applicable level.

**Advanced filters** provides Yes / No toggle buttons for criterion requirements and justification properties; neither selected means unconstrained. Justification constraints cover any text, at least five characters, and URL-like text; dependent controls require their parent to be Yes. Compact pills show active choices. Selecting no justification clears search text; typing clears that conflicting choice. See [the interaction model](SEARCH_FILTER_DESIGN.md).

**Answer status** filters the recorded answer: Met, Unmet, N/A, `?` (unanswered), or No status. Multiple choices match any selected status. **Received points** independently selects Yes or No according to the scoring rules; neither selected leaves points unrestricted. For a criterion shared across selected levels, a response matches if it receives the requested points outcome at any of those levels, and appears once. For example, a Met answer can receive no points when required justification or a URL is missing.

Links from a finding can open Responses with an exact project group and its criterion already selected. The group appears above the filter tabs and can be removed without clearing the other filters. Group links preserve their published cohort on reload; further refinements are retained when switching tabs within the session.

**Languages** selects exact membership in BadgeApp's recorded `implementation_languages` field; "C" does not match "C++." One-character searches such as "C" and "R" are acceptable. The index preserves the original field, splits comma-separated entries, normalizes capitalization and a small explicit alias set, and retains CII-estimate annotations. Ambiguous entries remain literal choices. Missing or blank values and an explicit `-` remain separate **Unknown language** and **No implementation language** choices.

Responses are presented on separate cards with the full response text, criterion wording, and links to the assessment on bestpractices.dev. Cards with justification text include the author credit supplied by the BadgeApp API. The interface shows when the data was retrieved; the live assessment may have changed since then.

## Search links

Search sharing is always enabled. Valid selections replace the Responses fragment without adding history entries; invalid drafts retain the previous valid fragment and cannot be copied. Restore a shared selection before issuing requests, and reject invalid links without running a broader search. Pagination and expanded cards are not serialized.

For example, this fragment selects the Passing `test_policy` criterion, searches for the literal text `automated tests`, and restricts Metal progress to an inclusive 100–199:

```text
/#responses?search=1&q=automated+tests&metal_level=passing&baseline_level=all&criterion=test_policy&gteq=100&lteq=199&include_empty=1
```

Canonical copied links contain the origin, pathname, and search fragment. Address-bar updates preserve existing page query parameters; copies omit them. Older `?share=1` links and standalone Findings group/language links remain accepted. Flush pending selection edits before switching views and cancel queued writes on navigation or unmount. Links query the currently connected dataset and expose readable filter values; the format remains experimental.

## API

Response routes are `/api/search` and `/api/count`.

The response search/count APIs accept repeated `project=<positive ID>` and `criterion=<identifier>` parameters, matching any value within each facet. `include_empty=1` includes recorded criteria without justification alongside populated responses, even without a project filter. A nonempty `q` requires matching justification text. Pagination uses opaque `next_after` values: row-ID cursors for ordinary global browsing, offsets for singleton project browsing and justification-optional browsing. Singleton projects use badge order; justification-optional browsing across projects uses project ID and criterion ID order.

Advanced filters accept `0` (No) or `1` (Yes), with omission meaning Any: `na_allowed`, `na_justification_required`, `met_justification_required`, `met_url_required`, `justification_present`, `justification_length`, `justification_url`, and `received_points`. Criterion properties and the points outcome must match the same definition within the selected levels. Justification properties exclude responses beginning with the literal generic-comment prefix `// `, following BadgeApp's rule: such responses match No for presence, length, and URL, even if they contain text or links on subsequent lines. Original comments remain visible and searchable. These filters apply to both search results and counts; see [text semantics](SEARCH_FILTER_DESIGN.md#text-semantics) for exact boundaries.

The UI sends `include_empty=1`; the API retains its justification-only default when this parameter is omitted. For example, `/api/search?include_empty=1&justification_present=0` finds responses without justification. Direct API text-property predicates may be independent, such as `justification_url=0`; shared links follow the UI's normalized selection rules.

Repeated `status` parameters select any of `Met`, `Unmet`, `N/A`, `?`, or `No status`. The filter applies consistently to populated and empty responses, counts, and pages. Numeric BadgeApp enum values are normalized to these names; the index builder's legacy `None` string is treated as No status.

An exact requirements group uses `response_group=requirements`, `group_level=passing|silver|gold`, `group_remaining=1|3|5`, `group_criterion=<identifier>`, and `group_generation=<published generation>`. All five fields are required together. The server selects project IDs from the published group whose failures include the selected criterion, then intersects ordinary response filters. An empty group returns zero matches. The finding and response archive must have the same source snapshot; a missing or replaced publication cannot silently broaden the search.

All response/project search and count routes also accept repeated `language` parameters (matching any selected language), using the normalized key returned by `/api/languages?q=` (for example, `python`, `c`, or URL-encoded `c++`). Special keys `@unknown` and `@none` select missing language information and explicitly no implementation language respectively. Omit the parameter to remove the filter. Suggestions return `{languages: [{id, label, count}], total, has_more}`, capped at eight; empty input shows popular choices. Exact membership combines with all other project filters and is included in both count-cache keys. Selected project responses expose `project.implementation_languages` with the original `raw` field, `state`, `annotations`, and ordered normalized `languages`.

For tiered filtering, supply both `gteq` and `lteq`, satisfying `0 <= gteq <= lteq <= 300`. The API accepts empty text with a range and includes both endpoints. Explicit ranges exclude unknown percentages; the UI's default full span omits these parameters and leaves all projects eligible.

## Index and matching semantics

The index uses SQLite FTS5 trigram candidates followed by literal substring verification. Search case-folds text without removing accents or normalizing Unicode. Punctuation is literal, not wildcard syntax. Queries without a three-character literal segment fall back to a scan. Original text is retained for display.

The index builder streams the downloader's one-project-per-line JSON array and retains source records for evidence. The index includes all project, criterion, language, progress, and date indexes. It precomputes justification length and URL qualification, and points outcomes per criterion and level, using the same scoring rules as the hurdle findings. Refresh the index after changing the snapshot, catalog, or scoring rules.
