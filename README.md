# Celeris demand forecasting

Celeris Automobili Industrial sells about 600 SKUs to OEMs and distributors in six regions, and its sales history is a messy ERP extract that records shipments, not demand. This project cleans that extract and rebuilds what customers asked for in the months when stock ran out. On that demand it forecasts every SKU and region by month from November 2026 to May 2028 (58,219 rows in `submission.csv`), with P10, P50 and P90 ranges. The model follows how customers order: their order cycles, plant shutdowns, launches and end-of-life dates. It does not treat the 3,068 series as generic time series. A static dashboard reads the pipeline outputs and shows history and forecast on one timeline.

**Live dashboard:** https://celeris-demand-dashboard.vercel.app

![Today page at 1440 px wide](docs/screenshots/today-1440.png)

## Headline results

Scored on a rolling-origin backtest: five origins (2023-04, 2023-10, 2024-04, 2024-10, 2025-03), each forecasting the next 19 months, on clean rows only (`outputs/scorecard.parquet`, `docs/generated/SCORECARD.md`).

| Metric | Final model | Seasonal naive |
|---|---|---|
| Row WAPE (SKU x region x month) | 0.2758 | 0.3641 |
| Bias | -0.23% | -4.27% |
| WAPE of monthly company totals | 5.43% | 8.14% |
| P10 to P90 coverage (target 80%) | 81.8% | |

![Company-total demand: history and forecast with P10 to P90 range](docs/figures/company_total.png)

*Company-total demand: history and forecast with P10 to P90 range*

Seasonal naive repeats the same month of the previous year. The same five origins were used to choose the model, so these scores are retrospective and no data was held back untouched (`docs/generated/VALIDATION.md` separates selection origins from confirmation origins).

## Demand reconstructed from stockouts

Shipments understate demand when Celeris ran out of stock. `inventory_stockouts.csv` lists 5,830 constrained months with the units customers requested; for those, demand is the requested quantity. When a listed month carried a backorder into an unlisted month, that month's shipments include the backorder, so it is subtracted. The file is also incomplete: 1,925 Electrical Assemblies months in the 2021-22 semiconductor shortage shipped at the same depressed rate but are not listed. For them, demand is estimated from the month's fill rate and a series factor (`src/celeris/anomalies.py`, `unconstrained_demand`).

Validation: the estimate was tested by hiding listed months and predicting them from shipments (series-grouped 5-fold, 4,314 listed rows). Row WAPE was 0.083 against 0.338 with no correction (`outputs/unconstrained_validation.json`). The estimate adds 23,284 units of unmet demand in the unlisted months.

## The model in brief

- **Order-cycle model.** Each series is classified by how its customer orders (monthly, every second month, quarterly) and when the cycle changed; the forecast keeps the order slots and the level (`src/celeris/cycles.py`).
- **Global LightGBM model** on calendar, lag, event and lifecycle features, rescaled to the cycle model's family level so its total does not drift (`src/celeris/hybrid.py`).
- **Generative model and equal-weight ensemble** of the two.
- **Lifecycle rules.** Zero after end of life and before launch, a run-down share for predecessors after a successor launches, zero for lost accounts, launch curves borrowed from the replaced SKU (`src/celeris/lifecycle.py`).
- **Intervals.** Calibrated row P10 and P90; aggregate intervals from backtest error ratios, never by summing row quantiles (`src/celeris/backtest.py`).

Full method: [docs/METHODS.md](docs/METHODS.md).

## Business rules

Each rule in section 3 of the problem statement (`data/raw/problem_statement.pdf`):

| Rule | Where it is implemented | Test |
|---|---|---|
| 1. Date is authoritative over Year and Month | `src/celeris/clean.py` `fix_dates` | `tests/test_clean_rules.py::test_fix_dates_date_wins_over_month_column`, `tests/test_first_pass.py::test_month_off_by_one_rows_follow_date` |
| 2. A repeated Record_ID keeps the latest Load_Timestamp | `src/celeris/clean.py` `dedupe` | `tests/test_clean_rules.py::test_dedupe_keeps_latest_load_timestamp_even_when_listed_first`, `tests/test_first_pass.py::test_dropped_duplicates_are_exactly_the_older_loads` |
| 3. Zero means no order; a missing row is not a zero | `src/celeris/clean.py` `build_panel` | `tests/test_clean_rules.py::test_build_panel_lost_rows_are_not_zero_and_inherit_attributes`, `tests/test_first_pass.py::test_lost_row_and_erp_gap_demand_is_nan_never_zero` |
| 4. One USD price per SKU, same in every region, changing on 1 January except listed surcharges | `src/celeris/clean.py` `reference_prices`, `fix_numbers` | `tests/test_first_pass.py::test_one_price_per_sku_and_price_period`, `tests/test_first_pass.py::test_h2_2022_price_is_106_percent_of_h1` |
| 5. No sales after EOL_Date or before Launch_Date | `src/celeris/hybrid.py` `apply_lifecycle` | `tests/test_outputs.py::test_no_sales_after_eol_or_before_launch`, `tests/test_first_pass.py::test_submission_zero_outside_lifecycle` |
| 6. Customers order on their own cycle, which can change | `src/celeris/cycles.py` `fit_cycle`, `cycle_regimes` | `tests/test_cycles_leakage.py::test_fit_cycle_monthly_bimonthly_quarterly_and_two_of_three`, `tests/test_cycles_leakage.py::test_cycle_regimes_dates_a_change` |
| 7. Forecast unconstrained demand | `src/celeris/anomalies.py` `unconstrained_demand` | `tests/test_first_pass.py::test_demand_equals_requested_for_listed_keys`, `tests/test_first_pass.py::test_unlisted_ela_estimate_never_below_units_sold` |

## What each component adds

Each step adds one piece to the previous one, scored on the same backtest rows ([docs/generated/ABLATION.md](docs/generated/ABLATION.md)).

![Row WAPE per ablation step, seasonal naive at the top and the final model at the bottom](docs/figures/ablation.png)

| Step | Row WAPE | Change |
|---|---|---|
| Seasonal naive on recorded shipments | 0.373 | |
| + stockout correction (seasonal naive on demand) | 0.364 | -0.009 |
| + order-cycle model | 0.334 | -0.030 |
| + global ML model, no event features | 0.290 | -0.044 |
| + calendar-event features | 0.288 | -0.002 |
| + hybrid rescaling to cycle family level | 0.282 | -0.006 |
| + generative model, equal-weight ensemble | 0.276 | -0.006 |
| + lifecycle rules (lost accounts, EOL run-down) | 0.276 | -0.000 |
| + interval calibration (coverage 0.815 to 0.818) | 0.276 | 0.000 |

## Tried and rejected

Details in [docs/generated/EXPERIMENTS.md](docs/generated/EXPERIMENTS.md) and [docs/DECISIONS.md](docs/DECISIONS.md).

- **Macro level adjustment (D87).** A per-family multiplier from Industrial_Util_Rate_Pct passed its gate (confirmation row WAPE 0.2780 to 0.2727), but only because it read the macro csv path for months after each origin. Built from data available at each origin, confirmation row WAPE was 0.2782 against 0.2780 for the baseline, with bias +3.1%, so it fails. It is kept as a scenario only (D88).
- **Upswing in P50 (D66).** Carrying the trailing 3-month growth into the first months made the held-out origin 2025-03 worse: company-total error over months 1 to 3 went from 2.3% to 10.5%. It is a scenario on the what-if page, not part of P50.
- **Near-term level adjustment (D35, D66).** Carrying the recent level forward (a momentum level) scored a level-test WAPE of 0.145 against 0.064 for the flat cycle level, so P50 keeps the flat level.
- **Off-phase zero imputation (data point 4.5 in [docs/CRITIQUE_RESPONSE.md](docs/CRITIQUE_RESPONSE.md)).** 125 of 925 lost-row months fall off the order phase (2,645 imputed units). Setting them by the full-history cycle would leak information from after a backtest origin, so the imputation stays as it is.

## Limits

- **Unlisted 2021-22 stockout months.** The 1,925-month estimate (+23,284 units) cannot be tested directly because those months have no listed value to hide; the hidden-month test above is on listed months.
- **Series that lose to seasonal naive.** The final model is worse than seasonal naive for 11.5% of series (`outputs/review/val_series_vs_snaive.parquet`).
- **Aggregate intervals are slightly conservative.** They are nominal 80% ranges. In the backtest they held the actual 81.1% to 85.0% of the time, depending on the level (`outputs/aggregate_interval_ratios.parquet`). Row coverage of 81.8% is the headline.
- **The macro path scenario is conditional.** `p50_macro_path` (+57,774 units over 19 months, +2.1%) assumes the macro path given in `macro_indicators.csv`. Its backtest gain is not reproducible with information available at forecast time, and the projected path is smoother than history (D87, D88).

## Reproduce

A shallow clone is enough; nothing reads git history.

```bash
git clone --depth 1 https://github.com/dhruvvvgg/mks-aiml-hackathon.git
cd mks-aiml-hackathon
make setup      # pip install -r requirements.txt (Python 3.13)
make pipeline   # raw CSVs -> data/clean, outputs, submission.csv (about 18 minutes on 4 cores)
make test       # unit, leakage, output and submission tests (about 5 minutes)
make verify     # fresh clone, make all, byte-compare the key outputs
```

Dashboard (Node 20.9 or newer):

```bash
make app         # export outputs to web/public/data, then the dev server on http://localhost:3000
make app-build   # the same export, then the static build in web/out
```

## Repo map

| Path | Contents |
|---|---|
| `data/raw/` | the seven input files and the problem statement |
| `data/clean/` | cleaned tables (generated) |
| `src/celeris/` | pipeline: cleaning, anomalies, features, backtest, forecast, reports |
| `src/export_web/` | export of the frozen outputs to the dashboard |
| `web/` | the static Next.js dashboard and its Playwright tests |
| `outputs/` | data-quality report, anomaly register, backtest, forecast, scenarios |
| `tests/` | pytest suite |
| `experiments/` | experiments quoted in the docs (`make experiments`) |
| `submission.csv` | the forecast in the required format |

## Docs index

| Document | What it covers |
|---|---|
| [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) | ten-minute walkthrough, generated from stored outputs |
| [docs/CASE_STUDY.md](docs/CASE_STUDY.md) | one series from raw shipments to a planner action |
| [docs/METHODS.md](docs/METHODS.md) | how the forecast is made and validated |
| [docs/DECISIONS.md](docs/DECISIONS.md) | every decision with its evidence |
| [docs/DATA_QUALITY.md](docs/DATA_QUALITY.md) | data issues by type and file, before and after |
| [docs/DISCOVERY.md](docs/DISCOVERY.md) | what the data turned out to be |
| [docs/INSIGHTS.md](docs/INSIGHTS.md) | findings for planners |
| [docs/DASHBOARD.md](docs/DASHBOARD.md) | dashboard views, data flow and tests |
| [docs/WALKTHROUGH_DASHBOARD.md](docs/WALKTHROUGH_DASHBOARD.md) | two-minute click path through the dashboard |
| [docs/CRITIQUE_RESPONSE.md](docs/CRITIQUE_RESPONSE.md) | how each review point was handled |
| [docs/SCHEMAS.md](docs/SCHEMAS.md) | columns of every output file |
| [docs/FREEZE.md](docs/FREEZE.md) | md5 of every frozen output |
| [docs/generated/](docs/generated/) | backtest, scorecard, ablation, experiments, validation, data evidence and planning tables |
