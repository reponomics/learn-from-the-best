# Advanced search filters

Interaction model for criterion requirements and justification filters. The existing search behavior is documented in [Response search](SEARCH.md).

## Criterion properties

Provide four **Yes / No** toggle pairs, initially unselected:

| Label | Catalog field |
| --- | --- |
| N/A allowed | `na_allowed` |
| Justification required for N/A | `na_justification_required` |
| Justification required for Met | `met_justification_required` |
| URL required for Met | `met_url_required` |

Neither button selected leaves the property unconstrained. Yes requires it; No excludes it. Clicking the selected button clears it; clicking the other switches the choice. Conditions intersect and must match the same criterion-level definition within the selected badge levels.

The catalog enforces two implications: **N/A justification required → N/A allowed** and **Met URL required → Met justification required**. Selecting the stronger requirement as Yes sets the broader one to Yes; selecting the broader one as No sets the stronger one to No. Other compatible choices are preserved.

Releasing a selected button or removing a pill also clears a companion that would force that choice back: clearing N/A allowed clears N/A justification Yes, for example. Shared links infer omitted companions and reject contradictory pairs. Criterion requirements and response-text filters remain independent.

## Justification filters

Replace the Justifications / All responses toggle with conditional questions under **Advanced filters → Justification**:

```text
Has justification?               Yes / No
  If Yes: Has 5+ characters?      Yes / No
    If Yes: Contains URL-like text? Yes / No
```

Each question has two toggle buttons, **Yes / No**. Clicking the selected button releases it; neither selected means unconstrained. Selecting the other button switches the answer. Selecting Yes reveals the next question without selecting an answer for it; switching a parent to No or releasing it clears and hides its follow-ups. Selected buttons appear pressed in, with immediate hover and press feedback.

| Selection | Matches |
| --- | --- |
| All unconstrained | All responses |
| Justification: No | Responses without justification |
| Justification: Yes | Responses with any justification |
| Justification: Yes; 5+ characters: No | Justifications of 1–4 characters |
| Justification: Yes; 5+ characters: Yes | Justifications of at least five characters |
| Both Yes; URL-like text: No | Justifications of at least five characters without URL-like text |
| All Yes | Justifications containing URL-like text |

Criterion properties, recorded status, justification filters, and search text combine with AND. Users express descriptive conditions; satisfaction of a requirement follows from their combination.

## Search interaction

The search field remains enabled. An empty query browses responses; a text query searches justification text.

The latest conflicting action takes precedence:

- Typing search text changes **Has justification: No** to **Any**. Other compatible selections are preserved. This happens as typing begins, before the query reaches the minimum search length.
- Selecting **Has justification: No** clears the search text and all follow-up selections.

Controls and the shared-search URL update together to represent the resulting selection. The Advanced filters row shows active choices as check/× pills; Any is omitted. Clicking a pill removes its constraint and any dependent selections. The disclosure toggles from the remaining row area or its arrow; including its label; the criterion labels remain inert. Both sections use the shared YesNoToggle component with immediate state changes. N/A and Met each occupy a row on desktop and stack within their groups on mobile.

## Text matching

Presence means nonempty indexed justification text; the index omits whitespace-only responses. Length counts retained text without trimming. URL-like text uses BadgeApp’s case-sensitive pattern `https?://[^/. ]+\.[^ ]`. These are descriptive text properties, including text beginning with `// `; BadgeApp separately rejects that comment prefix when awarding points.
