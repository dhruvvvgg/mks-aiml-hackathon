# Celeris demand forecasting

Celeris Automobili Industrial sells about 600 SKUs to 12 OEM and distributor customers across six regions. Its sales history is a 248,248-row ERP extract that records shipments, not demand, and it is full of duplicates, spelling variants and price errors. This project cleans that extract, rebuilds what customers actually asked for in the months when stock ran out, and forecasts every SKU and region by month from November 2026 to May 2028.

The output is `submission.csv`: 58,219 rows, 2,764,379 units, with P10, P50 and P90 ranges behind every row. The model follows how this customer base orders (order cycles, plant shutdowns, launches, end-of-life dates) instead of treating 3,083 series as generic time series.

**Live dashboard:** https://celeris-demand-dashboard.vercel.app

## Results

Scored on a rolling-origin backtest. Five origins (2023-04, 2023-10, 2024-04, 2024-10, 2025-03) each forecast the next 19 months, the same horizon as the submission, on clean rows (270,713 rows in total).

| Metric | Final model | Seasonal naive |
|---|---|---|
| Row WAPE (SKU x region x month) | **0.2758** | 0.3641 |
| Bias | -0.23% | -4.27% |
| WAPE of monthly company totals | 5.43% | 8.14% |
| P10 to P90 coverage (target 80%) | 81.8% | |

![Company-total demand: history and forecast with P10 to P90 range](docs/figures/company_total.png)

The result holds when any single origin is dropped: row WAPE stays between 0.2742 and 0.2782, bias between -1.6% and +0.8%, and the gain over seasonal naive between 0.086 and 0.091. Interval multipliers refitted without an origin cover 80.2% to 81.9% of that origin's actuals, so the ranges are calibrated rather than just wide (`docs/generated/VALIDATION.md`, section 3).

Seasonal naive repeats the same month of the previous year. The same five origins were used to choose the model, so these are retrospective scores. `VALIDATION.md` separates selection origins from confirmation origins for every choice that was tuned.

## What was wrong with the data

Each fix is a numbered rule with a row-level audit trail (`outputs/audit_log.parquet`, `docs/DATA_QUALITY.md`). The larger ones:

| Issue | Rows | Fix |
|---|---|---|
| Repeated Record_ID (3,682 ids; 732 groups restate units or revenue) | 7,364 | keep the latest Load_Timestamp |
| Non-standard date layout | 9,821 | normalised to YYYY-MM |
| Year/Month disagree with Date (every one loaded a month later) | 246 | set from Date |
| Region written 31 ways | 6,117 | mapped to 6 regions |
| Customer name written 220 ways | 2,455 | mapped to 12 customers by fuzzy match (min similarity 95.7) |
| SKU_ID format variants | 3,683 | normalised to AAA-NNN |
| Unit price x100 or x10 | 614 + 385 | set to the SKU-period list price |
| Units_Sold blank or "-" | 3,544 | treated as missing, recovered from revenue where possible |
| Impossible year 2062 | 30 | set from the Year column |

After cleaning: 244,578 sales rows, one per Date, SKU and Region, and 3,083 series. A missing row is never treated as a zero sale.

## Demand, not shipments

Shipments understate demand when Celeris ran out of stock, so the model is trained on unconstrained demand.

- `inventory_stockouts.csv` lists 5,830 constrained months with the units customers requested. For those months, demand is the requested quantity.
- When a listed month pushed a backorder into the next month, that month's shipments include the backorder, so it is subtracted.
- 1,925 Electrical Assemblies months in the 2021-22 semiconductor shortage shipped at the same depressed rate but are missing from the file. Their demand is estimated from the month's fill rate and a series factor, which adds 23,284 units.

The correction was tested by hiding 4,314 listed months and predicting them from shipments alone (series-grouped 5-fold). Row WAPE was 0.083, against 0.338 with no correction (`outputs/unconstrained_validation.json`).

## The model

```mermaid
flowchart LR
    A[Raw ERP extract<br/>248,248 rows] --> B[Cleaning rules<br/>audit log per row]
    S[Stockout file<br/>5,830 months] --> C
    B --> C[Unconstrained demand<br/>3,083 series]
    C --> D[Order-cycle model]
    C --> E[Global LightGBM]
    D --> F[Hybrid: LightGBM rescaled<br/>to cycle family level]
    E --> F
    C --> G[Generative customer model]
    F --> H[50/50 blend]
    G --> H
    H --> I[Lifecycle rules<br/>launch, EOL, lost accounts]
    I --> J[Calibrated P10 / P50 / P90]
    J --> K[submission.csv<br/>58,219 rows]
    J --> L[Scenarios and planner actions]
    L --> M[Dashboard]
```

- **Order-cycle model.** Each series is classified by how its customer orders: 2,297 series monthly, 296 every second month, 472 on a three-month pattern. The model also dates when a customer changed cycle, and the forecast keeps the order slots and the level (`src/celeris/cycles.py`).
- **Global LightGBM model** on calendar, lag, event and lifecycle features, rescaled to the cycle model's family level so its total cannot drift (`src/celeris/hybrid.py`).
- **Generative customer model**, which simulates release cycles and regional shutdown calendars. It is blended 50/50 with the hybrid of the first two. Any weight from 0.3 to 0.7 gives row WAPE 0.2758 to 0.2770, so the equal weight was not tuned.
- **Lifecycle rules.** Zero before launch and after end of life. A predecessor runs down at 0.58 of its level once its successor launches (the average of six past replacements). Launches borrow their curve from the SKU they replace. The 16 lost or dormant accounts get P50 = 0: across 155 backtest cases none of them came back, which caps the chance of a restart at about 2%.
- **Intervals.** Row P10 and P90 are calibrated by order-cycle group, with an extra multiplier for the top P50 decile. Aggregate ranges come from backtest error ratios at each level, never from summing row quantiles.

Features use only data available at each origin, and leakage tests check this. Announcements count only from their announcement date (D86). Full method: [docs/METHODS.md](docs/METHODS.md).

## What each component adds

Each step adds one piece to the one before, on the same backtest rows ([docs/generated/ABLATION.md](docs/generated/ABLATION.md)):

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

The lifecycle rules barely move WAPE because the backtest has few such rows. Their value is in the forecast window, where 156 rows fall after an end-of-life date and 304 belong to lost accounts.

## What a planner gets

The dashboard and [docs/INSIGHTS.md](docs/INSIGHTS.md) turn the forecast into owned actions, each with its size, confidence and source file. The action table holds 56 series with $53.3M of value at risk. The top five:

| Series | Risk | Units at risk | Value at risk | Owner |
|---|---|---|---|---|
| PTC-005 / North America | end of life 2027-05 | 1,244 | $3.12M | product management |
| PTC-005 / India | end of life 2027-05 | 1,032 | $2.59M | product management |
| PMP-019 / Europe | EV growth regime | 1,400 | $2.26M | demand planner |
| PTC-002 / North America | lost account | 2,104 | $2.06M | sales |
| PTC-003 / Europe | lost account | 2,171 | $1.97M | sales |

Main findings:

- **EV is the most uncertain segment.** Same-store EV demand fell 3.7% over 12 months, but rose 10.8% over 6 months and 21.7% over 3. With the windows disagreeing, the forecast carries EV at the model level (284,772 units over 19 months) and keeps the alternatives as scenarios. EV backtest WAPE is 0.340, against 0.445 for seasonal naive.
- **16 accounts have stopped ordering.** The same customers still order dozens of other parts at flat volumes, and nothing in the data explains the stops. P50 is zero for these series. If the accounts did come back, the P90 case is 19,361 units ($16.4M), so sales should confirm with each customer before any cover is bought.
- **Three products reach end of life in 2027** (PTC-005, PMP-003, THM-001), each with a successor launching just before. Successors have never kept the old part's volume: the ratio ranged from 0.51 to 1.69 across six past pairs.
- **Launches are the weakest forecasts.** Across 230 launches that started after a backtest origin, WAPE was 0.648. Plan on the launch-curve band, not the P50.
- **Orion Driveline's North American retooling shutdown in July and August 2027** takes the base P50 for those two months to 0.471 of normal (2,805 units). The only analogue, a 2023 strike at another customer, dropped demand to 0.22 of normal, so the depth is uncertain and is adjustable in the what-if view.
- **Price rises can pull orders forward.** Before the announced 9% rise of January 2023, December demand ran 19.1% above normal and January 12.9% below, with no net gain, driven by Tier-1 distributors and the aftermarket. Six unannounced 2-5% rises left no trace.
- **Summer shutdowns repeat every year.** North American July runs at 0.55 to 0.63 of normal, followed by a 22% to 38% catch-up in August. European August runs at 0.43 to 0.48 of normal.

## Scenarios

None of these are in the P50. Each is stored next to the base forecast and shown on the dashboard's what-if page.

| Scenario | What it assumes | Effect |
|---|---|---|
| EV decline | 12-month EV rate continues | 263,436 EV units (-21,336) |
| EV hold | old plateau rule applied | 275,003 EV units (-9,769) |
| EV recovery | 6-month EV rate | 296,156 EV units (+11,385) |
| EV 3-month path | +21.7% continues | 320,921 EV units (+36,149) |
| Upswing | recent growth in months 1 to 6 | +10,880 units |
| Price pull-forward | 2023 channel effects scaled to the 2027 and 2028 rises | mostly timing; net +11,105 units over four months |
| Orion shutdown depth | from no effect to no orders | 5,953 to 0 units for Jul-Aug 2027 |
| Macro path | Industrial_Util_Rate path in `macro_indicators.csv` | +57,774 units (+2.1%); conditional, see below |

## Tried and rejected

Every candidate change had to beat the current model on a pre-set test. These did not ([docs/generated/EXPERIMENTS.md](docs/generated/EXPERIMENTS.md), [docs/DECISIONS.md](docs/DECISIONS.md)):

- **Macro level adjustment (D87).** A per-family multiplier from Industrial_Util_Rate passed its gate (confirmation row WAPE 0.2780 to 0.2727, company-total WAPE 6.20% to 4.19%). A review then found that the backtest had read macro values from after each origin. Rebuilt from data available at each origin, confirmation row WAPE was 0.2782 against 0.2780, with bias +3.1%, so the gain came entirely from knowing the future path. The projected path is also much smoother than history (month-to-month std 0.26 against 0.55 since 2023). The adjustment is kept as a conditional scenario only. The diagnostics are at [commit 07336d1](https://github.com/dhruvvvgg/mks-aiml-hackathon/tree/07336d1/experiments/macro_level).
- **Upswing in P50 (D66).** Carrying trailing 3-month growth into the first months raised company-total error over months 1 to 3 at the 2025-03 origin from 2.3% to 10.5%.
- **Near-term level adjustment (D35, D66).** A momentum level scored 0.145 on the level test, against 0.064 for the flat cycle level.
- **Off-phase zero imputation.** Setting 125 off-phase lost-row months (2,645 units) by the full-history cycle would leak information from after a backtest origin.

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

## Limits

- **The 2021-22 unlisted stockout estimate** (+23,284 units) can't be tested directly, because those months have no listed value to hide.
- **11.5% of series** forecast worse than seasonal naive (`outputs/review/val_series_vs_snaive.parquet`).
- **Aggregate ranges are slightly conservative.** They are nominal 80% ranges that held the actual 81.1% to 85.0% of the time, depending on the level. The headline is row coverage, 81.8%.
- **EV and launches** carry the highest error: WAPE 0.340 and 0.648.
- **The macro path scenario is conditional** on the csv's projected path, and its backtest gain does not survive without future information.

## How it is checked

- `make verify` clones the repo fresh, rebuilds everything from the raw CSVs and byte-compares the key outputs, `submission.csv` included.
- 337 Python tests cover the cleaning rules, leakage, outputs and the submission format. 578 Playwright tests cover the dashboard.
- Every figure in the docs and on the dashboard is checked against its source file (`outputs/number_audit.json`, `outputs/app/dashboard_audit.json`).
- `docs/FREEZE.md` lists the md5 of every frozen output. The tag `submission-final` marks the commit behind `submission.csv`.
- Every modelling and cleaning choice is logged with its evidence and the alternatives considered in [docs/DECISIONS.md](docs/DECISIONS.md).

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
