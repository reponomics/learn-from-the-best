# Advanced filter invariants

Keep selection semantics in `advanced-filters.ts`; components render normalized state and emit changes through that module. [Response search](SEARCH.md) documents the API and sharing contract.

## Selection rules

- Each boolean constraint has Yes, No, and unconstrained states. Activating the selected value releases it; changing a choice preserves compatible constraints.
- Criterion predicates intersect against one catalog definition within the selected levels. Preserve the implications `na_justification_required → na_allowed` and `met_url_required → met_justification_required`: selecting a stronger Yes entails the broader Yes, and selecting a broader No entails the stronger No. Releasing a value also releases a companion that would force it back. Shared links infer omitted companions and reject contradictions.
- Received points belongs to the Answer status tab and is independent of the recorded status and justification controls. Clearing that tab clears both status and points; clearing Advanced filters preserves points. Points and criterion requirements must match the same selected level, with each response returned once.
- Justification dependencies are presence → length → URL. Keep child controls visible but disabled until the parent is Yes. Changing a parent away from Yes clears descendants; enabling a child does not select a value for it.
- Criterion requirements, recorded status, text properties, and search text intersect. The latest conflicting edit wins: any typed text releases presence No; selecting presence No clears the query and descendants. Neither operation clears compatible requirements.
- Normalize before serialization and preserve the same selection through URL restoration. Empty search browses all responses; explicit text matches justification text. See [search links](SEARCH.md#search-links) for canonical and legacy URL handling.

## Shared controls and accessibility

Use `YesNoToggle` for boolean constraints, `SelectionChip` for removals, and `AnimatedDisclosure` with `:animated="false"` for the advanced panel. Reuse theme tokens and shared control insets. Use ✓/− for selected values and a separate × removal action. Resolve ambiguous affordances with visual state and accessible names, not instructional prose.

Retain native disclosure keyboard behavior, explicit toggle-group names, pressed/disabled states, visible focus, and focus return after chip removal. Keep field labels inert. Verify interactions through component contracts and rendered keyboard checks; include narrow widths and dependent-control states when checking layout.

## Text semantics

Justification properties follow BadgeApp's generic-comment rule: when the entire response begins with the literal prefix `// ` (two slashes followed by a space), presence, length, and URL properties are all false. This applies to the whole response, including subsequent lines. Leading whitespace before the prefix, `//` without the space, and markers inline or on later lines do not trigger this rule. Ordinary `https://` URLs remain eligible. See the pinned BadgeApp [justification check](https://github.com/ossf/best-practices-badge/blob/32447ea1c63d44c6b8bb749779979d5781d5a773/app/models/project.rb#L1861) and [URL check](https://github.com/ossf/best-practices-badge/blob/32447ea1c63d44c6b8bb749779979d5781d5a773/app/models/project.rb#L480).

For other responses, presence means nonempty indexed justification text; indexing omits whitespace-only responses. Length counts retained text without trimming. URL-like text uses the case-sensitive pattern `https?://[^/. ]+\.[^ ]`. Original response text, including generic comments, remains available for display and literal text search; the comment rule applies to the three justification-property filters. These filters check mechanical text requirements, not the quality of the evidence.

Maintain parity between single-project and SQL paths, results and counts, and pagination under combined filters. Cover aliases, level-specific definitions, missing status rows, text boundaries, and supported status representations with focused fixtures.
