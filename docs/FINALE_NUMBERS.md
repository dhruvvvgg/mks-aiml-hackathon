# Finale numbers

Every number we may quote on stage or in answers, with its definition, level and source. "Verified" means the value was recomputed from, or read directly out of, the source file on branch `finale-polish`; no row is copied from another document. Definitions follow `docs/METHODS.md` ("Terms used throughout").

Definitions used below:

- Row: one SKU in one region in one month.
- WAPE: the sum of absolute forecast errors divided by the sum of actual demand. Lower is better.
- Bias: forecast total minus actual total, divided by actual total. Negative means under-forecasting.
- Coverage: the share of actual values that fall inside the 80% range (P10 to P90).
- Backtest: five origins (2023-04, 2023-10, 2024-04, 2024-10, 2025-03), each forecasting 19 months ahead, scored on the 270,713 clean rows of `outputs/backtest_predictions.parquet` (column `clean`). Final model column `hybrid`; without the macro adjustment `hybrid_pre_macro`; baseline `seasonal_naive`.
- Aggregate WAPE at a level: forecasts and actuals are summed within each origin and each group (for example origin x month for the company total), then WAPE is taken over those sums.

## Accuracy (backtest)

| Number | Definition | Value | Level | Source | Appears in | Status |
|---|---|---|---|---|---|---|
| Row WAPE, final model | WAPE over all clean rows | 0.2727 | row | `outputs/scorecard.parquet` `row_wape`, recomputed from `backtest_predictions.parquet` | README, Forecast and accuracy page, Today | verified |
| Row WAPE, seasonal naive | same, for the baseline | 0.3641 | row | same | README, Forecast and accuracy page | verified |
| Row WAPE, without macro | same, for `hybrid_pre_macro` | 0.2758 | row | same | README | verified |
| Bias, final model | forecast total minus actual total, over actual | -0.68% | all clean rows | same | README, Forecast and accuracy page (rounded to -0.7%) | verified |
| Bias, without macro | same | -0.23% | all clean rows | same | README | verified |
| Bias, seasonal naive | same | -4.27% | all clean rows | same | README | verified |
| Company-total monthly WAPE, final model | rows summed per origin and month, then WAPE | 3.65% | company month | `outputs/scorecard.parquet` `wape_month_total`, recomputed | README, Forecast and accuracy page (rounded to 3.7%) | verified |
| Company-total monthly WAPE, without macro | same | 5.43% | company month | same | README | verified |
| Company-total monthly WAPE, seasonal naive | same | 8.14% | company month | same | README | verified |
| Family-region monthly WAPE, final model | rows summed per origin, month, family and region | 7.91% | family-region month | recomputed from `backtest_predictions.parquet` | this sheet | verified |
| Family-region monthly WAPE, seasonal naive | same | 11.55% | family-region month | same | this sheet | verified |
| SKU-region 19-month total WAPE, final model | each series' 19 forecast months summed per origin, then WAPE | 12.78% | SKU-region total | `outputs/scorecard.parquet` `wape_sku_19m`, recomputed | INSIGHTS (12.8%) | verified |
| SKU-region 19-month total WAPE, seasonal naive | same | 16.22% | SKU-region total | same | this sheet | verified |
| P10 to P90 row coverage | share of clean rows inside the 80% range | 81.8% | row | `outputs/scorecard.parquet` `coverage_80`, recomputed | README, Forecast and accuracy page | verified |
| Aggregate range coverage | leave-one-origin-out coverage of the aggregate P10 to P90 by level | 85.3% to 87.6% (nominal 80%) | channel, customer, family, family-region, region, total | `outputs/aggregate_interval_ratios.parquet` `coverage_loo` | README | verified |
| Series-origin pairs worse than seasonal naive | share of the 14,729 series-origin pairs whose 19-month absolute error is higher than seasonal naive's | 11.5% (1,699 pairs) | series-origin | recomputed from `backtest_predictions.parquet`; `outputs/review/val_series_vs_snaive.parquet` | README, INSIGHTS | verified |
| Same, latest origin (2025-03) | same, one origin | 15.9% | series-origin | same | this sheet | verified |
| Error carried by those pairs | their absolute error as a share of all absolute error; extra error over seasonal naive as a share of all absolute error | 14.8% of error; 2.1% extra | series-origin | recomputed from `backtest_predictions.parquet` | this sheet | verified |
| Launch (cold-start) WAPE | WAPE of launches inside a backtest window, all origins | 0.648 (230 launches, 5,622 rows) | row | `outputs/review/val_launch_headline.parquet` | README | verified |

Two figures quoted earlier do not hold and must not be used: "company month 3.3%" and "family-region-month 7.4%". Both come from `outputs/backtest_metrics.parquet` (`origin == "all"`), where rows are summed by calendar month across all five origins at once, so errors from overlapping origins cancel. The per-origin figures above (3.65% and 7.91%) are the correct ones. The SKU-region 19-month figure is keyed per origin in that file and does hold (12.8%).

## Demand reconstruction and anomalies

| Number | Definition | Value | Source | Status |
|---|---|---|---|---|
| Listed stockout months | months in `inventory_stockouts.csv`; demand is the requested quantity | 5,830 | `outputs/unconstrained_validation.json` `listed_rows` | verified |
| Unlisted stockout months | Electrical Assemblies months in the 2021-22 shortage missing from the file, estimated | 1,925 | same, `unlisted_constrained_rows` | verified |
| Units added for unlisted months | estimated unmet demand | +23,284 | same, `lost_demand_units.estimated_unlisted_months` | verified |
| Hidden-month test | listed months hidden and predicted from shipments, series-grouped 5-fold | row WAPE 0.083 against 0.338 with no correction, on 4,314 rows | same, `methods`, `n_hidden_rows` | verified |
| Unmet demand in listed months | requested minus shipped in the month | 95,150 units | same, `lost_demand_units.listed_months_unmet_in_month` | verified |
| Backorder double count removed | backorder shipped in the next month subtracted | 13,321 units | same, `backorder_double_count_removed` | verified |
| Units never shipped in listed stockout months | the stockout file's lost units; shown on the Stockouts page as "Lost in listed stockouts" | 81,827 | `outputs/unconstrained_validation.json` `lost_demand_units.listed_months_never_shipped` | verified |
| Confirmed backorders | backordered units in listed stockout months, shipped later; Stockouts page | 16,886 | `data/clean/stockouts_clean.parquet` `Backordered_Units`; `web/public/data/stockouts.json` | verified |
| Unmet demand at list price | units unmet in their own month (95,150 listed + 23,284 estimated) times list price; includes backorders shipped later, so it is larger than the value of the 81,827 units never shipped; Stockouts page | $118,476,597 ($118.48M) | `outputs/unconstrained_validation.json` `lost_demand_revenue_usd_at_list_price` | verified |
| PTC-034, Asia Pacific, 2024-12 | requested and shipped units in a listed stockout month | 264 requested, 41 shipped | `data/clean/stockouts_clean.parquet` | verified |

Where these appear on the dashboard (production build, every view opened): the 5,830 listed and 1,925 unlisted stockout months are not printed as single figures on the Stockouts page. It shows units instead (81,827, 23,284, 16,886) and its by-reason table rows add up to 5,830. The cleaning counts 7,364 (T01) and 3,544 (T10) appear on the Data health page under the "Issues" table.

## Cleaning

| Number | Value | Source (`outputs/data_quality_report.json`, rule) | Status |
|---|---|---|---|
| Duplicate Record_ID rows | 7,364 rows, 3,682 ids, 732 groups restate units or revenue; 248,248 to 244,566 rows | T01 | verified |
| Region spellings | 31 to 6 (6,117 rows) | T06 | verified |
| Customer spellings | 220 to 12 (2,455 rows, min similarity 95.7) | T09 | verified |
| Price x100 | 614 rows | T11 | verified |
| Price x10 (with units x0.1, 385 rows in T13) | 385 rows | T11, T13 | verified |
| Units_Sold blank or "-" | 3,544 rows | T10 | verified |
| Impossible year 2062 | 30 rows | T03 | verified |
| Year/Month disagree with Date | 246 rows | T04 | verified |
| Negative Units_Sold | 491 rows | T12 | verified |
| Clean sales rows | 244,578 | `summary.sales_clean_rows` | verified |

## Submission and scenarios

| Number | Definition | Value | Source | Status |
|---|---|---|---|---|
| Submission rows | rows of `submission.csv` | 58,219 | `submission.csv` | verified |
| Submission total | sum of `Units_Sold_Forecast` | 2,822,368 units | `submission.csv` | verified |
| Submission md5 | file hash, equals `docs/FREEZE.md` | 4e9681a9f02911233b3dce3e0ad7440f | `submission.csv` | verified |
| Forecast without the macro adjustment | `p50_base_no_macro` minus published P50, 19 months | -57,983 units (published total 2.1% higher) | `outputs/review/plan_summary.json` `base_no_macro` | verified |
| EV units, published P50 | EV parts, 19 months | 290,657 | `plan_summary.json` `ev_scenarios.units.base` | verified |
| EV scenarios | decline / hold / recovery / 3-month path | 263,436 / 280,666 / 296,156 / 320,921 | same, `ev_scenarios.units` | verified |
| Upswing scenario | units added in months 1 to 6 | 0 (P50 is already above the upswing target in every month) | `plan_summary.json` `upswing_persists.units.delta` | verified |

The figures "EV hold 275,003" and "upswing +10,880" predate the macro-conditional forecast (D89) and must not be used.

## Insights

| Number | Definition | Value | Source | Status |
|---|---|---|---|---|
| Actions | series rows in the planner action table | 56 | `outputs/review/plan_summary.json` `actions.series_rows` | verified |
| Value at risk | sum over the 56 series of units at risk times the assumed price; a ranking measure, not money at stake | $52,321,882 ($52.3M) | same, `actions.value_at_risk_exception_headline_usd` | verified |
| Lost accounts | series with no order for 6 or more months after a history of orders; P50 = 0 | 16 series (304 rows); 0 of 155 past cases resumed | same, `dormant` | verified |
| Lost accounts, P90 case | units and revenue if all 16 returned | 19,361 units, $16,388,515 | same, `dormant.p90_sum`, `p90_revenue_usd` | verified |
| PTC-005 end of life | EOL month | 2027-05 | `data/clean/sku_master_clean.parquet` | verified |
| PTC-005, North America | units and value at risk | 1,171 units, $2,934,821 | `outputs/review/plan_actions.parquet` | verified |

## Tests and checks

Counts from the final verification run on this branch at c4ed62a (2026-12-10, after all edits).

| Check | Value | Status |
|---|---|---|
| Python tests (`pytest tests`) | 349 passed | verified |
| Playwright tests (`npm run e2e`, production build) | 593 passed | verified |
| Vitest unit tests (`npx vitest run`) | 86 passed | verified |
