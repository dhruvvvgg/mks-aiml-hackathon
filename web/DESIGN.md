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

Family palette (fixed on every page, ordered by family code, each at least 3:1 on surface in its theme):

| Family | Light | Dark |
|---|---|---|
| BSS | `#004788` | `#5E9EDC` |
| CSS | `#B85C00` | `#F09A4A` |
| ELA | `#2E7D4F` | `#5CC088` |
| HYD | `#6B3FA0` | `#B293E6` |
| PMP | `#B03A55` | `#EE7C94` |
| PTC | `#117A8B` | `#4DC3D8` |
| THM | `#7A6A00` | `#CDB650` |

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
- Scale (px): 12 caption, 13 table and labels, 14 body, 16 section title, 20 page title, 32 KPI figure.
  Line height 1.4 for body, 1.2 for headings. Sentence case everywhere; no all-caps labels.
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

- Left rail 208 px at >= 1280, icon rail 56 px at 1024, bottom sheet menu at 390.
- 12-column grid, 16 px gutters, 8 px spacing unit. Content left-aligned. Panels sit flush in rows with no
  decorative gaps; no hero banner.
- Radius: 6 px panels, 4 px controls inside them (concentric: panel padding 12 px). Structure uses 1 px `rule`
  borders; elevation is used only for menus and popovers (layered transparent shadow).

## Charts (ECharts)

- History solid 2 px; forecast dashed 2 px; P10 to P90 as a filled band; scenarios dotted.
- A vertical "Forecast starts" mark line at 2026-11 with a hatched background over the forecast months on every
  combined chart.
- Gridlines horizontal only, `rule` colour; axis labels 12 px `ink-2`; legend top-left, never overlapping data.
- Tooltips list the month, every series with units, and P10 to P90 when shown.
- Backtest charts and future-forecast charts sit in separate panels with titles that say which they are.

## Principles

1. Decision first: every page opens with its one or two computed sentences and the numbers behind them.
2. One visual language: the same colour means the same series type on every page.
3. Dense but calm: no empty space, no decorative gradients, glows or card shadows.
4. Honest states: thin selections get a reliability flag and the insight sentence is hidden; empty selections
   say what to broaden.
5. Motion only answers an action (opening a drill-down, sorting); no entrance animations; reduced motion
   respected; transitions name their properties.
6. Accessibility floor: 4.5:1 text contrast, visible focus, 40 px hit areas on desktop and 44 px on touch,
   axe clean.

## Skills used

frontend-design (direction and self-review), anthropic-skills ui-design-system (tokens, shadcn/Tailwind
conventions, craft rules), make-interfaces-feel-better (concentric radius, tabular numbers, hit areas, motion
restraint), design-system (token structure), 21st-ui (component patterns; the 21st MCP server is not connected
in this session, so components are built on shadcn/ui directly). Review: web-review / ux-ui-audit / design-critique
on the built pages.
