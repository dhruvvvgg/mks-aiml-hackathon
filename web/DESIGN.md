# Celeris demand dashboard: design direction

Subject: monthly demand planning for an automotive parts maker (7 product families, 6 regions, about 3,000
SKU-region series). Audience: a jury and the demand planners they stand in for. Primary job: show, in two
minutes, what to plan, how far to trust it and what to act on, then let the reader drill down.

Direction: an instrument panel for a parts plant, not a marketing page. Cool paper, graphite ink, one steel-blue
for the past and one deep teal for the forecast. The memorable element is the timeline seam: every combined chart
has the same "forecast starts" line at 2026-11 and a faint hatched field behind the forecast months. Everything
else stays quiet and dense.

## Colour roles (light theme only)

| Token | Hex | Role |
|---|---|---|
| `paper` | `#F7F9FB` | app background (cool, not cream) |
| `surface` | `#FFFFFF` | panels |
| `ink` | `#16212B` | primary text, axis labels |
| `ink-2` | `#4A5866` | secondary text |
| `ink-3` | `#7B8794` | tertiary text, gridline labels (only on white, >= 4.5:1 at 13 px semibold; use `ink-2` for body) |
| `rule` | `#DDE3E9` | structural borders and gridlines |
| `history` | `#2E5E8C` | recorded and reconstructed history (steel blue) |
| `shipments` | `#8AA4BD` | recorded shipments when shown next to demand |
| `forecast` | `#0E7C6B` | P50 forecast line (dashed), deep teal |
| `band` | `#0E7C6B` at 14% | P10 to P90 band |
| `scenario` | `#8A5A00` | scenario lines (amber-brown, dotted) |
| `risk` | `#B42318` | shortage, value at risk, worse-than-baseline |
| `good` | `#1A7F37` | better than baseline |
| `focus` | `#1F6FEB` | keyboard focus ring |

Family palette (fixed on every page, colour-blind-checked, ordered by family code): BSS `#2E5E8C`, CSS `#C26A1B`,
ELA `#3B8E5A`, HYD `#7A4FA0`, PMP `#B8455C`, PTC `#3A8FA3`, THM `#7C6A2E`. The heatmap uses a single-hue sequential
scale (white to `history`); bias uses a diverging scale (`risk` to white to `history`). No rainbow scales.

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
