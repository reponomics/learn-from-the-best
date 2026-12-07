# UI conventions

The Vue interface uses [Element Plus](https://element-plus.org/en-US/component/overview.html) for interactive controls. Import components explicitly and load their styles in `web/src/main.ts`. Shared application components preserve domain behavior: `LookupField` handles remote suggestions, `FindingSelect` preserves typed filter values, `FindingSortControls` pairs a sort field with its direction, and `SelectionChip` gives selected filters a consistently named removal action.

## Controls and layout

- Treat the interface as a public research publication. The [design review](DESIGN_REVIEW.md) records the benchmark, design decisions, and verification. Keep research questions, exact values, and source context prominent; avoid decorative statistics or quality rankings.
- Use the 1248px outer shell for the analytical workspace and bound prose independently. On wide screens, search and filters sit side by side; narrow screens stack them. The Findings directory uses question-led entries, with persistent study links on desktop and a labeled selector on phones.
- Use tabs to switch between panels, segmented choices for short mutually exclusive filters, and selects for longer lists. Labels describe the selection; placeholders give examples rather than replacing labels.
- Use checkboxes for independent choices, a switch for the justifications mode, and separate date pickers for open-ended date bounds. Progress uses a range slider with named endpoints.
- Use standard buttons for actions and link-style buttons for actions within tables or prose. Use anchors for navigation and downloads with stable URLs. Keep action labels consistent across studies.
- Keep tables as semantic HTML with captions, row/column headers, and `aria-sort`. Their specialized chart and detail interactions do not require Element Plus's table abstraction. Charts retain their existing SVG and accessible descriptions.
- Lead findings with a plain question and clear data. The [Findings editorial review](FINDINGS_EDITORIAL_REVIEW.md) records the requirements finding's iterations. Its current presentation uses a short comparison, one selected data point, and a wider-group comparison before a full table. Prefer actual criterion wording to paraphrase, minimize narration, and keep technical explanations in the linked method. Share typography, provenance, and interactions while choosing figures to suit the question.
- Inside analytical explorers, use grouped controls, a cohort summary, charts, tables, and methodology. Use `study-controls` and `study-figure` from `finding-layout.css` for common surfaces. Keep wide tables inside named, keyboard-scrollable regions with a visible narrow-screen scroll cue.
- Put a figure’s subject and population in its heading and direct labels. Avoid repeated questions, reading instructions, and notes that merely restate visible numbers. Use `study-section-heading` and `study-takeaway` for section context and a featured observation; important counts belong at reading size or larger.
- Keep chart labels, values, and marks together: 4–8px within an observation, 16–24px between observations. Use the shared `study-chart-label`, `study-chart-value`, `study-chart-count`, and `study-chart-track` roles. `FindingShareRows` supplies compact rankings and full-width aligned comparisons on a fixed percentage scale; groups use their own explicit denominators. Preserve real ties and distinguish zero from missing data. Do not reserve blank label lines just to align unrelated cards.
- Throughout the requirements study, italic names distinguish criteria from ordinary descriptions, including chart labels, headings, prose references, and table rows. Use the hatched `study-remaining-track` treatment for remaining requirements, keeping it visually distinct from solid completion bars. Every numeric table column pairs its count with a share and mark; both columns use the selected group's denominator. Calculate displayed shares from exact counts to avoid rounding a percentage twice.
- Independent disclosures use the shared `AnimatedDisclosure` component and native `details` semantics. Modal content uses `ElDialog`. Tooltips supplement visible labels and accessible descriptions.
- Preserve explicit loading, empty, and error states near the affected content. The API's incremental result loading uses a “Load more” action; numbered pagination would imply navigation the API does not provide.
- Responses provides general answer-status filters independently of badge scores. A finding may pass an exact project group into this workspace, visibly labeled and independently removable; retain the ordinary filters so readers can investigate further. The requirements table uses a single full-width expansion row for criterion text and a link to that group's responses.
- Criterion disclosures use compact Element Plus tags for the requirement level and non-default constraints. Omit false flags and implied constraints: “N/A justification” includes N/A permission, and “URL for Met” includes its justification requirement. Keep tags within one or two lines on mobile. Rules remain specific to the badge level; findings use the matching catalog revision.

## Theme

`web/src/style.css` defines the application palette, typography, and spacing. `web/src/element-theme.css` maps those tokens to Element Plus and applies shared control styling. Tokens live at the document root so dialogs and menus teleported outside the app retain the theme.

The [color system](COLOR_SYSTEM.md) documents the pale-blue paper background, cobalt interactions, semantic and chart roles, measured contrast, and proposed dark-mode mappings. Keep texture on the page background and reading surfaces opaque; preserve labels, border styles, and other cues that make state understandable without color discrimination. Dark mappings are a specification only; the live theme remains light.

Change `--rr-accent` to change the interaction accent and its derived focus, highlight, and Element Plus shades. Surface, text, border, and semantic status colors remain separate decisions. Check text contrast and selected, focused, disabled, and hover states after a palette change; changing the accent alone does not establish contrast compliance.

Use the shared tokens in component styles rather than adding literal colors. Upright serif text carries study headings and reading content; italic type identifies the publication and named criteria within the requirements study. The control font handles inputs, labels, chart captions, and compact metadata. Use tabular figures for numeric comparisons. Control groups use layout gaps rather than margins tied to adjacent button markup.

## Verification

Run `make frontend-check` for lint, type checking, tests, coverage, and the production build. Test domain events through component contracts and cover keyboard/focus behavior with real controls. Use semantic roles or stable test IDs instead of selectors tied to Element Plus's internal markup.

Review the rendered Responses and each Findings view at desktop and narrow widths. Exercise teleported menus, date pickers, dialog dismissal and focus return, keyboard-only selection, and reduced motion. Check the production server as well as Vite so the site's Content Security Policy is exercised.

For `/#findings/requirements`, repeat these states when changing the study or its shared components:

- **Figures:** the three badge cards, continuity figure, and wider-group comparison at 1440px, 768px, 390px, and 320px. Inspect long italic criterion names, percentage/count alignment, and marks at the mobile layout transition.
- **Explorer:** all three badge levels with exactly one, one to three, and one to five remaining; both sort columns in both directions; zero-count rows; a long expanded criterion and its rule tags. Check headers and focus rings at 320px and keyboard scrolling inside the table.
- **Navigation:** provenance disclosure, response links with ordinary and modified clicks, return to Findings, and CSV export in the displayed order. Keep the active selection when visiting another workspace view.
- **Recovery:** delay a cohort request while the explorer is near the bottom of the viewport, then fail and retry it. The results region must retain its space, the export must be disabled, and old rows must not appear under the new selection. Check empty groups at both narrow and widest thresholds; only offer a wider group when one exists.

Component tests cover share calculations, sorting, response-link behavior, and loading/error/empty contracts. Screenshot inspection remains manual; a recurring capture harness would need isolated fixtures for the figures, all explorer thresholds, and recovery states. Keep temporary captures under `output/playwright/` and remove them after review unless retaining a requested preview.
