# UI conventions

The Vue interface uses [Element Plus](https://element-plus.org/en-US/component/overview.html) for interactive controls. Import components explicitly and load their styles in `web/src/main.ts`. Shared application components preserve domain behavior: `LookupField` handles remote suggestions, `FindingSelect` preserves typed filter values, `FindingSortControls` pairs a sort field with its direction, and `SelectionChip` gives selected filters a consistently named removal action.

## Controls and layout

- Use tabs to switch between panels, segmented choices for short mutually exclusive filters, and selects for longer lists. Labels describe the selection; placeholders give examples rather than replacing labels.
- Use checkboxes for independent choices, a switch for the justifications mode, and separate date pickers for open-ended date bounds. Progress uses a range slider with named endpoints.
- Use standard buttons for actions and link-style buttons for actions within tables or prose. Use anchors for navigation and downloads with stable URLs. Keep action labels consistent across studies.
- Keep tables as semantic HTML with captions, row/column headers, and `aria-sort`. Their specialized chart and detail interactions do not require Element Plus's table abstraction. Charts retain their existing SVG and accessible descriptions.
- Independent disclosures use the shared `AnimatedDisclosure` component and native `details` semantics. Modal content uses `ElDialog`. Tooltips supplement visible labels and accessible descriptions.
- Preserve explicit loading, empty, and error states near the affected content. The API's incremental result loading uses a “Load more” action; numbered pagination would imply navigation the API does not provide.

## Theme

`web/src/style.css` defines the application palette, typography, and spacing. `web/src/element-theme.css` maps those tokens to Element Plus and applies shared control styling. Tokens live at the document root so dialogs and menus teleported outside the app retain the theme.

Change `--rr-accent` to change the interaction accent and its derived focus, highlight, and Element Plus shades. Surface, text, border, and semantic status colors remain separate decisions. Check text contrast and selected, focused, disabled, and hover states after a palette change; changing the accent alone does not establish contrast compliance.

Use the shared tokens in component styles rather than adding literal colors. Serif text carries headings and reading content; the control font handles inputs, labels, and compact metadata. Control groups use layout gaps rather than margins tied to adjacent button markup.

## Verification

Run `make frontend-check` for lint, type checking, tests, coverage, and the production build. Test domain events through component contracts and cover keyboard/focus behavior with real controls. Use semantic roles or stable test IDs instead of selectors tied to Element Plus's internal markup.

Review the rendered Responses and each Findings view at desktop and narrow widths. Exercise teleported menus, date pickers, dialog dismissal and focus return, keyboard-only selection, and reduced motion. Check the production server as well as Vite so the site's Content Security Policy is exercised.
