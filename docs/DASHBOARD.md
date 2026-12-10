# Dashboard

A static web app in `web/` (Next.js 15.5.29, `output: 'export'`, ECharts 6.1.0; `web/package.json`). It reads JSON written by `python -m export_web` from the frozen backend files. It has no server code and no API routes. Design rules are in `web/DESIGN.md`. Deploy steps are in [DEPLOY.md](DEPLOY.md). A guided click path is in [WALKTHROUGH_DASHBOARD.md](WALKTHROUGH_DASHBOARD.md).

The app has four sections (Today, History, Forecast, Act) and a glossary. History runs 2019-01 to 2026-10. The forecast runs 2026-11 to 2028-05 (`web/public/data/manifest.json`: `history_start`, `history_end`, `forecast_start`, `forecast_end`). The forecast start is read from the manifest, never typed into the code.

Terms used on the pages: row WAPE is the sum of absolute forecast errors divided by the sum of actual demand, over all rows, a row being one SKU in one region in one month. Company-total monthly WAPE sums the rows per origin and month first, then takes WAPE of those totals. Bias is forecast total minus actual total, divided by actual total; negative means under-forecasting. Coverage is the share of actual values that fall inside the 80% range (P10 to P90). Value at risk is, for each series, the units at risk times the assumed price, summed over the series listed; it is a ranking measure, not money at stake. Full definitions are in the "Terms used throughout" list of [METHODS.md](METHODS.md).

## View map

Every page under `web/src/app`. Routes end with a slash (`trailingSlash: true` in `web/next.config.mjs`).

Every page also loads these through the shared shell (`web/src/lib/useSelection.tsx`, `web/src/components/shell/`): `manifest.json`, `filters.json`, `filter_context.json`, `landing.json`, and the data for the current filters (`monthly/<grain>.json` plus `hierarchy.json`, or `series/<FAM>.json`). The column "Page-specific files" lists what each page loads on top of that. Files under `web/public/data/`.

| Route | Section | What it answers | Page-specific files |
|---|---|---|---|
| `/` (`app/page.tsx`) | Today | What to plan, how far to trust it, what to act on first. | `landing.json`, `accuracy.json`, `actions.json`, `filters.json`, `insights.json`, `monthly/family.json`, `monthly/region.json`, `monthly/channel.json` |
| `/history/data-health/` | History | What was wrong with the data, what was fixed, and what is still uncertain. | `data_health.json`, `insights.json` |
| `/history/demand-explorer/` | History | What shipped, what customers asked for, and what is forecast, drilled from family to SKU to region to customer. | `series/<FAM>.json`, `lifecycle.json`, `order_timing.json`, `insights.json` |
| `/history/anomalies/` | History | Which points were flagged, why, and how much each changes the forecast. | `anomaly_top.json`, `anomalies/<FAM>.json`, `anomalies/_events.json`, `series/<FAM>.json` |
| `/history/stockouts/` | History | How much demand was lost to stockouts, and how well the reconstruction was tested. | `stockouts.json`, `insights.json` |
| `/history/lifecycle/` | History | How past launches ramped and how replaced SKUs ran down. | `lifecycle.json`, `series/<FAM>.json`, `insights.json` |
| `/forecast/accuracy/` | Forecast | The forecast against history, and how accurate past forecasts were, next to seasonal naive. | `accuracy.json`, `lifecycle.json`, `insights.json` |
| `/forecast/lifecycle/` | Forecast | Which series are launches, end-of-life run-downs or lost accounts in the forecast. | `lifecycle.json`, `series/<FAM>.json`, `insights.json` |
| `/forecast/p90-exposure/` | Forecast | How much extra demand the high case (P90) holds, and what planning on P90 costs. Not a procurement plan. | `p90_exposure.json`, `hierarchy.json`, `insights.json` |
| `/forecast/what-if/` | Forecast | What each stored scenario changes in units (EV, upswing, price pull-forward, Orion shutdown, macro lead-lag pairs, the forecast without the macro adjustment as a P50 change only, D89). | `scenarios.json`, `insights.json` |
| `/forecast/macro/` | Forecast | Which macro series lead demand, and whether the lag held in both halves. Correlation, not a model input. | `macro.json`, `insights.json` |
| `/act/exceptions/` | Act | Which series need action, who owns it, units and value at risk. | `actions.json`, `insights.json` |
| `/act/download/` | Act | The files and the filtered history or forecast as CSV. | `series/<FAM>.json`, `insights.json`, `download/*.csv` (6 files) |
| `/glossary/` | Help | What each term means. | none (text in `web/src/lib/glossary.ts`) |

Notes on the table:

- `<FAM>` is a family code (BSS, CSS, ELA, HYD, PMP, PTC, THM). A SKU or family filter narrows the load to one file.
- The forecast pages share one selection (`web/src/components/forecast/selection.ts`). It reads `monthly/<grain>.json` when the filters match a stored grain and sums `series/<FAM>.json` otherwise.
- `insights.json` holds the sentences at the top of each page. They are written at export time and shown as stored.
- `monthly/powertrain.json` is exported, but no file under `web/src` names it.

## Data flow

```
frozen outputs (docs/FREEZE.md, outputs/review/*, data/clean/)
        |  PYTHONPATH=src python3 -m export_web        (src/export_web/)
        v
web/public/data/*.json, series/, anomalies/, monthly/, download/*.csv
web/public/data/manifest.json   (per file: bytes, rows, sha256, source files with md5)
        |  npm run build (in web/)
        v
web/out/   static site
```

- The export only reads files. It does not change outputs (D70). Review files under `outputs/review/` are pinned by md5 in the manifest (D71).
- The exported data is committed, because the Vercel build does not run Python (D70).
- The same input gives byte-identical output; `tests/test_export_web.py` checks it.

### Sizes

Measured on `web/public/data/` with `stat` and `gzip -9` per file. Production servers may compress differently.

| Group | Files | Bytes | Gzipped bytes |
|---|---:|---:|---:|
| All of `web/public/data/` | 44 | 23,423,050 | 3,332,640 |
| JSON only | 38 | 9,741,539 | 1,840,575 |
| `download/*.csv` | 6 | 13,681,511 | 1,492,065 |

- Largest file gzipped: `download/forecast_p10_p50_p90.csv`, 6,120,546 bytes, 864,269 gzipped. It loads only when a person clicks the download.
- Largest JSON gzipped: `series/PMP.json`, 595,416 bytes, 162,797 gzipped.
- Every file is under the 5 MB gzipped limit in the sprint spec, and so is the whole folder.
- Page weight in the Lighthouse run (`web/e2e/results/lighthouse.json`, `transfer_kb`): Today 911 KB, Forecast and accuracy 887 KB, Demand explorer 1,952 KB.

## Filters

Five filters: family, SKU, region, channel, customer. They live in the URL query string (`web/src/lib/filters.ts`), for example `?family=PTC&region=Asia%20Pacific`. Links to any page keep them, and a copied link opens the same view. Keys are written in a fixed order, so the same state gives the same URL.

Where a filter does not apply:

- **Channel on exceptions.** Exceptions are not stored by channel. The Exception list says so in its context bar and ignores the channel filter (`web/src/components/act/ExceptionsView.tsx`).
- **Channel on EV scenarios.** EV scenarios are stored by family, SKU, region and customer. The What-if page says so. The price scenario is stored by channel, so the channel filter does apply there (`web/src/components/forecast/WhatIfView.tsx`).
- **Bands (P10 to P90).** Quantiles do not add across series. A band shows only at a stored grain (total, family, region, channel, customer, family and region) or for a single series. A selection that sums several series shows P50 only and says why. The P90 exposure page needs a stored grain; with a SKU it shows an empty state.
- **Today tiles.** The four headline tiles follow the filters where the export has that slice. Backtest error follows one filter of family, region, channel or customer (`accuracy.json` segments). Value at risk follows family, SKU, region and customer (`actions.json`). Where there is no slice, the tile keeps the portfolio value and carries the tag "Portfolio, filter not applied". The top actions and upcoming events always cover all data.
- **Insight sentences.** They describe the whole portfolio. They are hidden as soon as any filter is set, and hidden when the selection is thin. The Data health page is the exception: its sentence stays.
- **Thin selections.** Below 30 series a selection is flagged as thin (`manifest.json` `thresholds.thin_series_below`). The context bar shows the flag.

## Tests and checks

| Check | Command | Result when this page was written |
|---|---|---|
| Export (pytest) | `PYTHONPATH=src python3 -m pytest -q tests/test_export_web.py` | 13 passed |
| Freeze | `PYTHONPATH=src python3 -m pytest -q tests/test_freeze.py` | 71 passed |
| Unit (Vitest) | `cd web && npm test` | 74 tests, 8 files, all passed |
| End to end (Playwright) | `cd web && npm run build && npm run test:e2e` | 578 tests, 12 files |
| No typed-in numbers | `cd web && npm run check:numbers` | `web/scripts/check-no-numbers.mjs` |
| Types | `cd web && npm run typecheck` | |

What the export tests check: every manifest entry matches its frozen source md5, every headline figure equals its value in the source file, the series files add up to the hierarchy totals, and a second export is byte-identical.

What the 578 end-to-end tests cover (the main files listed below) (`npx playwright test --list`):

- `pages.spec.ts`, 295: each of the 14 pages loads with no console errors for each of 21 filter sets (`web/e2e/filter-combos.json`: the default, each family, a SKU, a customer, a channel, a region, combinations, a thin selection of one series, a thin selection of four, and an empty selection), plus one more test.
- `filters-url.spec.ts`, 4: filters persist across pages through the URL.
- `landing.spec.ts`, 5: every Today headline number equals its exported value, and the filtered tiles.
- `seam.spec.ts`, 99: one test per page for several filter sets, plus one manifest test. On every combined chart the last history month is 2026-10 and the first forecast month is 2026-11.
- `a11y.spec.ts`, 59: axe on all 14 pages at 1440 and at 390 px wide, in light and dark, with no serious or critical violations.

`check:numbers` fails if a file under `web/src/` has a numeric literal used as data. Layout constants and thresholds live in `web/src/config.ts` and `web/src/lib/chartTheme.ts`.

## Lighthouse

Run on a local static server (`serve out`, port 4173) with the desktop preset, headless Chromium, 3 runs per page, median shown (`web/e2e/lighthouse.mjs`, `web/e2e/results/lighthouse.json`). It was not run against Vercel.

| Page | Perf | A11y | Best practices | LCP ms | FCP ms | TBT ms | CLS |
|---|---|---|---|---|---|---|---|
| / | 99 | 100 | 100 | 914 | 328 | 15 | 0.023 |
| /forecast/accuracy/ | 99 | 100 | 100 | 757 | 330 | 35 | 0.068 |
| /history/demand-explorer/ | 99 | 100 | 100 | 954 | 328 | 24 | 0.005 |

Filter change (family combobox click to chart re-render), ms, 5 changes each:

| Page | first visit of each family | cached | median first | median cached |
|---|---|---|---|---|
| / | [22, 20, 21, 15, 13] | [17, 16, 15, 13, 15] | 20 | 15 |
| /history/demand-explorer/ | [77, 18, 15, 16, 10] | [66, 16, 11, 13, 12] | 16 | 13 |

The filter-change median on a family's first visit is 20 ms on Today and 16 ms on the Demand explorer (cached: 15 ms and 13 ms). The worst single change was 77 ms, on a family's first load on the Demand explorer. The sprint spec asks for under 200 ms.

## Screenshot review

28 light-theme screenshots (14 pages at 1440 and 390 px wide) and 28 dark-theme ones are in `docs/screenshots/`. They were taken with `web/e2e/screenshots.mjs` against the production build, and reviewed: all 28 light ones, and the 14 dark desktop ones plus two dark phone ones.

- The review found 68 items: 19 rated high, 25 medium, 24 low.
- 12 of the 19 high items were false positives. They describe a wide table that is cut off at 390 px, but the table scrolls sideways. This was checked by comparing `scrollWidth` with `clientWidth` on each table. The real problem was that nothing told the reader the table scrolls.

Fixed (commits 2e0c33a and 1a26579):

- Wide tables show a scroll cue and keep the first column fixed (`web/src/components/ScrollCue.tsx`, `DataTable.tsx`). Decision D80.
- Charts adapt to a narrow width in one place (`adaptOption` in `web/src/lib/chartTheme.ts`): wrapping legends, thinned and rotated x labels, room for the last label, truncated category labels on horizontal bars, extra height where a legend or a long list of bars would not fit.
- The seam text is dropped on small multiples, so it no longer sits over the lines there.
- EV scenario lines and the upswing chart use different dash patterns, so lines that share a hue can be told apart.
- Heat-map cells reach 4.5:1 text contrast (`heatStyle`, D78).
- A lone last KPI tile spans the row on phones instead of leaving a half-empty row.
- The side rail height was fixed so the rail scrolls on its own.
- The last x-axis label is no longer cut off.

## Known limits

- On the lifecycle pair chart and on the full-width charts, the rotated "Forecast starts" and launch labels can overlap the lines.
- The Data health page is long on a phone.
- Category names on "Error by group" are truncated at narrow widths.
- Lighthouse was run locally, not on Vercel (D84). Numbers on Vercel will differ.
- Filtered Today tiles are computed in the browser from `accuracy.json`, `actions.json` and the monthly or series files. They are not exported per filter.
- There is no pixel regression test. Layout is checked by the end-to-end tests, axe and the screenshot review, not by image comparison.
- Three totals of the 19-month P50 differ by a few units on purpose, because they are summed on three bases (D83).

## Number audit

Number audit (`outputs/app/dashboard_audit.json`): three passes. Pass 1 checked 1,393 figures and found 8 mismatches and 0 unsourced; pass 2 checked 1,745 and found 3 minor ones (plus 4 unsourced, resolved); pass 3 rechecked those and scanned every page. Final result: 0 mismatches, 0 unsourced.
- **Forecast without the macro adjustment** (`p50_base_no_macro`, D89): the published P50 includes the macro level adjustment (D89; Industrial_Util_Rate_Pct, 12-month change, lag 2, per-family coefficient blended 50/50 with the company one). The what-if page shows the forecast without it as a P50 change only, with no intervals: -57,983 units over 19 months (published total 2.1% above it), largest monthly change -21,940 in 2027-01 (`outputs/review/plan_summary.json`, `base_no_macro`). The adjustment is conditional on the macro path given in macro_indicators.csv; its stated risk is the origin-available result (feature built only from data available at each origin: confirmation row WAPE 0.2782 against 0.2780 for the baseline, bias +3.1%, gate fails; `outputs/experiments/macro_level_origin_available/summary.json`), in which case the published total is about 2.1% high (see D87 and D89 in `docs/DECISIONS.md`).
