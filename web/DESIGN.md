# Celeris demand dashboard: design direction

Subject: monthly demand planning for an automotive parts maker (7 product families, 6 regions, about 3,000
SKU-region series). Audience: a jury and the demand planners they stand in for. Primary job: show, in two
minutes, what to plan, how far to trust it and what to act on, then let the reader drill down.

Direction: an instrument panel for a parts plant, not a marketing page. Cool paper, graphite ink, MKS navy
for the past and a green for the forecast. The memorable element is the timeline seam: every combined chart
has the same "forecast starts" line at 2026-11 and a faint hatched field behind the forecast months. Everything
else stays quiet and dense.

## Colour roles (light and dark themes, MKS Inc colours)

Two themes share one set of token names. Light is the default; dark applies when the reader picks it, or when the
system is set to dark and no choice is saved. The toggle (System, Light, Dark) sits in the rail footer and the
mobile header; the choice is kept in `localStorage` (`celeris-theme`) and a head script applies it before first
paint. Values live in `src/app/globals.css` (CSS variables, mapped into Tailwind by `@theme`) and in
`src/lib/chartTheme.ts` (the charts' copy); `src/lib/chartTheme.test.ts` fails if they differ. The values were
taken from the mks.com homepage HTML; the site could not be read in full.

| Token | Light | Dark | Role |
|---|---|---|---|
| `paper` | `#F4F6F8` | `#0D1821` | app background |
| `surface` | `#FFFFFF` | `#13222E` | panels |
| `raised` | `#FFFFFF` | `#1A2C3A` | chart tooltips; `accent` (hover fill) uses the same step in dark |
| `ink` | `#14293A` | `#E4EBF1` | primary text |
| `ink-2` | `#4A5964` | `#A2B1BE` | secondary text, axis labels |
| `ink-3` | `#75838F` | `#7A8C9B` | icons and rules of emphasis only; below 4.5:1 in light, so never body text |
| `rule` | `#D8DEE4` | `#263847` | borders and gridlines |
| `history` | `#004788` | `#5E9EDC` | history lines, primary accents (MKS navy) |
| `on-history` | `#FFFFFF` | `#0D1821` | text on a `history` fill |
| `shipments` | `#6691B8` | `#4879A8` | recorded shipments; a tint of `history`, 3:1 on surface |
| `forecast` | `#3F7A12` | `#8CC63F` | P50 forecast (dashed) |
| `band` | forecast at 14% | forecast at 14% | P10 to P90 band |
| `scenario` | `#8A5A00` | `#E0A84A` | scenario lines (dotted) |
| `risk` | `#D12C23` | `#F07A72` | shortage, value at risk |
| `good` | `#1A7F37` | `#4CC26E` | better than baseline (not in the MKS set; derived) |
| `focus` | `#0E519F` | `#6BB0FF` | focus ring |

Family palette (fixed on every page, ordered by family code, each at least 3:1 on surface in its theme; no purple, a test checks the hue. HYD is a neutral grey. Every pair is at least 26 CIELAB units apart and every family
at least 30 from `risk`, so no family dot reads as risk red; a test checks both. Flagged-point type colours are also
never violet or indigo):

| Family | Light | Dark |
|---|---|---|
| BSS | `#004788` | `#5E9EDC` |
| CSS | `#BF6A00` | `#F5A020` |
| ELA | `#1E8449` | `#4CC27A` |
| HYD | `#707070` | `#A8A8A8` |
| PMP | `#C2185B` | `#F2689F` |
| PTC | `#00829B` | `#3FD0D0` |
| THM | `#857000` | `#D8D040` |

The heatmap blends from the theme's `surface` to `history`; bias runs `risk` to `surface` to `history`. Heat text is
`ink` on the pale half and `on-history` on the strong half, with the mid band skipped so every cell reaches 4.5:1.
No rainbow scales.

Charts: `colors.*` in `chartTheme.ts` are CSS variable references. `EChart` swaps them for the active theme's real
colours before drawing, registers one ECharts theme per mode, and redraws when `data-theme` or the system setting
changes. DOM styles and tooltip HTML use the references directly.

## Type

- Barlow (self-hosted through @fontsource, no network at build time) for everything: an engineering-signage
  sans that fits the subject and stays legible small. Barlow Semi Condensed for headings and KPI figures, to fit
  dense headers.
- Scale (px): 12 caption, 13 table and labels, 14 body, 16 section title, 18 group heading, 24 page title, 30 KPI figure.
  Line height 1.45 for body, 1.35 for the section title, 1.3 for the group heading, 1.2 for headings (1.15 for the page title); -0.01em on every heading and KPI figure. Sentence case everywhere; no all-caps labels.
  The sizes are `--text-*` tokens; `src/lib/utils.ts` tells tailwind-merge about them. Without that, `cn()` read `text-kpi`
  as a colour and dropped it next to `text-ink`, which is why KPI figures once rendered at label size.
- Numbers: `tabular-nums` on every figure, thousands separators, units named, USD as $2.48M or $48.2K,
  percentages to one decimal.

## Layout

```
+--------+-----------------------------------------------------------+
| rail   | filter bar: family  SKU  region  channel  customer  reset |
| Today  +-----------------------------------------------------------+
| History| context: 2019-01 to 2028-05 . 3,068 series . 58,219 rows  |
| Fore-  +-----------------------------------------------------------+
|  cast  | page title + one computed insight sentence (source note)  |
| Act    | [ KPI ][ KPI ][ KPI ][ KPI ]                              |
|        | [ main chart, 8 cols          ][ side panel, 4 cols      ]|
| Glos-  | [ table, 12 cols                                         ]|
|  sary  |                                                           |
+--------+-----------------------------------------------------------+
```

- Context bar: one line (filters, months, series, rows, reliability) and a "N data notes" button; the notes open by default
  on Today only and their height is reserved there, so nothing shifts (CLS at or below 0.1).
- Left rail 208 px at >= 1280, icon rail 56 px at 1024, bottom sheet menu at 390.
- 12-column grid, 16 px gutters, 8 px spacing unit. Content left-aligned. Panels sit flush in rows with no
  decorative gaps; no hero banner.
- Panels (`Panel variant`): `primary` is the one chart or table a page exists for (a header band tinted with `history` at 5%,
  a hairline under it and a semibold title); `default` is a card; `plain` is only a hairline above the title, for long
  reference tables and logs. A card has a 10 px radius, a 1 px `rule` hairline at 70% alpha and a two-layer shadow
  (light) or an inner hairline (dark). Padding 16 px. A Panel is as tall as its content (`h-fit`); `fill` opts in to
  the height of its grid area. `collapsible` turns the title into a button that folds the body away.
- KPI tiles: label 13 px, figure 30 px Barlow Semi Condensed 600 tabular, one detail line, a footer with the source and an
  info button that holds the long footnote. Rows use `kpiGrid`; tiles share the row height and footers sit at the bottom.
- Rail: the active item is a `history` tint at 12% with weight 600 (no side stripe), carried by one highlight that slides between items; section labels 12 px `ink-2`.
- Top bar: the filters and the context line are one solid surface with a hairline below (sticky from 1024 px up, no blur).
  The data notes open under it.
- Callouts: one `Note` (amber for a limitation, red for an error, neutral for context): small icon, tinted ground, no border.
- Tables: one sort arrow that shows on hover, focus and the active column and turns half a turn for descending; header 500
  in `ink-2`, sticky inside the table's scroll box; rows 40 px or more; row hover uses `accent`, which is the raised tone in
  dark (in light `raised` equals `surface`, so it would not show).
- Loading is a skeleton in the shape of the page (no shimmer); an empty state is one sentence and a reset action.
- Radius: 10 px panels, 8 px groups of controls (segmented), 6 px controls (concentric: a group's 2 px padding around its
  items). Structure uses 1 px `rule` borders at 70% alpha; panels carry the soft card shadow, menus and popovers the stronger
  float shadow (both layered and transparent).

## Charts (ECharts)

- History solid 2 px; forecast dashed 2 px; P10 to P90 as a filled band; scenarios dotted.
- A vertical seam line at 2026-11 with a hatched background over the forecast months on every combined chart; the words
  "Forecast starts" sit horizontally inside the top of the hatched field (two short lines on a phone; dropped when the
  field is too narrow to hold them, the line and hatch stay).
- Gridlines horizontal only, dashed, `rule` colour; axis labels 12 px `ink-2`, never rotated. Month axes read "Jan 2027"
  (every sixth month) or, over more than three years, the year at each January; one formatter, `monthAxisLabel`, applied
  by `adaptOption`, which also keeps 32 px free right of a month axis so the last label is not clipped. Category labels wrap
  inside their slot (never rotated, never cut to a stub) and carry a tooltip; horizontal-bar rows grow to fit wrapped labels.
- Three lines or fewer: labelled at the line ends, no legend (phones keep the legend). More than three: legend top-left,
  never overlapping data.
- Bars: red only for the bar the text calls the worst; the rest take the quiet `shipments` tint. A chart whose bars are
  families takes the family colours, so a family legend beside it matches (P90 exposure by family).
- Charts with several lines that a reader must match to a legend (the end-of-life run-down, the EV scenarios, the launch
  band) give each line its own hue from the family palette (`lineHues`) and, where lines sit close, its own dash.
- Many marker types are legended by effect (shape), not by type: colour is the type, named in the hover.
- Tooltips list the month, every series with units, and P10 to P90 when shown.
- Backtest charts and future-forecast charts sit in separate panels with titles that say which they are.

## Motion

Tokens in `globals.css`: `--dur-fast` 120 ms, `--dur-base` 180 ms, `--dur-slow` 240 ms; `--ease-standard`
(`cubic-bezier(.2,.8,.2,1)`) for entries and state changes, `--ease-exit` (a quicker curve) for exits. Nothing is longer than
240 ms. Under `prefers-reduced-motion` the durations are 0 and a catch-all rule stops the rest; EChart switches its own
animation off too.

- Hover, press and focus states: colour and background only, 120 ms (`interactive`); buttons also scale to 0.98 on press
  (`pressable`). Never `transition: all`.
- Disclosures: every expand and collapse animates its height (`<Collapse>`, `<Disclosure>`, `Panel collapsible`, and any
  native `<details>` through `::details-content`), the chevron turns (`turn`), and the blocks below reflow.
- Popovers and comboboxes fade and scale in from 0.98 (180 ms, from the trigger); the mobile menu slides up (240 ms).
- Segmented controls: the selected pill slides with a transform. The rail highlight slides the same way.
- Theme change: `<html>` carries `theme-switching` for 200 ms, so colours cross-fade; pages never animate on load.
- Route change: the page body fades in (180 ms, opacity only). Loading to content: `<Reveal>` cross-fades 180 ms with the
  placeholder out of the layout, so nothing jumps.
- Charts: first draw 300 ms ease-out, data changes 200 ms; the seam is drawn with the first frame.

## Principles

1. Decision first: every page opens with its one or two computed sentences and the numbers behind them.
2. One visual language: the same colour means the same series type on every page.
3. Dense but calm: no empty space, no decorative gradients or glows; panels sit at content height, so nothing is stretched to match a neighbour.
4. Honest states: thin selections get a reliability flag and the insight sentence is hidden; empty selections
   say what to broaden.
5. Motion only answers an action, and is small (see Motion); no scroll or load entrances, no count-ups, no hover lifts;
   reduced motion respected; transitions name their properties.
6. Accessibility floor: 4.5:1 text contrast, visible focus, 40 px hit areas on desktop and 44 px on touch,
   axe clean.

## Skills used

frontend-design (direction and self-review), anthropic-skills ui-design-system (tokens, shadcn/Tailwind
conventions, craft rules), make-interfaces-feel-better (concentric radius, tabular numbers, hit areas, motion
restraint), design-system (token structure), 21st-ui (component patterns; the 21st MCP server is not connected
in this session, so components are built on shadcn/ui directly). Review: web-review / ux-ui-audit / design-critique
on the built pages.
