# Color system

The interface uses pale blue paper, white reading surfaces, navy text, and cobalt interactions. The requested reference, `#e6e6f49e`, is a lavender tint at approximately 62% opacity; over white it resolves to approximately `#f0f0f8`. The opaque page color `#edf0fb` makes that direction slightly bluer and gives it a predictable appearance independent of the underlying surface.

The implemented source of truth is `web/src/style.css`; `web/src/element-theme.css` maps application roles into Element Plus, including teleported menus and dialogs. These colors were developed for this interface. No external palette is required.

## Audit and intent

The former page ground (`#f2f4e6`) and Met stamp (`#2e5a37`) introduced yellow-green and green into an otherwise blue interface. The repaint replaces both, strengthens the interaction accent, and keeps reading surfaces white. Secondary chart bars formerly reused a border color with only 2.46:1 contrast against their tracks. Translucent scatter marks measured approximately 2.90:1 against their panel. Dedicated chart colors and opaque marks correct those weaknesses.

The page alone receives a static, fine woven-paper texture and a broad blue wash. Cards, controls, charts, and dialogs stay opaque so texture does not compete with dense content. The texture uses CSS gradients without image downloads, animation, or an overlay intercepting pointer events.

## Tonal scales

The blue scale below is implemented as `--rr-blue-50` through `--rr-blue-950`. Neutral, amber, and rose columns document compatible design ramps; only named semantic and surface colors are currently exposed as CSS tokens. Do not introduce every ramp value into components indiscriminately.

| Step | Blue | Cool neutral | Amber | Rose |
| --- | --- | --- | --- | --- |
| 50 | `#f4f7ff` | `#f7f9fd` | `#fff8e9` | `#fff6f8` |
| 100 | `#e6edfb` | `#edf0fb` | `#fff1d6` | `#ffedf0` |
| 200 | `#cddcf8` | `#ced8ec` | `#f5dcaa` | `#f8cdd7` |
| 300 | `#a6c2f2` | `#aebed8` | `#e8bf7b` | `#eba5b6` |
| 400 | `#779fe8` | `#91a4c2` | `#d39a45` | `#d97792` |
| 500 | `#4878d5` | `#7182a3` | `#b87b27` | `#c45071` |
| 600 | `#2454b8` | `#536481` | `#9b641e` | `#b63858` |
| 700 | `#1c4295` | `#40516f` | `#865316` | `#a32e46` |
| 800 | `#193777` | `#31415f` | `#684015` | `#7e263b` |
| 900 | `#192f5c` | `#202f4b` | `#4a2e12` | `#582031` |
| 950 | `#12203d` | `#111b2e` | `#2d1b0b` | `#34131d` |

Lighter ramp entries are fills, not general-purpose text. Warm amber is reserved for caution, while rose is reserved for errors; neither competes with cobalt navigation and actions.

## Semantic roles

| Role | Token or foreground | Background | Border and icon | Usage |
| --- | --- | --- | --- | --- |
| Page | `--rr-ink: #202f4b` | `--rr-ground: #edf0fb` | — | Page copy and masthead surroundings |
| Reading surface | `--rr-ink` | `--rr-surface: #ffffff` | `--rr-line: #ced8ec` | Cards, toolbar, dialogs |
| Recessed surface | `--rr-ink` | `--rr-sunk: #e6edfb` | `--rr-line` | Chart panels and selected rows |
| Secondary text | `--rr-muted: #536481` | Page, white, or recessed surface | Same foreground for supporting icons | Metadata, hints, chart labels |
| Action | `--rr-accent: #2454b8` | White or light blue | Same foreground | Links, active controls, focus outlines |
| Filled action | White | `--rr-accent`; hover `--rr-accent-hover: #1c4295` | Same as fill | Primary button; keep white text on the darker hover fill |
| Control boundary | — | Page, white, or recessed surface | `--rr-line-strong: #7182a3` | Inputs and unselected controls |
| Met / positive | `--rr-positive: #193777` | `--rr-positive-bg: #e6edfb` | Foreground via `currentColor` | Explicit Met label and solid border |
| Unmet / warning | `--rr-warning: #865316` | `--rr-warning-bg: #fff1d6` | Foreground via `currentColor` | Explicit Unmet label and double border |
| Error | `--rr-danger: #a32e46` | `--rr-danger-bg: #ffedf0` | Foreground | Reserved error role; retain explanatory text |
| Information | `--rr-info: #1c4295` | `--rr-info-bg: #e6edfb` | Foreground | Reserved information role |
| N/A | `--rr-muted` | White | Foreground, dashed border | Explicit N/A label |

Error and information pairs are available palette roles, not a claim that every existing message component uses a tinted fill. Element Plus's generic info role maps to muted text. Decorative separators may use `--rr-line`; controls that need a visible boundary use `--rr-line-strong`. Focus uses a solid cobalt outline rather than a translucent wash. Search highlights use a 12% accent mix with white and retain navy text. Text selection uses white on cobalt.

## Contrast matrix

Ratios use WCAG relative luminance in sRGB, rounded to two decimals. These calculations cover the named solid-color pairings; they are not a blanket accessibility certification of every rendered component. Text requires at least 4.5:1, and essential control boundaries and chart marks require at least 3:1.

| Foreground | White `#ffffff` | Page `#edf0fb` | Recessed `#e6edfb` |
| --- | ---: | ---: | ---: |
| Body `#202f4b` | 13.38:1 | 11.76:1 | 11.39:1 |
| Secondary `#536481` | 5.99:1 | 5.26:1 | 5.09:1 |
| Accent / focus `#2454b8` | 6.92:1 | 6.08:1 | 5.89:1 |
| Hover `#1c4295` | 9.28:1 | 8.16:1 | 7.90:1 |
| Positive `#193777` | 11.33:1 | 9.95:1 | 9.64:1 |
| Control border `#7182a3` | 3.87:1 | 3.40:1 | 3.29:1 |
| Secondary chart mark `#526789` | 5.74:1 | 5.04:1 | 4.88:1 |

Warning text on its amber fill measures 5.76:1; error text on its rose fill measures 6.13:1. White on the primary and hover button fills measures 6.92:1 and 9.28:1 respectively. Against chart tracks (`#ced8ec`), primary marks measure 4.83:1, secondary marks 4.00:1, and navy marks 9.34:1. Do not use the decorative line color as a secondary-text background: muted text on it measures only 4.18:1.

## Charts and color-independent meaning

Use `--rr-chart-primary` (cobalt) for the principal series, `--rr-chart-secondary: #526789` for comparison series, and `--rr-chart-ink` (navy) for the darkest series. The existing charts compare explicitly labeled categories rather than requiring a large rainbow palette. Use the blue ramp for future ordered data only when direct values and a labeled scale remain available; do not use its pale entries as thin essential marks on white.

Mapping charts use solid secondary blue for Agree and cobalt with diagonal light stripes for Differ. Labels and numeric values remain visible beside the bars; the stripe is an additional cue, not a replacement. Scatter points are opaque and retain selection through radius and stroke changes, keyboard access, and descriptive labels. Selected research-table rows retain their tint and gain a leading rule.

Never make an outcome depend on distinguishing green from red, blue from amber, or two blues alone. Preserve text labels, solid/double/dashed status borders, selected-row rules, chart labels, and numeric values. When adding categories, introduce direct labels and shapes or patterns before adding more hues. Review representative screens under protanopia, deuteranopia, tritanopia, and grayscale simulation; simulation supplements user feedback and does not establish usability for every viewer.

## Proposed dark mappings — documentation only

The live interface remains light. No dark-mode stylesheet, preference detection, or toggle is implemented or browser-tested by this repaint. The following mapping is a starting specification for a separately implemented and verified dark mode; computed contrast alone does not establish a working theme.

| Role | Proposed value | Guidance |
| --- | --- | --- |
| Page | `#111b2e` | Lowest surface; greatly reduce or remove texture |
| Reading surface | `#192640` | Cards and panels |
| Recessed / selected | `#23334f` | Distinguish state with a rule as well as fill |
| Overlay | `#2b3e5b` | Menus and dialogs; elevation through lighter surfaces |
| Body | `#e7edf8` | Off-white reading text |
| Secondary text | `#b1bfd6` | Metadata and chart labels |
| Accent / focus | `#9ab9f1` | Softer blue links and outlines |
| Hover | `#bfd1f5` | Lighter active interaction state |
| Control border | `#7b90b0` | Essential boundaries |
| Positive | `#b0c6f2` on `#23334f` | Same color for label, border, and icon |
| Warning | `#efc47c` on `#382b1b` | Keep label and double border |
| Error | `#f3a7b8` on `#3c2432` | Keep explicit error text |
| Filled action | `#111b2e` on `#9ab9f1` | Dark text on the lighter button fill |

| Proposed foreground | Page | Reading surface | Recessed | Overlay |
| --- | ---: | ---: | ---: | ---: |
| Body | 14.64:1 | 12.83:1 | 10.78:1 | 9.20:1 |
| Secondary | 9.26:1 | 8.11:1 | 6.81:1 | 5.81:1 |
| Accent / focus | 8.67:1 | 7.60:1 | 6.38:1 | 5.45:1 |
| Control border | 5.29:1 | 4.64:1 | 3.90:1 | 3.32:1 |

The proposed positive, warning, and error pairs measure 7.36:1, 8.41:1, and 7.40:1 respectively. Before activating dark mode, map every Element Plus state and chart series, preserve non-color cues, and verify teleported overlays, keyboard focus, browser preference handling, and a manual mode control.
