# Design review: a public research resource

Review date: December 6, 2026. This document records the benchmark, design direction, and review criteria for the interface refinement following the blue palette work. The final implementation and verification record are described below.

## Benchmark

The references cover editorial research, open data discovery, and open-source analytical tools. Their useful patterns inform this interface; their branding and layouts are not templates to reproduce.

| Reference | Observed strength | Application here |
| --- | --- | --- |
| [Our World in Data: Data Explorers](https://ourworldindata.org/explorers) and [research home page](https://ourworldindata.org/) | Topic directories explain what can be explored, while question-led editorial entries connect interpretation to data. Serif headings, restrained navy, and a broad grid give research a recognizable publication structure. | Introduce each study through its question and purpose. Separate the collection, analytical controls, results, and methods through hierarchy and spacing. OWID is an open-data/public-research reference; its current tools use a custom source license, so it is not classified here as an open-source software example. |
| [Data Is Plural](https://www.data-is-plural.com/) | Specific descriptions and consistent archive rhythm make unfamiliar datasets approachable. A bounded reading measure and plain links keep attention on the material. Its [colophon](https://www.data-is-plural.com/colophon/) documents a deliberately lightweight site. | Use concise descriptions to invite exploration. Bound long prose, preserve familiar links, and let useful content carry the visual interest. |
| [Datasette examples](https://datasette.io/examples) | This open-source data publishing tool supports public archives and analytical interfaces. Examples connect search and facets to records, and maps to tabular evidence. | Keep counts, selections, filters, and source links close to the information they explain. Preserve the path from an aggregate view to its supported detail. |
| [Observable Plot](https://observablehq.github.io/plot/) | The open-source visualization library organizes explanation around marks, scales, and comparison. Its [accessibility guidance](https://observablehq.github.io/plot/features/accessibility) distinguishes chart labels, descriptions, and redundant decoration. | Give charts consistent titles, units, scope notes, and companion tables. Retain accessible descriptions and non-color encodings. Avoid decorative charts that imply measurements not present in the data. |

OpenAlex was considered, but its live interface returned a notice blocking automated browser access. No claims about its rendered interface inform this review.

## Original weaknesses

- The 920px application shell left approximately 856px of content width after desktop gutters. This suited reading better than analytical tables, filters, and multi-series charts.
- The masthead introduction and independence statement used similarly prominent serif text, making purpose and provenance compete for attention.
- The Findings overview placed a long methodology paragraph before an undifferentiated list of study links. The range of questions was difficult to discover at a glance.
- Study navigation relied on a selector without showing the collection or the current study's position within it.
- Study headings, controls, summaries, charts, and tables had insufficient visual separation. Several independently styled studies needed a common rhythm.
- Response cards combined punch holes, stamped statuses, raised hover movement, and dealing animations. These competing motifs distracted from reading the evidence.

## Design direction

Treat the application as an editorial research atlas with a working archive. Keep the pale-blue paper, cobalt interactions, and serif identity established in the [color system](COLOR_SYSTEM.md). Use white surfaces for reading and analysis, fine rules for organization, and sans-serif typography for controls and compact metadata.

Engagement should come from clear research questions, visible analytical possibilities, and legible evidence. Avoid promotional hero claims, decorative statistics, unsupported conclusions, and project rankings that imply a judgment of quality or security. These assessments are reported data with limitations, not a universal scorecard.

Preserve the project's independence, attribution, licensing, methodology, and retrieval information. Give that context a deliberate place without allowing a large disclaimer to obscure the first useful action. The condensed Findings caveat remains visible; the longer explanation is available through a disclosure.

## Pass 1: shell and discovery

The current implementation expands the shell to 1248px, with bounded prose inside it. A publication line identifies Reponomics and links to source and methods. A two-column masthead pairs the title with the central research question, while the footer carries the independence statement and attribution.

The response archive gains a visible introduction and topic suggestions that run real text searches. The Findings directory uses six numbered, question-led entries with distinct topics, descriptions, and study titles. Desktop study navigation exposes the full collection; a labeled selector serves narrow screens. A skip link gives keyboard users direct access to the workspace.

This pass also quiets the evidence cards and loading feedback. Their role is to support repeated reading and filtering, with persistent status text and clear actions rather than ornamental movement.

## Pass 2: application-wide study alignment

Align all six studies around the same sequence: introduction and scope, controls, summary, chart, tabular detail, and method. Preserve each study's analytical distinctions while sharing typography, control grouping, table treatment, figure captions, and spacing.

Use additional width for labels and comparisons, not longer paragraphs. Keep numeric columns scannable with tabular numerals. Give selected rows a persistent indicator, keep chart encodings understandable without color discrimination, and preserve semantic table captions and sorting behavior. Review provenance and evidence disclosures as part of the same reading experience.

The review must include the response archive, project results, Findings directory, every study, and the About dialog. A polished landing view alone does not establish a coherent application.

## Pass 3: whole-application review

Rendered review found that the first shell pass still pushed search results too far down the page. A two-column desktop search area and tighter masthead brought the first response back into the initial viewport. The mobile review exposed truncated filter values and cramped Coupling and Missing URLs tables; single-column filters and named, keyboard-scrollable table regions resolved those issues without discarding columns.

The final pass grouped the About dialog into purpose, interpretation, contribution, and provenance sections. It also corrected component font shorthands that reset tabular numerals, confirmed focus moves to the selected study after directory navigation, and checked that the skip link leaves the selected study intact. No analysis rules, source values, exports, or restrictions on project-level evidence changed.

## Verification record

- `make frontend-check` passed: lint, Vue/TypeScript checking, all 291 tests across 27 files, coverage thresholds, and the production build. Statement coverage was 99.63%; branch coverage was 96.99%. New behavioral tests cover topic searches preserving filters and skip-link/study focus behavior.
- The compiled application was reviewed in Chromium at 1440, 1024, 768, 390, and 320px for Responses, the directory, and all six populated studies: 40 view/width combinations, with no document overflow, browser exceptions, or console errors. The production server was restarted after the final build to refresh its cached asset manifest.
- Populated charts and tables were inspected below the first viewport. Mapping and Coupling comparisons and language evidence were exercised at desktop and narrow widths, including closure and focus return. Project cards with nested response evidence were rendered with real data through the development-state harness.
- Example searches, date menus, desktop study links, the mobile selector, method and criterion disclosures, empty-state reset, failed-search retry, and About dismissal with focus return passed browser checks. The mobile About dialog remained within the viewport.
- Reduced-motion loading rendered without animation. A monochrome mapping-chart capture retained explicit labels and the agreement/difference pattern. Text and action colors retain the contrast relationships documented in the color system. Computed styles confirmed tabular figures in the study tables.
- Coupling's contained table responded to keyboard scrolling. The final fresh-page review confirmed that the skip link stays offscreen until focused.
- Review artifacts are stored locally under `output/design-review/` and `output/study-polish/`; generated screenshots and audit JSON are intentionally ignored by Git. The build retains the existing warning about the main JavaScript chunk exceeding 500kB.

This verification covers the implemented interface in Chromium, including responsive and interaction states. It is not a claim of formal accessibility certification or usability testing with research participants.
