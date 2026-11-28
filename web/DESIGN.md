# Celeris demand dashboard: design direction

Subject: monthly demand planning for an automotive parts maker (7 product families, 6 regions, about 3,000
SKU-region series). Audience: a jury and the demand planners they stand in for. Primary job: show, in two
minutes, what to plan, how far to trust it and what to act on, then let the reader drill down.

Direction: Apple's Human Interface Guidelines, solid surfaces only. Cards on a grouped background, a source-list
sidebar, a quiet toolbar, system text styles and hairline separators. No Liquid Glass: no backdrop blur, no
translucency, no vibrancy, no gradients, no glow. Where Apple uses a material, this app uses a solid fill. MKS navy
is the tint (the app accent); the green of the forecast and the timeline seam at 2026-11 are the memorable elements
and everything else stays quiet.

## Colour (light and dark themes)

Apple's semantic system colours, in light and dark values, made opaque where Apple's are translucent. Two themes share
one set of token names. Light is the default; dark applies when the reader picks it, or when the system is set to dark
and no choice is saved. The toggle (System, Light, Dark) sits at the foot of the sidebar (and in the toolbar on phones);
the choice is kept in `localStorage` (`celeris-theme`) and a head script applies it before first paint. Values live in
`src/app/globals.css` (CSS variables, mapped into Tailwind by `@theme`) and in `src/lib/chartTheme.ts` (the charts' copy);
`src/lib/chartTheme.test.ts` fails if they differ.

The short names are what components use; the Apple names are the same colours (CSS variables, and Tailwind utilities for
the backgrounds).

| Token | Apple name | Light | Dark | Role |
|---|---|---|---|---|
| `paper` | systemGroupedBackground | `#F5F5F7` | `#000000` | page, toolbar (light: a quiet off-white) |
| `surface` | secondarySystemGroupedBackground | `#FFFFFF` | `#1C1C1E` | cards, lists |
| `raised` | tertiarySystemBackground | `#FFFFFF` | `#2C2C2E` | popovers, tooltips |
| `accent` | (hover fill) | `#EFEFF2` | `#2C2C2E` | hover on a row |
| `ink` | label | `#1D1D1F` | `#F5F5F7` | primary text (light: not pure black) |
| `ink-2` | secondaryLabel | `#68686D` | `#98989F` | secondary text, axis labels; 4.5:1 on paper and surface |
| `ink-3` | tertiaryLabel | `#8E8E93` | `#636366` | icons only, never text |
| `ink-4` | quaternaryLabel | `#C7C7CC` | `#48484A` | decoration only |
| `rule` | separator | `#E3E3E8` | `#38383A` | hairlines, gridlines |
| `rule-strong` | opaqueSeparator | `#D2D2D7` | `#48484A` | table header edge |
| `fill`, `fill-2`, `fill-3`, `fill-4` | systemFill tiers | `#E8E8ED` to `#F5F5F7` | `#3D3D41` to `#2D2D30` | segmented track, skeletons, hover, chips (opaque on the card) |
| `sidebar` | (solid sidebar) | `#EEEEF1` | `#101012` | sidebar |
| `thumb` | (segmented thumb) | `#FFFFFF` | `#636366` | segmented control thumb |
| `control` | (control ground) | `#FFFFFF` | `#2C2C2E` | pop-up buttons, bordered buttons |
| `history` (`tint`) | tint | `#004788` | `#5E9EDC` | app accent: selection, links, history lines (MKS navy) |
| `on-history` | | `#FFFFFF` | `#000000` | text on a tint fill |
| `shipments` | | `#6691B8` | `#4879A8` | recorded shipments; 3:1 on surface |
| `forecast` | | `#3F7A12` | `#8CC63F` | P50 forecast (dashed); near systemGreen |
| `band` | | forecast at 9% | forecast at 14% | P10 to P90 band (drawn on a chart, not a surface; paler in light) |
| `scenario` | systemOrange | `#A04A00` | `#FF9F0A` | scenario lines, warnings; the light value is the accessible orange |
| `risk` | systemRed | `#D70015` | `#FF453A` | shortage, value at risk; the light value is the accessible red |
| `good` | systemGreen | `#1A7F37` | `#30D158` | better than baseline |
| `focus` | | `#0071E3` | `#409CFF` | focus ring |

Apple's own system colours (`--system-blue`, `-green`, `-orange`, `-red`, `-teal`, `-yellow`, `-mint`, `-cyan`, `-pink`,
`-brown`, `-gray`) are defined for decoration. They are not used as text: Apple's light values do not reach 4.5:1 on
white, which is why `scenario` and `risk` take the accessible variants. There is no purple.

Dark follows Apple: a black base, surfaces stepping lighter as they rise (page, card, popover).

Light is deliberately quiet: the page is an off-white (`#F5F5F7`), cards are white and separated by a hairline ring
(`--card-ring`, 6% black; dark has none, it separates by lightness), primary text is `#1D1D1F`, and the accent is used
sparingly (selection, links, the history line). Large coloured areas are paler than in dark: the band is 9%, the hatch 15%,
note banners 7 to 8% of their tone. Floating surfaces and scroll thumbs take tints of `ink` (`--hairline`, `--scroll-thumb`), so
they follow the theme with no per-theme value.

Family palette (fixed on every page, ordered by family code, each at least 3:1 on surface in its theme; no purple, a test
checks the hue. HYD is a neutral grey. Every pair is at least 26 CIELAB units apart and every family at least 30 from
`risk`; a test checks both. Flagged-point type colours are also never violet or indigo):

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

- The system font first: `-apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display"`, then Inter (variable,
  self-hosted through `@fontsource-variable/inter`, pinned to 5.2.8, no network at build time) so other machines get a close
  match, then `system-ui`. Charts use the same stack.
- The type scale is six steps, one size each (px / line height), as `--text-*` tokens (class `text-<name>`): large-title 30/36
  (the page title), title-2 19/24 (a titled section), title-3 16/22 (the one primary card's title), headline 14/20 (card titles;
  `body` is the same size at regular weight), callout 13/18 (table cells, lists, notes, controls) and footnote 12/16
  (descriptions, axis labels, legends, footers, captions; the smallest size in the app). The KPI figure, `kpi` 26/28, is the one
  display numeral outside the scale and shrinks to 18 in a narrow tile. 12.5, 11.5 and 11 are gone. Weights: large title and
  KPI figures bold, headlines semibold, the rest regular or medium. Sentence case everywhere; no all-caps labels.
  `src/lib/utils.ts` tells tailwind-merge about every size token; without that `cn()` reads `text-kpi` as a colour and drops it next to `text-ink`.
- Numbers: `tabular-nums` on every figure, thousands separators, units named, USD as $2.48M or $48.2K, percentages to one
  decimal.

## Layout

```
+---------+----------------------------------------------------------+
| Celeris | toolbar: title  Family SKU ... Reset  | context strip    |
| Demand  +----------------------------------------------------------+
| Plan    | Page title + lede (<= 90ch)        | more sentences card |
| Today   | [ KPI ][ KPI ][ KPI ][ KPI ]  labels, figures, details   |
| History | [ card ][ card ]              <CardGrid>: one row, tops  |
| Forecast| [ card ][ card ]              and bottoms flush          |
| Act     | > collapsible card (a full row of its own)               |
| Help    |                                                          |
| theme   |                                                          |
+---------+----------------------------------------------------------+
```

- Sidebar: a solid source list, 240 px from 1024 px, an icon rail (64 px, tooltips on hover and focus) from 768 to 1023, and
  below 768 a left sheet opened from the toolbar's menu button. Grouped sections (Today, History, Forecast, Act, Help) with
  full labels and lucide icons at a 1.75 stroke; the selected row is the tint at 13% mixed into the sidebar (one solid
  colour) with tint text and icon. It never scrolls (no scrollbar); a label that would not fit is cut with an ellipsis and keeps its
  text in `title`. The product name is one line, "Celeris Demand Plan". The rows are 28 px (32 on the rail) and the section
  headings tight, so every section, Help (Glossary) and the theme menu fit with no scrolling; below 760 px tall a compact mode (a height
  media query) tightens the rows (24 px), section headings and brand so it holds down to 700 px (a layout test holds this at 1440 x 800,
  1366 x 768 and 1280 x 700). The theme is one pop-up button at the bottom: System, Light and Dark, each with an icon and a check
  on the current one.
- Toolbar: 56 px, solid `paper`, a hairline below, sticky; always one row. The compact page title appears when the page's own
  large title has scrolled away (always visible on a phone). The five filters are pop-up buttons (label over the choice,
  a check on the selected menu row). When the room for them is under `config.toolbar.inlineFiltersMinPx` they fold into one
  "Filters" button with a count badge that opens a popover with all five, and Reset moves beside it. The toolbar never wraps and never scrolls sideways.
- Context strip, in the toolbar to the right of the filters (there is no separate row under the toolbar): the scope ("All data,
  no filters" or the active filters), months, series, rows, the reliability flag and a "N data notes" button that opens the
  notes in a popover. It is written out when `config.toolbar.contextStripMinPx` is free beside the filters; with less it is one
  "i" button with a popover holding the same facts (an amber triangle when there are notes or the selection is thin). The toolbar
  measures its own room, so it stays one row and never scrolls sideways. Being in the toolbar, the context stays in view while the page scrolls.
- Page header: the title and the lede (up to 90 characters a line) on the left; on wide screens a right-hand column holds the view's
  other computed sentences (`PageAside`), so the header uses the full content width. A page with one sentence has no column. The
  header is a grid of a title row and a text row: the lede and the aside both start the text row, in the same 13/18 callout, so their
  first lines share a top and a baseline grid. The sources are not a disclosure: one info button (the same `Hint` popover as the cards)
  sits right of the title on every page and lists them (`PageSources`, one list per page).
- Spacing is a 4 px base (`--spacing: 4px` in `globals.css`, so `p-4` is 16 and `size-9` is 36; the root font size stays 14 px for
  rem sizes): 4, 8, 12, 16, 24, 32. Page margins 24 px (16 px on a phone), 24 px between page blocks, 16 px between cards, 12 px
  from a card's header to its body, 16 px card padding, 12 px table cell padding, 8 px between controls. Nothing at 10, 14, 18 or 28.
- Cards (`Panel`), one anatomy: secondarySystemGroupedBackground on the grouped page, 12 px radius, 16 px padding on all four sides, a
  hairline ring and a 1 px shadow in light (10% black and 6% black: the card edge reads against the page), neither in dark. Header: a
  two-column grid that never wraps (title in headline, 28 px high at least, and an actions slot at the right; at most one `Hint`
  per card, in that slot, passed as the `hint` prop); under the title a description (footnote, secondaryLabel, 90 characters, up to two lines, never
  cut; the cards of a row share the header's height; the longer text goes in the Hint). Only this title row is pinned to the top. Everything under it, the optional
  `legend` slot (24 px, above the plot), the body and the optional `footer` (a hairline and one or two footnote lines), is ONE block
  (`data-panel-block`) centred vertically in the region that fills the rest of the card (`data-panel-body`, 16 px padding above and below):
  the free space above the block equals the free space below it, the legend stays attached to its chart and the footer to its content.
  Content that should use the space marks itself `data-fill` (a chart in fill mode, a list whose rows share the height, a wrapper that spreads
  its parts), and then the block takes the whole region instead. KPI tiles follow the same rule. Alone on a page a card is as tall as its content.
  `collapsible`: the whole header row is the button; only a closed card tints on hover (fill-3, the card's 12 px radius; an open card
  never does, so a click leaves no second surface over the body); keyboard focus outlines the row; the chevron sits left of the title
  (right when closed, down when open) and the description lines up under the title. Closed, the whole card shrinks to its header row:
  the body's height animates to nothing and the header carries all the card's padding, so no background or height is left over, and
  the cards below reflow. Bodies stay mounted (a chart re-measures when the card opens); `keepMounted={false}` unmounts a heavy body
  after it has closed. There is no `plain` card.
- Card rows (`components/CardGrid.tsx`, rules in `globals.css`): sibling cards sit in a 12-column grid, 1 column below md, 2 from md,
  and with `cols="three"` a third from xl, `cols="four"` a fourth from 2xl. Every card spans two rows as a subgrid (header, body),
  so the cards of a row are the same height (tops and bottoms flush), the headers of a row share the tallest header's height and
  the bodies start on one line. A last row that is not full shares the width between its cards. Pair cards by content: the same
  number of list rows (Today: five actions, five events), the same chart height, the same slots in a KPI tile. Collapsible cards
  never sit in a shared row: they take a full-width row of their own, outside the grid. Layout tests hold the alignment (1 px) and the top alignment (content starts at the body's top within 2 px).
- Lists (`ui/list.tsx`): `InsetList` and `ListItem`, inset grouped rows with leading, title, subtitle, trailing value and a
  chevron where the row navigates; 44 px rows, hairlines inset by the row padding.
- KPI tiles: 16 px padded, 92 px high: label (footnote, secondaryLabel), figure (26/28, bold, tabular, shrinking with the tile's width),
  one detail line (footnote, one line, full text in `title` and the Hint) and an info button that holds the source, the detail and the long
  footnote. A scope line ("Portfolio, filter not applied") appears only on a tile that differs from the page's filters. Rows use `kpiGrid`:
  each tile is a three-row subgrid, so the labels, the figures and the detail lines line up across the row.
- Callouts: one `Note` (amber, red or neutral): a tinted solid fill mixed from the tone and the surface, an SF-style symbol, no border.
- Tables: Apple table style. No alternating rows, 1 px `rule` separators, a sticky header (footnote, secondaryLabel, a strong
  hairline under it), rows about 38 px, numbers right-aligned and tabular, one sort arrow that shows on hover, focus and the
  active column.
- Controls: buttons are prominent (filled tint), bordered, plain or destructive (the old `default`, `outline`, `ghost` still
  work); 36 px tall on desktop, 44 px below lg; the small size is 32 px with a 40 px hit area. An icon button is at least 36 px (44 on a phone), its glyph smaller;
  the Hint is a 28 px glyph button with a pseudo-element hit area of 36 px (44). Bordered controls take the strong hairline, so they show on white in light. The segmented control is a thumb on a `fill` track.
- Floating surface (`popSurface` in `lib/utils.ts`), one for every popover, pop-up menu, combobox list, the Filters popover, the
  context popovers, `Hint`, tooltips and the sheets: solid `raised`, a 12 px radius, a hairline ring (`--hairline`), a soft small shadow
  (`--shadow-float`), an 8 px inner pad and rows of 36 px (`menuRow`, 6 px corner; 44 px on touch). The selected row has a check; a list of more
  than `config.combobox.searchMin` options gets an Apple search field (a magnifier on a rounded `fill-2` ground); arrow keys, Home,
  End and Enter work, the menu opens with the current choice highlighted, the list scrolls inside (max 288 px or the room on
  screen). A popover aligns to its trigger, moves back inside the window (12 px from the edge) and opens and closes with opacity and a 0.98 scale over 150 ms.
- Scrollbars: thin, rounded, a thumb in `--scroll-thumb` (the label colour at 26%, 44% on hover) on a transparent track, in both
  themes and everywhere (page, sidebar, tables, menus, heatmap regions). WebKit and Blink use `::-webkit-scrollbar`; Firefox gets `scrollbar-width: thin` and `scrollbar-color`.
- Loading is a skeleton in the shape of the page, drawn in `fill-2` (no shimmer); an empty state is one sentence with a symbol and a reset action.
- Radius: 12 px cards and floating surfaces, 8 px controls, groups of controls (the segmented track) and notes, 6 px rows and chips inside a padded surface, full for pills. Nested corners step down by the padding.
- Depth comes from the grouped background against the card, from hairlines and, in light, a 1 px card shadow; only floating surfaces carry the larger shadow. The sidebar's fill and hairline belong to a column as tall as the page, so nothing shows under it.

## Charts (ECharts)

- History solid 2 px; forecast dashed 2 px; P10 to P90 as a filled band; scenarios dotted.
- A vertical seam line at 2026-11 with a hatched background over the forecast months on every combined chart; the words
  "Forecast starts" sit horizontally inside the top of the hatched field (two short lines on a phone; dropped when the
  field is too narrow to hold them, the line and hatch stay).
- Gridlines horizontal only, solid (the separator colour at 40% in dark, the stronger separator at 70% in light); axis labels in footnote
  (12 px) and secondaryLabel, never rotated. Month axes read "Jan 2027" (every sixth month) or, over more than three years, the year
  at each January; one formatter, `monthAxisLabel`, applied by `adaptOption`, which also keeps 28 px free right of a month axis and
  puts `containLabel` on every grid, so no label is drawn outside the canvas. Category labels on a month-less x axis wrap inside their slot; on a
  horizontal bar list a label takes at most 40% of the width, wraps to two lines and then ends in an ellipsis; the full text is in the tooltip.
- The chart standard (`config.chart`, `<EChart size>`): a hero timeline (one per page) is 320 px (260 on a phone), a secondary line, column or
  stacked column 240 (220), a horizontal bar list rows x 32 + 40 (160 to 360) with at most eight bars (the rest in "Other" or the table), a
  small multiple 140. The height is the plot's; the legend sits above it. At most 24 columns on a column chart and four lines on a line chart:
  a longer series is a line, and more than four lines are small multiples (`<SmallMultiples>`) or select-one (`focusSeries`). A monthly column chart of
  hundreds of months is a line with a 12-month mean.
- Bars: 62% of the category band, 6 to 22 px thick, a 4 px rounded data end, a 2 px surface gap between stacked segments.
- Tooltips: the shared floating surface (solid `raised`, a 12 px radius, a hairline ring, the small shadow), tabular
  figures; they list the month, every series with units, and P10 to P90 when shown.
- The legend is HTML, never ECharts: `<ChartLegend>`, 24 px, left aligned, above the plot, in footnote and secondaryLabel (the mark beside the
  text carries the colour and the stroke), only with two or more series (one series: the title names it). `<EChart>` draws it from the
  option's legend names and series styles; `legend={false}` hands it to the page (the card's `legend` slot, or toggles). `adaptOption` removes
  the ECharts legend and guesses nothing about legend heights. Line ends are not labelled in a right-hand gutter, so the plot runs the full width.
- Colour: one hue for a chart with one measure (`history` blue; at most one bar in the accent, and the card's text says why); status colours only
  for status (value at risk, lost demand, an error above target); blue is recorded, green forecast or model, orange scenario or estimate, red
  risk or loss, grey a naive or reference series. A chart whose colours must match the same entity elsewhere on the page (family lines) takes
  the family colours (`lineHues`); a single-measure bar chart on a labelled axis does not. A second year of the same measure is the same hue at a lower opacity.
- Marker types are explained once, in the card's info popover; the legend lists series only.
- Backtest charts and future-forecast charts sit in separate panels with titles that say which they are.

## Motion

Tokens in `globals.css`: `--dur-fast` 150 ms, `--dur-base` 200 ms, `--dur-slow` 250 ms; `--ease-standard`
(`cubic-bezier(.25,.8,.25,1)`, an ease-out) for entries and state changes, `--ease-exit` (a quicker curve) for exits.
Nothing is longer than 250 ms. Under `prefers-reduced-motion` the durations are 0 and a catch-all rule stops the rest; EChart
switches its own animation off too.

- Hover, press and focus states: colour and background only (`interactive`); buttons also scale to 0.96 on press
  (`pressable`). Never `transition: all`.
- Disclosures: every expand and collapse animates its height (`<Collapse>`, `<Disclosure>`, `Panel collapsible`, and any
  native `<details>` through `::details-content`), the disclosure triangle turns a quarter turn (`turn`), and the blocks
  below reflow.
- Popovers and tooltips fade and scale in from 0.98 (from the trigger) and leave the same way, over 150 ms; the phone menu slides in from the left.
- Segmented controls: the thumb slides with a transform.
- Theme change: `<html>` carries `theme-switching` for 220 ms, so colours cross-fade; pages never animate on load.
- Route change: the page body fades in (opacity only). Loading to content: `<Reveal>` cross-fades with the placeholder out of
  the layout, so nothing jumps.
- Charts: first draw 300 ms ease-out, data changes 200 ms; the seam is drawn with the first frame.

## Principles

1. Decision first: every page opens with its one or two computed sentences and the numbers behind them.
2. One visual language: the same colour means the same series type on every page; the tint means "you can act on this".
3. Calm and roomy: generous margins, one clear primary action per area, fewer borders, cards in aligned rows, tops and bottoms flush, with their content centred.
4. Honest states: thin selections get a reliability flag and the insight sentence is hidden; empty selections say what to broaden.
5. Motion only answers an action, and is small (see Motion); no scroll or load entrances, no count-ups, no hover lifts;
   reduced motion respected; transitions name their properties.
6. Accessibility floor: 4.5:1 text contrast, visible focus, 44 px hit areas on touch, axe clean. Nothing is carried by colour alone.
7. No materials: solid fills only, so nothing depends on what is behind it and Reduce Transparency changes nothing.

## Skills used

apple-design (the HIG: color, typography, layout, sidebars, toolbars, segmented controls, disclosure controls, lists and
tables, popovers, pop-up buttons, materials without transparency, dark mode, accessibility), frontend-design (a point of
view: the seam and the tint, restraint), anthropic-skills ui-design-system (tokens, shadcn and Tailwind conventions, craft
rules such as no gradients, no glow, no `transition: all`), make-interfaces-feel-better (concentric radius, tabular numbers,
hit areas, scale on press, interruptible transitions, motion restraint).
