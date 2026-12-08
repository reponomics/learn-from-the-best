# Advanced filter invariants

Keep selection semantics in `advanced-filters.ts`; components render normalized state and emit changes through that module. [Response search](SEARCH.md) documents the API and sharing contract.

## Selection rules

- Each boolean constraint has Yes, No, and unconstrained states. Activating the selected value releases it; changing a choice preserves compatible constraints.
- Criterion predicates intersect against one catalog definition within the selected levels. Preserve the implications `na_justification_required → na_allowed` and `met_url_required → met_justification_required`: selecting a stronger Yes entails the broader Yes, and selecting a broader No entails the stronger No. Releasing a value also releases a companion that would force it back. Shared links infer omitted companions and reject contradictions.
- Justification dependencies are presence → length → URL. Keep child controls visible but disabled until the parent is Yes. Changing a parent away from Yes clears descendants; enabling a child does not select a value for it.
- Criterion requirements, recorded status, text properties, and search text intersect. The latest conflicting edit wins: any typed text releases presence No; selecting presence No clears the query and descendants. Neither operation clears compatible requirements.
- Normalize before serialization and preserve the same selection through URL restoration. Empty search browses all responses; explicit text matches justification text. See [search links](SEARCH.md#search-links) for canonical and legacy URL handling.

## Shared controls and accessibility

Use `YesNoToggle` for boolean constraints, `SelectionChip` for removals, and `AnimatedDisclosure` with `:animated="false"` for the advanced panel. Reuse theme tokens and shared control insets. Use ✓/− for selected values and a separate × removal action. Resolve ambiguous affordances with visual state and accessible names, not instructional prose.

Retain native disclosure keyboard behavior, explicit toggle-group names, pressed/disabled states, visible focus, and focus return after chip removal. Keep field labels inert. Verify interactions through component contracts and rendered keyboard checks; include narrow widths and dependent-control states when checking layout.

## Text semantics

Presence means nonempty indexed justification text; indexing omits whitespace-only responses. Length counts retained text without trimming. URL-like text uses the case-sensitive pattern `https?://[^/. ]+\.[^ ]`. These properties describe text, including a `// ` prefix; BadgeApp separately rejects that prefix when awarding points.

Maintain parity between single-project and SQL paths, results and counts, and pagination under combined filters. Cover aliases, level-specific definitions, missing status rows, text boundaries, and supported status representations with focused fixtures.
