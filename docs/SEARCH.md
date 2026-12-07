# Response search

BadgeApp is the OpenSSF Best Practices badge assessment software running at [bestpractices.dev](https://www.bestpractices.dev).

A "response," here, generally refers to the text that is entered by a bestpractices.dev user into the "justification" field that typically accompanies a criterion in the assessment UI. For criteria that have a non-"?" value, it is also used to refer to the assessment's "status," especially when the justification is absent. More broadly, it can easily be read as: "whatever the user has submitted for this criterion, if they have submitted anything."

## Search and filters

The search field matches response text when the "Justifications" toggle is enabled; if the toggle is set to "All Responses," the results contain responses with or without justifications. The filter tabs apply narrowing conditions over the result set. Multiple selections within one field match any selected value (OR). Separate constraints intersect (AND), including Metal and Baseline score ranges and criterion and category selections, even when they share a tab. The **Criterion**, **Language**, and **Project** filter tabs accept multiple selections, shown as individually removable chips.

**Responses** matches literal, case-insensitive substrings of 3–200 characters. With justifications required, global results preserve project order from the snapshot (starting from 1, ascending; this generally corresponds to the date that the project was registered on the website) and follow upstream criterion presentation order within each project, with 30 responses per page. If a criterion ID is shared across multiple levels, it will appear in the order of its lowest applicable level.

**Justifications:** The "Justifications" toggle, below the search field, determines whether the result set should include all responses that match the other filters, or only those that have non-empty justification bodies. The search input is enabled only when the "Justifications" toggle is enabled.

**Answer status** filters the recorded answer: Met, Unmet, N/A, `?` (unanswered), or No status. Multiple choices match any selected status. This works independently of badge scores and the Justifications toggle; choose All responses to include answers without text.

Links from a finding can open Responses with an exact project group and its criterion already selected. The group appears above the filter tabs and can be removed without clearing the other filters. Group links preserve their published cohort on reload; further refinements are retained when switching tabs within the session.

**Languages** selects exact membership in BadgeApp's recorded `implementation_languages` field; "C" does not match "C++." One-character searches such as "C" and "R" are acceptable. The index preserves the original field, splits comma-separated entries, normalizes capitalization and a small explicit alias set, and retains CII-estimate annotations. Ambiguous entries remain literal choices. Missing or blank values and an explicit `-` remain separate **Unknown language** and **No implementation language** choices.

Responses are presented on separate cards with the full response text, criterion wording, and links to the assessment on bestpractices.dev. Cards with justification text include the author credit supplied by the BadgeApp API. The interface shows when the data was retrieved; the live assessment may have changed since then.

## Experimental search links

Add `?share=1` before the URL's `#` to enable search sharing. As valid search text and filters change, the Responses fragment updates automatically; **Copy search link** copies the current search once its results have loaded. Opening the link restores the filters and queries the database currently connected to the app. Pagination and expanded cards are not saved.

For example, this fragment selects the Passing `test_policy` criterion, searches for the literal text `automated tests`, and restricts Metal progress to an inclusive 100–199:

```text
/?share=1#responses?search=1&q=automated+tests&metal_level=passing&baseline_level=all&criterion=test_policy&gteq=100&lteq=199
```

The feature and link format are experimental. Links carry the current API filter parameters in the fragment; they are readable and editable, not private. Invalid or oversized shared searches show an error instead of running a partially restored search. Findings visibility is unchanged.

## API

Response routes are `/api/search` and `/api/count`.

The response search/count APIs accept repeated `project=<positive ID>` and `criterion=<identifier>` parameters, matching any value within each facet. `include_empty=1` includes recorded criteria without justification alongside populated responses, even without a project filter. A nonempty API `q` still requires matching text; the UI clears `q` when enabling this option. Pagination uses opaque `next_after` values: row-ID cursors for ordinary global browsing, offsets for singleton project browsing and justification-optional browsing. Singleton projects use badge order; justification-optional browsing across projects uses project ID and criterion ID order.

Repeated `status` parameters select any of `Met`, `Unmet`, `N/A`, `?`, or `No status`. The filter applies consistently to populated and empty responses, counts, and pages. Numeric BadgeApp enum values are normalized to these names; the index builder's legacy `None` string is treated as No status.

An exact requirements group uses `response_group=requirements`, `group_level=passing|silver|gold`, `group_remaining=1|3|5`, `group_criterion=<identifier>`, and `group_generation=<published generation>`. All five fields are required together. The server selects project IDs from the published group whose failures include the selected criterion, then intersects ordinary response filters. An empty group returns zero matches. The finding and response archive must have the same source snapshot; a missing or replaced publication cannot silently broaden the search.

All response/project search and count routes also accept repeated `language` parameters (matching any selected language), using the normalized key returned by `/api/languages?q=` (for example, `python`, `c`, or URL-encoded `c++`). Special keys `@unknown` and `@none` select missing language information and explicitly no implementation language respectively. Omit the parameter to remove the filter. Suggestions return `{languages: [{id, label, count}], total, has_more}`, capped at eight; empty input shows popular choices. Exact membership combines with all other project filters and is included in both count-cache keys. Selected project responses expose `project.implementation_languages` with the original `raw` field, `state`, `annotations`, and ordered normalized `languages`.

For tiered filtering, supply both `gteq` and `lteq`, satisfying `0 <= gteq <= lteq <= 300`. The API accepts empty text with a range and includes both endpoints. Explicit ranges exclude unknown percentages; the UI's default full span omits these parameters and leaves all projects eligible.

## Index and matching semantics

The index uses SQLite FTS5 trigram candidates followed by literal substring verification. Search case-folds text without removing accents or normalizing Unicode. Punctuation is literal, not wildcard syntax. Queries without a three-character literal segment fall back to a scan. Original text is retained for display.

The index builder streams the downloader's one-project-per-line JSON array and retains source records for evidence. The index includes all project, criterion, language, progress, and date indexes.
