# Methods

We model how customers create demand (release cycles, plant shutdowns, stockouts) rather than treating 3,068 series as generic time series, and every forecast adjustment traces to a data fix, a business rule or a tested mechanism.

A series is one SKU in one region. `outputs/forecast_full.parquet` holds 3,068 of them (58,219 rows, 19 months from November 2026 to May 2028), the same count as `data/raw/test.csv`. The history holds 3,083 (`docs/DATA_QUALITY.md`).

This file explains how the pipeline turns seven raw files into `submission.csv`, and why each modelling choice was made. Full result tables are generated into `docs/generated/BACKTEST.md`; numbers quoted here come from those tables, from `outputs/*.json` and from the review evidence in `outputs/review/` (readable versions: `docs/generated/DATA_EVIDENCE.md`, `docs/generated/VALIDATION.md`, `docs/generated/PLANNING.md`). Decisions are logged in `docs/DECISIONS.md`.

Terms used throughout:

- Origin: a date from which a forecast is made using only data up to that date. The backtest uses five origins (2023-04, 2023-10, 2024-04, 2024-10, 2025-03), each forecasting 19 months ahead.
- Row: one SKU in one region in one month. Row WAPE is WAPE computed over all rows.
- WAPE (weighted absolute percentage error): the sum of absolute forecast errors divided by the sum of actual demand. Lower is better.
- Bias: forecast total minus actual total, divided by actual total. Negative means under-forecasting.
- Seasonal naive: the forecast is the same month one year earlier. It is the baseline we always quote next to our own score: the final model's row WAPE is 0.2727 against 0.3641 for seasonal naive (`outputs/scorecard.parquet`, 270,713 clean rows; 0.2758 before the macro level adjustment of D89).
- P10, P50, P90: the low case, middle case and high case. Demand should fall below P10 about one time in ten and above P90 about one time in ten; the 80% range is P10 to P90.
- Coverage: the share of actual values that fall inside the 80% range. Width: how wide that range is relative to the forecast. A range that covers 80% but is very wide is not useful, so both are reported.
- Clean subset: backtest rows whose target month was read straight from the raw file with no reconstruction (270,713 of 278,337 rows; section 3).

## Target: what we forecast

We forecast unconstrained demand: what customers asked for in each month, for each SKU in each region. It is not the same as shipments. Shipments fall below demand when Celeris cannot ship what was asked (stockouts), and they can be recorded wrongly or missing. The target is built from the shipment history by the rules below, and every row of the clean panel (245,507 series-months) falls into exactly one of the first eight situations. The last four are overlays: a row can be an ordinary shipment and also carry a repaired sign or scale error, or sit inside a customer event. Source: `outputs/review/data_taxonomy.parquet`, readable in `docs/generated/DATA_EVIDENCE.md` section 1.1.

| Situation | Rows | Units shipped -> demand | Treatment | Example |
|---|---|---|---|---|
| Observed shipment | 200,544 | 11,478,184 -> 11,478,184 | Target = units shipped | BSS-001, Asia Pacific, 2020-01: shipped 44, demand 44 |
| Observed zero month (no order that month) | 34,650 | 0 -> 0 | Target = 0; a real month without an order | BSS-001, Asia Pacific, 2019-02: row present with 0 units |
| Listed stockout | 5,830 | 140,554 -> 235,319 | Target = `Requested_Units` from the stockout file (what the customer asked for) | BSS-016, Latin America, 2025-11: asked 81, shipped 72, target 81 |
| Estimated stockout (month not listed) | 1,925 | 47,849 -> 71,133 | Target = shipped / month fill rate x series factor | ELA-013, North America, 2021-03: shipped 25, fill rate 0.90, estimated demand 32.4 |
| Backorder carried in | 1,048 | 56,917 -> 43,596 | Target = shipped minus last month's backorder (that part was last month's demand) | BSS-015, India, 2023-04: shipped 86 included 9 backordered units, target 77 |
| Genuine stop (lost account) | 202 | 0 -> 0 | Kept as zero demand; forecast P50 = 0, P90 = the earlier monthly level | BSS-034, North America, 2026-01 (16 series; last order 2025-11) |
| ERP gap (Latin America, EV-033) | 383 | no units | Target left missing; imputed (flagged) for lag features only | BSS-001, Latin America, 2023-03: no usable units |
| Lost row (not ERP) | 925 | no units | Target left missing; imputed from the same month in earlier years, for lag features only | BSS-001, Asia Pacific, 2024-09: row absent between two present months |
| Overlay: sign error (negative units) | 490 | 26,433 -> 26,650 | Sign flipped (revenue too); stays an observed shipment | BSS-002, Middle East & Africa, 2024-12: raw -31, repaired 31 |
| Overlay: scale error (x10, x100, x0.1) | 717 | 40,446 -> 41,030 | Units replaced by revenue / list price; stays an observed shipment | BSS-002, Middle East & Africa, 2024-05: raw 2,700, repaired 27 |
| Overlay: Nexon strike EV-038 | 93 | 1,138 -> 1,141 | Kept in history (a real fall in demand, not an error); not repeated in the forecast | CSS-081, Europe, 2023-11: shipped 21 against 54 a year earlier |
| Overlay: Orion shutdown EV-062 (forecast window) | 124 | forecast only | P50 x square root of the analogue ratio, P10 x the analogue ratio, P90 unadjusted | CSS-036, North America, 2027-08: forecast 18.4 against 39.1 before the event factor |

How shipments become demand. In the months the stockout file lists, demand is the quantity the customer requested. Units that were unmet in those months total 95,150; 81,827 of them were never shipped later. In shortage months the file does not list, demand is estimated from the shipped units and the month's fill rate (shipped divided by requested), adding 23,284 units. Backorders are shipped later, so the carried-in part is removed from the month it ships in; this removes 13,321 units of double counting. Source: `outputs/unconstrained_validation.json`, repeated in the taxonomy file. Over the 94 history months, reconstructed demand is 11,828,232 units against 11,723,504 shipped, 104,728 more (`outputs/review/plan_three_series.parquet`).

How a missing row is classified. The split between observed, zero, lost row and ERP gap uses whether a row exists and the ERP dates; it does not use the order cycle (`clean.build_panel`). A row with units above 0 is observed, a row with 0 units is a zero month, and a month with no row inside the series' life is a lost row, or an ERP gap if it falls in Latin America, March to May 2023. The order cycle enters later, in forecasting. As a check that lost rows are not hidden quiet months: 86.5% of lost rows fall in an expected order month, against 99.9% of positive months and 15.5% of zero months (`outputs/review/data_summary.json` missing.lost_rows_vs_cycle, `docs/generated/DATA_EVIDENCE.md` section 2.4). Setting the 925 lost-row months to zero instead of imputing them would change the 19-month total by -10,282 units (-0.377%), measured with the generative model only (`outputs/review/data_sensitivity.parquet`).

## 1. Pipeline

`make pipeline` runs, in order (module in `src/celeris/`):

| Step | Module | Produces |
|---|---|---|
| clean | `clean.py` | `data/clean/*.parquet`, `outputs/audit_log.parquet`, `outputs/data_quality_report.json` |
| anomalies | `anomalies.py`, `cycles.py` | unconstrained demand panel, order cycles, event effects, anomaly register |
| drivers | `drivers.py`, `price_effects.py` | macro lead-lag tables, EV shift (`drivers.py`); price-rise effect with placebo tests (`price_effects.py`, the only source; `price_pullforward.parquet` is a view of it) |
| level | `level_test.py` | out-of-sample test of family level models, window level errors |
| backtest | `backtest.py`, `features.py`, `ml.py`, `hybrid.py`, `lifecycle.py` | rolling-origin predictions (all and clean subsets), segments, interval calibration, launch backtests |
| ablation | `ablation.py` | `outputs/ablation.parquet`, one piece added per step |
| forecast | `forecast.py`, `macro_level.py` | `outputs/forecast_full.parquet`, hierarchy, `submission.csv`; the macro level adjustment (D89, section 6b) multiplies P50 and the uncalibrated q10 / q90 by one factor per forecast month |
| sanity | `sanity.py` | `outputs/forecast_sanity.json` |
| insights | `insights.py` | `outputs/insights.json`, `outputs/exception_list.parquet` |
| review | `review_data.py`, `review_validation.py`, `review_planning.py` (step `review` of `celeris.run`) | `outputs/review/*`, `docs/generated/DATA_EVIDENCE.md`, `VALIDATION.md`, `PLANNING.md` |
| report | `report.py` | `docs/DATA_QUALITY.md`, `docs/SCHEMAS.md`, `docs/generated/BACKTEST.md`, `docs/generated/ABLATION.md` |

`make verify` (`verify.py`) clones the committed state, deletes every generated file, runs
`make all` and compares the submission, forecast, hierarchy, backtest predictions and clean data
byte for byte with the working copy (`outputs/verify_report.json`).

The backtest is split into an expensive part (the four LightGBM models and every baseline per
origin, cached under `outputs/cache`) and a cheap assembly (combination, rescaling, lifecycle and
dormant rules, calibration), so every post-processing experiment reuses identical model outputs.

Everything is deterministic: fixed seeds, `deterministic=True` in LightGBM, pinned packages, no
network access.

## 2. Cleaning

Rules T00-T19 (train), M01-M02 (master), M09-M13 (macro), E01 (events), S01-S03 (stockouts), X01-X03 (test) are listed with counts in
`docs/DATA_QUALITY.md`. The principles:

- Repair, never delete. Every changed cell has an audit row (raw row id, column, old, new, rule,
  reason).
- Use the strongest independent evidence available: Load_Timestamp for dates, the SKU-period
  list price for prices, revenue / list price for units, the stockout file for shipped units.
- A missing row is never a zero. Holes are `lost_row` or `erp_gap`, excluded from training
  targets and imputed only for lag features, using earlier months only (same month one and two
  years before, which keeps the order phase because every order period divides 12).
- Labels that cannot be resolved go to a separate bucket (14 rows) instead of being guessed.

## 3. Target: unconstrained demand

Business rule 7 asks for demand, not shipments. The target `demand` is:

1. `Requested_Units` in the 5,830 months the stockout file lists;
2. units minus the carried-in backorder in a month that follows a backorder and is not itself
   listed (otherwise last month's demand is counted twice);
3. for Electrical Assemblies months inside the semiconductor shortage that the file does not list:
   `shipped / month fill rate x series factor`, where the month fill rate comes from listed rows
   and the series factor is the series' own requested / estimated ratio over its listed months,
   shrunk towards 1 with a 50-unit prior;
4. units elsewhere.

An estimated month is never below the units actually shipped (a test checks it).

Validation of step 3: listed shortage months were hidden by series fold (5 folds, 4,314 rows) and
re-estimated from shipped units. Row WAPE against the hidden `Requested_Units` was 0.083 (bias
+0.06%) against 0.338 with no correction and 0.112 with the month fill rate alone
(`outputs/unconstrained_validation.json`). The shrinkage prior (50) was chosen on the same folds in an exploratory run; only the chosen
setting's result (0.0827) is stored. Every hidden row is a semiconductor-shortage month of Electrical Assemblies (ELA), so the 0.083 applies to the kind of month where the method is used (unlisted ELA shortage months). It says nothing about other stockout reasons, and production does not apply the method to them: the 1,516 other listed rows (four other reasons, seven families) use `Requested_Units` directly. Scoring them with the same estimator gives WAPE 0.370, so the estimator should not be reused for other reasons without its own validation. Within the validated rows the only segment above twice the overall error is the under-25% fill-rate band: 47 rows, WAPE 0.54, 0.14% of requested units (`outputs/review/data_stockout_segments.parquet`, `docs/generated/DATA_EVIDENCE.md` section 3.5).

The training target `demand_train` additionally caps one-off orders at 1.5x the median of the
previous 12 months' orders. A candidate is an order more than 4x that median and 20 units above
it; it is a one-off only if the next order is back below 2.5x the median, otherwise it is a level
shift (new region ramp, launch growth, longer order cycle) and is kept. This gives 451 one-offs
and 114 level shifts. The decision is known only in the month of that next order, so features at
an origin and training labels for an origin use a cap only if the confirming order is at or
before that origin. With these causal rules nothing a model sees was informed by later data; the
leakage test scrambles all future values and all not-yet-known cap times and checks that every
feature is unchanged.

What is causal and what is not. Gap filling (`anomalies.fill_missing`) and the one-off caps are causal per origin: a hole at month t is filled only from months before t, and a cap is used only if the confirming order is at or before the origin. The headline scores exclude every reconstructed month (the clean subset, below), so they do not depend on the stockout estimator. What is not causal: the stockout estimation method (its form, the 50-unit prior, the choice of month fill rate) and the anomaly rules (sign and scale repair, the one-off thresholds of 4x, 20 units and 2.5x) were designed once, looking at all the history. They were not re-designed origin by origin, so a backtest origin did not "discover" them from earlier data alone.

What the clean filter excludes, and how the reconstruction was checked. Of 278,337 backtest rows (13,234,679 units), the clean subset keeps 270,713 rows (97.3%) and 12,887,230 units (97.4%). The 7,624 excluded rows (2.7%, 347,449 units) are: 1,830 listed stockouts, 1,300 backorder-adjusted months, 3,373 rows whose units were recovered from revenue, 528 scale-fixed rows and 593 sign-fixed rows (`outputs/review/val_clean_filter.parquet`). The excluded months are the ones where the target was reconstructed, so they are not scored in the headline; the reconstruction is checked separately by the hidden-month test above: 4,314 hidden rows in 5 folds, WAPE 0.083 against 0.338 with no correction, bias +0.06% (`outputs/unconstrained_validation.json`). Both facts are needed: the headline leaves out 2.7% of rows, and the method that fills those months is accurate on the hidden months of the kind it was built for.

## 4. Order timing

Customers order on fixed patterns (rule 6). `cycles.fit_cycle` scores every period k in
{1, 2, 3, 4, 6} with a slot mask chosen by majority vote per position, and keeps a longer
period only if it fits at least 5 points better. `cycle_regimes` slides a 12-month window to
date changes. Latest regimes: monthly 2,297 series, bimonthly 296, period 3 with one slot 242,
period 3 with two slots 230.

The **order-cycle model** (`models.cycle_model`) is the explicit timing model: expected order
months from the current pattern, order size = mean recent in-slot order (deseasonalised by a
region x family calendar index), zero off-slot, zero for series with six or more trailing zero
months (lost accounts; no series in history ever resumed after such a run). It is both a
model in its own right and the level anchor of the final system.

## 5. Features for the global model

`features.origin_frame` builds one row per (series, origin, horizon 1-19) with data up to the
origin only (a test perturbs every value after the origin and checks the features do not move):

- order timing: cycle period, fit score, slot hit rate, whether the target month is an expected
  order month, the cycle model's forecast and order size, months since the last order, dormant flag;
- level and dynamics: means of the last 3/6/12/24 months, last value, same month last year and two
  years back, zero share, positive-order median and CV, 12-month trend ratios;
- seasonality: region x family and region calendar indices estimated before the origin;
- calendar events known in advance: North America July / August, Europe July / August, Lunar New
  Year days in the month (actual dates), Ramadan days, price increase in the month and the next
  month, announced increase, customer shutdowns and capacity steps;
- lifecycle: series age, SKU age, months to EOL;
- macro as of the origin (level and 12-month change of PMI, orders, auto production, vehicle
  inventory, EV adoption): no future macro values;
- categories: family, region, channel, customer, powertrain.

All values are divided by the series' recent mean (scale), so one model serves series of every
size; sample weight = scale, so the loss is in units.

Feature importance (gain, `outputs/feature_importance.parquet`): at every origin the
expected-order-month flag and same month last year dominate, followed by the cycle model's mean
forecast and same month two years back. The regional calendar index is in the top five for the L1 model at 2024-10 but
not at 2025-03 (`outputs/feature_importance.parquet`).

## 6. Models compared

All on the same rows: rolling origins 2023-04, 2023-10, 2024-04, 2024-10 (the task's own
calendar: October origin, November to May of the year after next) and 2025-03, 19 months each,
278,337 series-months of series known at the origin, scored against unconstrained demand.
Headline numbers use the **clean subset** (97.3% of rows): target months whose units were read
straight from the raw file and needed no reconstruction. All-month numbers are in
docs/generated/BACKTEST.md; they differ by at most 0.0004 WAPE and the ranking is the same.
The table below stops at the sprint 2 hybrid. The final system is the ensemble of section 6b, with row WAPE 0.2727 against 0.3641 for seasonal naive (`outputs/scorecard.parquet`; 0.2758 before D89).

| Model (clean subset) | Row WAPE | Bias | Month-total WAPE | Family x region x month WAPE | SKU 19-month total WAPE |
|---|---|---|---|---|---|
| seasonal naive on recorded shipments | 0.373 | -4.0% | 0.079 | 0.108 | 0.167 |
| 12-month moving average | 0.500 | -4.1% | 0.082 | 0.137 | 0.159 |
| seasonal naive | 0.364 | -4.3% | 0.078 | 0.106 | 0.162 |
| Croston / SBA / TSB | 0.501-0.503 | -5.5% to -10.2% | 0.086-0.115 | 0.143-0.163 | 0.172-0.178 |
| order-cycle model | 0.334 | -0.2% | 0.058 | 0.113 | 0.167 |
| LightGBM L1 + tweedie (raw) | 0.288 | -1.6% | 0.084 | 0.105 | 0.152 |
| **sprint 2 hybrid: LightGBM shape x family cycle level** | **0.282** | **-0.2%** | **0.055** | **0.087** | **0.139** |

This table is `docs/generated/BACKTEST.md` (`outputs/backtest_metrics.parquet`), where month-total WAPE pools all origin-months; the scorecard and ablation compute it per origin first, which gives 0.055 for the sprint 2 hybrid.

The ablation (`docs/generated/ABLATION.md`) is a retrospective contribution analysis: each piece was added in the order it was built, after earlier results were known, so it shows what each piece contributes on these five origins and is not an out-of-sample test. Every step is scored on the same clean rows against the same target. It adds one piece at a time on the clean subset: seasonal
naive on shipments 0.373 -> stockout correction 0.364 -> order-cycle model 0.334 -> global ML model
without event features 0.290 -> with event features 0.288 -> hybrid rescaling 0.282 (month-total
WAPE 0.088 -> 0.055) -> generative model, equal-weight ensemble 0.276 -> lifecycle rules 0.276 (no
measurable change: the backtest windows contain almost no lost-account or run-down rows) ->
macro level adjustment (D89) 0.273 (month-total WAPE 0.054 -> 0.037) ->
interval calibration, including the top-decile multiplier of D62 (coverage 0.817 -> 0.818; 0.815 -> 0.818 before D89).

What the measures reward:

- Row WAPE: getting each SKU-region-month right, the planner's view. Optimised by a median-like
  forecast, so it tolerates under-forecasting skewed rows.
- Bias: systematic over- or under-supply over the whole business.
- Month-total and family x region WAPE: what a manager and a production planner see; timing errors
  between series cancel.
- SKU 19-month total WAPE: how much of each part is demanded over the window. It is a demand measure; a purchase plan also needs stock, lead times and order sizes, which are not in the data (see docs/INSIGHTS.md).
- MASE (in the generated tables): every series counts equally, so sparse series are not drowned
  out by big ones. Sprint 2 hybrid 0.695 against 0.908 for seasonal naive; final ensemble 0.667 (`outputs/scorecard.parquet`; 0.676 before D89).
- Zero hit rate: share of true zero months forecast as zero. Seasonal naive copies zeros
  (0.968) but misses volume; the sprint 2 hybrid gets 0.927.

Why the sprint 2 model is a hybrid. The global model is best per row but learned a level drift from
its training years: its bias moves from -12.2% (2023-10 origin) to +8.4% (2024-10), and the drift is
the same in every region, channel and customer. The order-cycle model's flat level is almost
unbiased. Rescaling the global model so each family's 19-month total equals the cycle model's
keeps the row accuracy and removes the drift. Anchoring per series, per family x region x
horizon, per family x region or in total was compared in an exploratory run that was not stored;
per family was kept.

Macro and the level. The published P50 is conditional on the macro path in macro_indicators.csv (D89, section 6b). The forecast without the macro adjustment is kept as the scenario `p50_base_no_macro`, and the stated risk is the one in D89 and the README: if the path is not the true driver, the backtest gain does not hold and the published total is about 2.1% high. The next paragraph records the sprint 1 tests that first kept macro out of the level (D19). They are history; they tested family-total level models, a different thing from the monthly multiplier of D89.

Sprint 1 tests (history, before D89). A separate test (`outputs/level_model_test.parquet`) fitted level models on
earlier origins and scored 19-month family totals out of sample (210 family-windows): flat
level 0.064 WAPE, PMI path 0.175, PMI + orders 0.158, auto production 0.116, all five indicators
0.377, momentum 0.145, macro as of the origin 0.149. The metric is the WAPE of 19-month family
totals over those 210 windows, compared with the flat cycle level; only the 19-month horizon was
tested. Against the flat level the four macro-path variants and "macro as of the origin" are 1.82x
to 5.91x worse (PMI 2.74x, PMI + orders 2.47x, auto production 1.82x, all five 5.91x, macro as of the
origin 2.33x); momentum, which is not a macro variable, is 2.27x. The macro relationships are real in
sample but do not transfer to 19-month level forecasts with this history. The lead-lag result
(`outputs/leadlag_table.parquet`) stays as a monitoring signal and is correlational: it shows which
indicators moved with demand in the past, not that they cause it. We also tested once whether macro
could widen the intervals: the P10 and P90 half-widths were multiplied by a factor that grows with the
3-month change in the PMI or in the New Vehicle Orders Index, fitted on the three early origins and
scored on the two late ones. The fitted strength was zero for both indicators and the late pinball
loss (the quantile penalty, lower is better) did not change (0.1278 to 0.1278), so the test was
rejected: in those two tests macro entered neither the P50 level of 19-month family totals nor the intervals (`outputs/review/plan_macro_interval_test.parquet`;
five origins in all, so this is thin evidence either way). Superseded for the P50 level by D89: a different, gated test (one indicator, Industrial_Util_Rate_Pct, 12-month change, lag 2; a per-month multiplier fitted on the final model's own earlier errors, not a family-total level model) passed its pre-registered gate (D87) and is now in the final model, see section 6b. D89 revisits D19 and D59 for the P50 level. The sentences above describe the tests as they were run before D89.

Other level and combination work in sprint 2 (all rejected on the clean backtest, details in
docs/DECISIONS.md D35, D37, D41): 12- and 24-month means, damped trends and equal-weight
combinations of level estimates (helped 2022 origins, hurt every origin from 2023-06);
levels by region, powertrain or total; learned blends per segment and WLS reconciliation (both rerun in
sprint 4 with the final base models: `outputs/experiments/segment_ensembles.parquet`,
`outputs/experiments/reconciliation.parquet`, `docs/generated/EXPERIMENTS.md`); monthly instead of
every-second-month training origins and sprint 1 hyperparameter variants (exploratory, not stored).

Where the sprint 2 hybrid was weak (generated tables, clean subset; the final ensemble improves
on the two largest gaps: EV 0.326 and Middle East & Africa 0.348, `outputs/scorecard.parquet`; 0.340 and 0.352 before D89):

- Middle East & Africa: row WAPE 0.365 against 0.25-0.31 elsewhere; short history and lower
  volumes per row.
- EV SKUs: WAPE 0.373 and pooled bias +9.3%. By origin the EV bias runs -15.4%, -10.7%, +1.0%,
  +23.4%, +40.7%: the shape model learned EV growth from the 2021-23 ramp and kept it after EV
  demand plateaued in 2024-25. Rescaling per family x powertrain, partial pooling and an
  EV-adoption-index level were tested and none held up leave-one-origin-out (D34); EV parts are on
  the exception list.
- Erratic and lumpy series: WAPE 0.37-0.38 (still well below seasonal naive).
- Series with no clear ordering pattern (cycle k = 0): WAPE 0.86, 0.3% of volume (`outputs/backtest_segments.parquet`, hybrid_lgb).
- Short horizons: at h = 1-4 the raw global model is slightly better than the anchored one
  because the anchor works on the 19-month total; from h = 5 on the hybrid is better.
- At two origins the raw global model beat the hybrid on rows: 2023-04 (0.282 vs 0.286) and
  2024-04 (0.268 vs 0.270).
- Level: the sprint 2 hybrid inherits the cycle model's level error, -4.2% to +5.3% by origin; the final model, after the macro level adjustment (D89), runs -3.6% to +3.0% by origin (+0.5%, -1.5%, -3.6%, -1.8%, +3.0%; `outputs/backtest_predictions.parquet`, clean rows).

## 6b. Sprint 3: the final model is an ensemble

The final forecast is the equal-weight average of two different models, each rescaled so its
19-month family totals equal the cycle model's flat level:

1. the LightGBM hybrid above (global shape model, sections 5-6);
2. a customer-level generative model (`generative.py`): customer release cycles plus regional plant
   shutdown calendars, section 6d. It encodes the rules found in the data
   (docs/DISCOVERY.md section 10): the current order pattern and slots, a habitual closure month per
   series with next-month catch-up, order size proportional to the months an order covers, a level
   from a 24-month window of normalised orders, one seasonal shape per region, a damped powertrain
   trend and multiplicative noise; simulated paths per series (`n_draws` in `generative.py`), mean used for P50. Its free
   parameters were chosen on the three early origins only.

Lifecycle and lost-account rules apply on top; P10 / P90 are the average of the two models' quantiles,
calibrated per order-pattern group. Scorecard (docs/generated/SCORECARD.md), clean subset:

| | LightGBM hybrid (sprint 2) | generative | ensemble (final) |
|---|---|---|---|
| row WAPE | 0.282 | 0.280 | 0.273 |
| bias | -0.2% | -0.2% | -0.7% |
| SKU 19-month WAPE | 0.139 | 0.133 | 0.128 |
| monthly company-total WAPE | 0.055 | 0.055 | 0.037 |
| per-origin WAPE spread | 0.023 | 0.018 | 0.019 |
| late-window WAPE (2024-10, 2025-03) | 0.287 | 0.278 | 0.273 |
| order-timing balanced accuracy | 0.963 | 0.920 | 0.913 |

Row WAPE by origin, clean rows (`outputs/scorecard.parquet`, columns `wape_<origin>`; per-origin differences in `outputs/review/val_origin_wins.parquet`):

| Model | 2023-04 | 2023-10 | 2024-04 | 2024-10 | 2025-03 |
|---|---|---|---|---|---|
| seasonal naive | 0.3786 | 0.3741 | 0.3540 | 0.3528 | 0.3616 |
| order-cycle model | 0.3741 | 0.3428 | 0.3232 | 0.3137 | 0.3178 |
| LightGBM raw | 0.2819 | 0.2879 | 0.2681 | 0.3021 | 0.2983 |
| sprint 2 hybrid | 0.2857 | 0.2804 | 0.2699 | 0.2824 | 0.2925 |
| generative model alone | 0.2910 | 0.2820 | 0.2727 | 0.2750 | 0.2809 |
| **final ensemble** | **0.2823** | **0.2732** | **0.2630** | **0.2654** | **0.2800** |

The final ensemble beats seasonal naive, the order-cycle model and the sprint 2 hybrid at all five origins. It does not beat every candidate: the raw LightGBM model is ahead by 0.0004 at 2023-04 (0.2819 against 0.2823). It wins the other origins against it, and wins every origin against the generative model alone (at 2025-03, 0.2800 against 0.2809; before D89 it lost there, 0.2821 against 0.2809). Alternatives tested and rejected in sprint 3 (two-part
model, temporal aggregation, TSB / IMAPA, segment-weighted ensembles, extra features, reconciliation,
level models) are in docs/DECISIONS.md D43-D52.

EV regime hold (D46, D57, superseded in part by D64): the hold rescales EV parts per family to their flat
cycle level and leaves ICE and Universal parts as they are, so family totals fall by the EV reduction
(D57). Since D64 it applies only when EV same-store growth over 3, 6 and 12 months (each against the
same months a year earlier) is below +10% in every window. At the forecast origin the three windows are
+21.7%, +10.8% and -3.7%, so the hold does not fire: the forecast carries EV parts at the model level
(290,623 EV units as rounded point forecasts; 284,750 before D89) and the hold is stored as a scenario (`p50_ev_switch_on`;
280,673 EV units, `outputs/ev_switch.json`; 275,009 before D89). The rule never fired in the backtest (EV grew 41% or more
on every window before every origin, `outputs/ev_switch_thresholds.parquet`), so it has no backtest
support, and the two short windows contradict the 12-month one. The earlier 12-month-only trigger fired
at the forecast origin; it is replaced, not rerun. An earlier version also rescaled ICE and Universal parts to their flat level, which kept every
family total fixed and only moved units from EV to ICE and Universal parts; on the backtest that
rescaling made ICE and Universal parts worse at every origin (WAPE 0.2692 -> 0.2733,
`outputs/ev_switch_family_test.parquet`), so it was dropped.

Macro level adjustment (D89, `src/celeris/macro_level.py`; first tested and rejected in D87). After the ensemble, P50 and the uncalibrated q10 / q90 are multiplied by exp(beta x) per forecast month (the interval calibration is fitted afterwards, so P10 and P90 follow), with x the 12-month change of Industrial_Util_Rate_Pct at lag 2 (`data/clean/macro_clean.parquet`) and beta fitted by OLS through zero on the final model's own log errors of earlier origins (company coefficient blended 50/50 with a per-family one; expanding window, so the backtest is leak-free; the forecast fit uses all five origins). It was tested as a pre-registered gated experiment: three origins select, two confirm, and the gate (row WAPE gain of at least 0.003 and the other bars in `outputs/experiments/macro_level/summary.json`, `gate_confirmation`) passed on the confirmation origins (row WAPE 0.2780 -> 0.2727). D87 did not ship it on that result; D89 does, because the organisers provide macro values for the whole forecast window, so the provided path is treated as a known input and the conditional backtest as the relevant evaluation. The forecast is therefore conditional on the macro path in macro_indicators.csv. Its stated risk is the origin-available result (feature built only from macro months up to each origin and held at its last value after that: confirmation row WAPE 0.2782 against 0.2780 for the baseline, bias +3.1%, the gate fails; `outputs/experiments/macro_level_origin_available/summary.json`); in that case the published total is about 2.1% high against the scenario `p50_base_no_macro`, which keeps the forecast without the adjustment (`outputs/review/plan_summary.json`, `base_no_macro`: -57,983 units over 19 months, largest monthly change -21,940 in 2027-01; shown on the what-if page as a P50 change only). The projected path is also smoother than history (`outputs/experiments/macro_level_path_check/path_check.json`). Two diagnostics (`outputs/experiments/macro_level/diagnostics.json`): a bias-only control (intercept instead of macro) is worse than the macro version by 0.0127 row WAPE and 3.93 points of company-total WAPE on the confirmation origins; and the forecast sanity rule on year-on-year monthly totals was replaced by the historical range at each month's reference lag (D89: 12-month references 0.419 to 2.920, 24-month references 0.851 to 2.423; the 12-month range is dominated by the 2020-21 COVID swing), `outputs/forecast_sanity.json`. Headline effect on the full backtest (`outputs/scorecard.parquet`, 'sprint 3 final (ensemble)' against 'sprint 3 final before macro level adjustment'): row WAPE 0.2758 -> 0.2727, bias -0.23% -> -0.68%, company-total monthly WAPE 5.43% -> 3.65%, coverage 81.8% -> 81.8%; submission total 2,764,379 -> 2,822,368 units. The multiplier raises P50 about 14-16% in 2026-11..2027-02 and lowers it 6-9% in 2028-01..05 (`outputs/review/plan_base_no_macro_by_month.parquet`). `make experiments` was not rerun after this change, so the tables under `outputs/experiments/` (other than `outputs/experiments/macro_level*/`) still describe the pre-macro model.

## 6c. Why P50 shows small values in months without an order

P50 is an expected value: the average of two models, each of which is itself close to an average
over possible futures. When one model expects an order in a month and the other expects a habitual
closure (or an order a month later), the average puts a small amount in that month. Over a series'
19 months the totals are right; month by month the value is spread. That is why the blended P50
scores worse on order timing (balanced accuracy 0.913) than either model's own timing.

Planners who schedule by month should read `expected_order_month` and `p_order` in
`forecast_full`: the generative model's probability that an order falls in the month, which has the
best timing score on the backtest (0.990, `outputs/order_timing.parquet`). Moving P50 onto those
months while keeping each series' total was tested and rejected: timing improves but row WAPE and
the late windows get worse (D55).

## 6d. The generative model: customer release cycles plus regional plant shutdown calendars

The generative model (`generative.py`) describes each series as a customer who releases orders on a cycle (every month, every second month, or in a three-month pattern) and who skips orders when its plants are closed. The cycle gives the order months; the shutdown calendar gives the months in which an order is unlikely or is followed by a catch-up. It is a model of this ordering behaviour, designed on this data (docs/DISCOVERY.md section 10); we do not claim it is a general forecasting method for other businesses.

Evidence that the shutdown part is real. Months in which an observed series has zero units cluster in one calendar month per region (clean observed series-months at zero, all history; `outputs/review/val_zero_calendar.parquet`, `docs/generated/VALIDATION.md` section 4.2):

| Region | Peak month | Zero series-months | Distinct series | Share of the region's series-months in that month | Peak count / the region's median month |
|---|---|---|---|---|---|
| Europe | August | 1,457 | 215 | 41.9% | 3.1x |
| North America | July | 1,289 | 195 | 38.1% | 3.3x |
| Latin America | December | 935 | 151 | 30.2% | 2.1x |
| Asia Pacific | February | 809 | 117 | 23.0% | 1.7x |
| India | November | 744 | 122 | 24.3% | 1.5x |
| Middle East & Africa | June | 454 | 105 | 19.4% | 1.5x |

Europe in August and North America in July are the clear peaks (more than three times a normal month) and match the summer shutdown events in the events file. Asia Pacific in February matches the Lunar New Year events. The other three peaks are weaker (1.5x to 2.1x) and have no matching holiday in the events file; the model learns them from each series' own zero history rather than from a calendar. We do not name a cause for them.

Robustness. Row WAPE on all five origins, clean rows, with one part of the model switched off or one parameter moved by 50% (`outputs/review/val_generative_robustness.parquet`; the ensemble column is the final pipeline: 0.5 hybrid + 0.5 generative, then the EV and lifecycle rules):

| Variant | Final ensemble | Generative model alone |
|---|---|---|
| Stored parameters | 0.2727 | 0.2802 |
| Closure flag off (no catch-up month after a closure) | 0.2740 (+0.0013) | 0.2820 (+0.0018) |
| Own-cell zero rates off (region x month rate only) | 0.2790 (+0.0063) | 0.2942 (+0.0139) |
| All month-specific zero logic off (one flat zero rate) | 0.2794 (+0.0067) | 0.2932 (+0.0130) |
| Level window 12 or 36 months (stored 24) | 0.2739 (+0.0012) or 0.2719 (-0.0008) | 0.2822 (+0.0020) or 0.2826 (+0.0023) |
| Trend damping 0.25 or 0.75 (stored 0.5) | 0.2726 (-0.0001) or 0.2735 (+0.0008) | 0.2837 (+0.0034) or 0.2809 (+0.0007) |
| Noise parameters sig0, sig1 x0.5 or x1.5 | no change (they widen the simulated spread, not the mean) | no change |

Turning the shutdown logic off costs 0.0067 in the final ensemble and 0.0130 in the generative model alone, so the calendar is doing real work. Moving the parameters by 50% changes the final ensemble by at most 0.0012 in either direction. (The final ensemble column includes the macro level adjustment of D89, which lowers every ensemble figure by about 0.003; it was 0.2758 for the stored parameters before.)

Performance by history length and sparsity (generative model alone, final ensemble; clean rows): fewer than 24 months of history 0.3544 and 0.3413; 24 to 47 months 0.3080 and 0.3021; 48 months or more 0.2663 and 0.2591. Series with fewer than 10 orders in the level window (29,590 rows): 0.3116 and 0.3001, against 0.2764 and 0.2693 for series with 10 or more. Error is higher for short or sparse histories, as expected. The ensemble is better than the generative model alone in every one of these cuts (before D89 it was worse by 0.0010 for 24 to 47 months of history).

Pooled fallbacks. Series without enough history of their own borrow from a pool, and the count is small at every origin (series with forecast rows: 2,841 to 3,029; `outputs/review/val_generative_fallback.parquet`):

| Fallback | Series per origin (2023-04 ... 2025-03) | Share |
|---|---|---|
| No fitted order pattern (own hit rate used) | 10, 27, 12, 7, 8 | 0.2% to 0.9% |
| Fewer than 6 orders: order-size noise fully pooled | 75, 80, 66, 44, 56 | 1.5% to 2.7% |
| Own noise weight below one half (pooled prior dominates) | 669, 645, 633, 611, 608 | 20.1% to 23.5% |
| Fewer than 10 orders: outside the residual pool | 357, 325, 331, 287, 307 | 9.6% to 12.6% |

Every series always takes its seasonal shape from the pooled region x month shape, and its zero probability per calendar month is its own rate shrunk toward the region x month rate. Lost accounts get an all-zero forecast; none are in the backtest windows (0 at every origin), so that rule is untested there.

A held-out-customer test does not apply. Each series is fitted from its own history (with the pooled priors above), so a held-out customer has no fitted state to carry over. The closure-logic and parameter tests above are the robustness tests used instead.

## 6e. Validation context (retrospective)

Status of this evidence: retrospective. All five origins were visible while the pipeline was developed, so there is no untouched holdout and we do not claim one. The checks below show how much the choices depend on the origins used to make them. Full tables: `docs/generated/VALIDATION.md`; stored files `outputs/review/val_*.parquet`.

Selection against confirmation (3.1). Each replayable choice was re-picked using only the three early origins (2023-04, 2023-10, 2024-04) and scored on the two late ones (2024-10, 2025-03) next to the choice in use:

| Choice | Re-picked on early origins | In use | Result on late origins |
|---|---|---|---|
| Weight on the generative model | 0.4 | 0.5 | WAPE 0.2737 against 0.2727 (in use is better) |
| Interval multipliers | fitted on early origins | fitted on all five | coverage 80.2% against 81.0%; pinball P10 0.0518 against 0.0516; P90 0.0758 against 0.0758 |
| Generative parameters | the best early row of the grid is the stored setting (damping 0.5, window 24, closure 0.6 / 2; early WAPE 0.2816) | same | not applicable; sensitivity in section 6d |
| Level method for family totals | average of cycle level and seasonal naive (seasonal naive for the powertrain level) | cycle level | mixed, see below |

Level method, mixed result (`outputs/experiments/level_models.parquet`): the re-picked method is worse than the cycle level on the later test window (2023-07 to 2025-03: family x powertrain 0.0804 against 0.0765; family x region 0.0616 against 0.0547; powertrain 0.0729 against 0.0619; total 0.0472 against 0.0362), but better on its last six monthly origins (2024-10 to 2025-03: 0.0600 against 0.0642; 0.0513 against 0.0545; 0.0276 against 0.0500; 0.0247 against 0.0355). That test window overlaps the backtest origins, so the evidence for the level method is not independent either; we keep the cycle level because it is nearly unbiased over the whole test window (bias -1.6%).

Robustness of the headline row (clean rows):

- Blend weight from 0.3 to 0.7: all-origin WAPE 0.2727 to 0.2739; late-origin WAPE 0.2720 to 0.2751. Bias on the two late origins is +0.6% at every weight, against -0.7% over all five origins (0.2758 to 0.2770, 0.2769 to 0.2807, +3.2% and -0.2% before D89).
- Leave one origin out (drop one, score the other four): WAPE 0.2704 to 0.2752, bias -1.6% to +0.1%, gain over seasonal naive 0.0890 to 0.0939. Intervals refitted on the other four origins cover 79.6% to 82.6% on the dropped one.

Context for the headline WAPE (3.6). Row WAPE 0.2727 is the figure to read against seasonal naive's 0.3641 (clean rows, `outputs/review/val_segments.parquet`). Volume classes (ABC: series ranked by units in the 12 months to each origin; A holds the top 80% of units, B the next 15%, C the rest) and history length (months from the first known demand to the origin):

| Cut | Rows | Share of units | Final WAPE | Seasonal naive WAPE | Final bias |
|---|---|---|---|---|---|
| ABC class A | 156,353 | 76.9% | 0.2595 | 0.3429 | +0.2% |
| ABC class B | 67,516 | 16.0% | 0.2950 | 0.3972 | -2.5% |
| ABC class C | 46,844 | 7.1% | 0.3653 | 0.5194 | -6.2% |
| History under 24 months | 36,189 | 9.5% | 0.3413 | 0.4953 | -4.0% |
| History 24 to 47 months | 45,922 | 13.4% | 0.3021 | 0.4031 | -1.3% |
| History 48 months or more | 188,602 | 77.1% | 0.2591 | 0.3412 | -0.2% |

The final model beats seasonal naive in every class. Counting each series at each origin once (14,729 series-origin pairs), its 19-month absolute error is higher than seasonal naive's in 1,699 pairs, 11.5% (11.4% weighted by units); by origin that share runs from 9.6% (2024-04) to 15.9% (2025-03). Those pairs carry 14.8% of all absolute error, and their extra error over seasonal naive is 2.1% of all absolute error (`outputs/review/val_series_vs_snaive.parquet`). Active against dormant cannot be split: the backtest has no dormant series (lost accounts have no later rows), so lost accounts are judged by the 0-of-155 reactivation count in section 9 instead.

Interval width and calibration (3.7). Coverage alone can look good with a very wide range, so width is reported next to it, against a naive interval (seasonal naive times the 10% and 90% quantiles of actual / seasonal naive, fitted on the other four origins). Clean rows, all origins (`outputs/review/val_interval_width.parquet`):

| Interval | Median width (P90 - P10) / P50 | Width relative to actual units | Coverage | Pinball P10 | Pinball P90 |
|---|---|---|---|---|---|
| Final (calibrated, after the top-decile multiplier, D62) | 0.89 | 0.84 | 81.8% | 0.0514 | 0.0777 |
| Naive | 1.54 | 1.48 | 82.5% | 0.0622 | 0.1381 |

The final range is about 43% narrower than the naive one (0.84 against 1.48 relative to actual units) and has lower pinball loss at both ends, with coverage near the 80% target. (The mean relative width, 21.9, is distorted by rows with a tiny P50 and is not used.) Coverage by decile of the final P50 (`outputs/review/val_calibration.parquet`): deciles D3 to D9 cover 78.2% to 80.0%, and the top decile (D10, P50 from 94.0 to 731.2 units) covers 79.2% after the top-decile multiplier (D62), with 9.8% of actuals below P10 and 10.9% above P90. Before the multiplier it covered 75.5% on held-out origins (`outputs/interval_top_decile.parquet`). The multiplier was chosen leave-one-origin-out, which gives 78.4% on held-out origins; the 79.2% is in sample. The largest rows are still a little under target, so P90 for the biggest SKU-region-months is not a safe ceiling. The lowest decile (P50 near zero) covers 99.1%, too wide.

Pointer: all segment cuts for the final model (family, region, channel, powertrain, customer, horizon, intermittency, order cycle) and the width tables by segment are in `docs/generated/VALIDATION.md` sections 3.6 and 3.7.

## 6f. Overrides: one rule

We override the model only for structural breaks backed by a full year of evidence or a dated business event, and every override is shown as a scenario.

| Override | Evidence behind it | How it is shown as a scenario |
|---|---|---|
| EV hold (D46, D57; trigger changed by D64): not in force. It would apply only if 3, 6 and 12-month same-store EV growth were all below +10%; they are +21.7%, +10.8% and -3.7% | EV same-store demand fell 3.7% over the 12 months to October 2026 but rose over the last 6 and 3 months (`outputs/forecast_checks.json`, `outputs/ev_switch.json`); the rule never fired in a backtest | Base (no hold) / hold / decline (12-month rate) / recovery (6-month rate) / 3-month path: 290,657 / 280,666 / 263,436 / 296,156 / 320,921 EV units (`outputs/review/plan_ev_scenarios.parquet`) |
| Orion Driveline shutdown, July to August 2027 (EV-062) | A dated event in the events file; one analogue, the 2023 Nexon strike (0.22 of normal) | Five depths from no effect to no orders; base P50 is the geometric midpoint, 0.471 of normal (`outputs/review/plan_orion_whatif.parquet`) |
| Lost accounts (16 series): P50 = 0 | Six or more empty months after a history of orders; 0 of 155 backtest cases resumed (`outputs/review/plan_dormant.parquet`) | P90 is the earlier monthly level, an "account returns" case |
| EOL run-down: predecessor at 0.58 of normal between the successor's launch and the EOL date | Dated launch and EOL in the SKU master; the share is the mean over six past replacements | Range of the six past replacements, 0.35 to 0.90; no separate scenario table is stored for it yet |

EV is a scenario, not a fact: the forecast does not hold EV flat, because the 12-month fall is contradicted by 6-month growth of +10.8% and 3-month growth of +21.7%; the hold, decline, recovery and 3-month path are shown as scenarios beside the base. The forecast is not flat overall: November 2026 to January 2027 is 23.8% above the same months a year earlier (`outputs/review/plan_summary.json`, `forecast_yoy_nov_jan`; 7.8% before D89); the upswing-persists scenario adds only the gap above P50 and is not in P50 (D66); it adds 0 units now, because P50 already carries the macro level adjustment (12,153 units, all in months 1-3, before D89).

Forecast without the macro adjustment (`p50_base_no_macro`, D89): the published P50 includes the macro level adjustment (D89; Industrial_Util_Rate_Pct, 12-month change, lag 2, per-family coefficient blended 50/50 with the company one), so it is conditional on the macro path given in macro_indicators.csv. The same forecast without it is kept as a scenario and shown as a P50 change only with no intervals: -57,983 units over 19 months (the published total is 2.1% above it), largest monthly change -21,940 in 2027-01, the change turning positive from 2027-08 (`outputs/review/plan_summary.json`, `base_no_macro`; `outputs/review/plan_base_no_macro_by_month.parquet`). The stated risk of the adjustment is the origin-available result (confirmation row WAPE 0.2782 against 0.2780 for the baseline, bias +3.1%, the gate fails; `outputs/experiments/macro_level_origin_available/summary.json`); if the provided path is not the true driver, plan against this scenario (see D87 and D89 in `docs/DECISIONS.md`).

## 7. Intervals

- Row level: LightGBM quantile models at 0.10 and 0.90, rescaled by the same family anchor, then
  the lower and upper spreads multiplied by factors fitted on the clean backtest, separately for
  three order-pattern groups (monthly; every 2nd or 3rd month; other), aiming at 10% of
  actuals below P10 and 10% above P90 in each group. Calibrated coverage: 0.818 pooled (after the top-decile multiplier, D62);
  leave-one-origin-out 0.80-0.83 by origin; by family, region and horizon bucket 0.80-0.83 (from `outputs/backtest_predictions.parquet`). The
  bimonthly / quarterly group stays at about 0.86 (only 5% below P10) because off-slot zero months
  sit inside every interval (`outputs/interval_calibration.json`). Width against a naive interval, and
  the under-coverage of the largest rows (top decile 75.5% before, 79.2% in sample and 78.4% leave-one-origin-out after the top-decile multiplier, D62), are in section 6e. The multiplier (lower spread x1.05, upper spread x1.15 for rows with P50 at or above 94.0, the 90th percentile of backtest P50) is stored in `outputs/interval_calibration.json` (`top_decile`).
- Aggregates: summing row P10/P90 would be far too wide because row errors cancel. Aggregate
  intervals are P50_aggregate x exp(+-1.2816 sigma), with sigma^2 = window level variance + month
  noise. The level part is the robust spread of log(actual / forecast) of 19-month totals over
  every monthly origin since 2022-06 (`outputs/level_error_by_aggregate.parquet`), measured on the
  macro-adjusted level (cycle model times the macro multiplier fitted leak-free at each origin, D89); the month
  part comes from the backtest. The decomposed version covers 85-88% at every level (81-85% before D89;
  the remaining excess over 80% is reported, not tuned away; nominal 80%, realised 85-88% in the backtest, so the aggregate ranges are conservative)
  (leave-one-origin-out, `outputs/aggregate_interval_ratios.parquet`); using only the five backtest
  origins' ratio quantiles covered too little in an exploratory run. Aggregate P10 and P90 come from these
  aggregate interval ratios, not from sums of row quantiles; the row sums are stored separately as
  `row_p10_sum` and `row_p90_sum` in `outputs/forecast_hierarchy.parquet` (for the company total they are a floor and a
  ceiling in each of the 19 months, not a P10 and a P90: for 2026-11 the row sums are 104,303 and 232,035
  against an aggregate P10 of 159,086 and P90 of 175,604).
- New launches: P50 x empirical quantiles of actual / forecast of backtest cold starts; replacement
  successors use the quantiles of the six past replacements instead.
- Lost accounts: P50 0, P90 = the series' monthly level in the 12 months before it stopped (an
  explicit "account returns" scenario, not a calibrated quantile).
- Orion shutdown months: P10 at the full analogue effect, P90 unadjusted (see section 9).

## 8. Hierarchy and output rows

Forecasts are bottom-up: every aggregate (family, region, channel, customer, family x region,
total) is the sum of the integer row forecasts, so the hierarchy is coherent by construction.
`outputs/forecast_checks.json` records the result: `coherent` is true, and the maximum absolute
difference between each level's monthly sum and the total is 0.0 at total, family, region, channel,
customer and family x region, and 0.0 between the rows and the total (`tests/test_outputs.py` checks it).

Required output row against active demand series. The test file requires a row for every one of the 3,068 series in every
forecast month (58,219 rows), including series that cannot produce demand, such as a part after its end of life. The column
`series_status` in `outputs/forecast_full.parquet` says which rows are real demand forecasts:

| series_status | Rows | Series | Meaning |
|---|---|---|---|
| active | 57,588 | 3,042 | An ordinary demand forecast |
| new launch | 117 | 10 | A planned launch with no history of its own; forecast from the launch curve |
| EOL run-down | 54 | 18 | A predecessor between its successor's launch and its own EOL date; held at 0.58 of its normal level |
| EOL | 156 | 18 | After the end-of-life date: required row, forced to zero (rule 5) |
| lost account | 304 | 16 | No order for 6 months or more after a history of orders: required row, P50 zero, P90 = earlier level |
| pre-launch | 0 | 0 | Before a SKU's launch date; defined in the code, not present in this forecast window |

Active demand series are the rows with status active, new launch or EOL run-down (57,759 of 58,219 rows). The 460 EOL and
lost-account rows are required output rows with no active demand behind them; accuracy statements and the `p_order` timing
should be read on active rows. A series can carry more than one status over the 19 months, so the series counts do not add up to 3,068.

## 9. Lifecycle and events in the forecast window

- Rule 5: 156 test rows after EOL (PMP-003, PTC-005, THM-001) are zero; nothing before launch.
- EOL run-down: between a successor's launch and the predecessor's EOL, the predecessor is
  forecast at 0.58 of its normal level, the mean share over the six past replacements
  (range 0.35-0.90).
- Launches with no history (PMP-020, PTC-029, THM-012, 10 series): level = family x region median of
  the last-12-month mean of established series (age 24 months or more), shaped by the launch curve
  pooled over the 669 SKU-region series launched since 2019-06 (16% of the eventual level in the launch month,
  46% in month 2, 79% in month 6, 97% by month 10). All three are replacements, so their level is the
  geometric mean of that reference and the predecessor's average regional level: on the six past
  replacements (558 successor months, forecast with only pre-launch information) this gave WAPE
  0.522 / bias +12.0% against 0.558 / +21.3% for the reference alone and 0.555 / +5.9% for the
  predecessor level alone (`outputs/launch_replacement_backtest.parquet`). Predecessor plus
  successor volume is not conserved through a replacement (successor / predecessor 0.51-1.69 across the
  six pairs, `outputs/experiments/discovery_stats.parquet`), so no
  conservation constraint is imposed. All launches: backtest on 230 series that started after an
  origin, WAPE 0.648, bias -7.5%. The weakest part of the forecast; every launch is on the
  exception list.
- Orion Driveline North America shutdown (EV-062, Jul-Aug 2027): Orion's normal July dip looks like
  other North America customers' (exploratory check), so a shutdown is not already in its history. The only single-customer analogue is the Nexon Europe
  strike (0.22 of normal, with no rebound afterwards, 0.92 of normal). A planned retooling is a different event, so
  the P50 takes the geometric midpoint between no effect and the analogue (x0.47), P10 the full
  analogue effect and P90 no effect. This is a customer-side demand effect: the event is a planned retooling
  shutdown at the plants of Orion, the customer, so Orion's orders fall; it is not a supply constraint at Celeris.
  The depth is a what-if (`outputs/review/plan_orion_whatif.parquet`, section 6f). Recurring holidays (North America July, Europe August, Lunar
  New Year, Ramadan) are learned by the model from the calendar features.
- Price increases (+4.5% in 2027, +4.0% in 2028): no early-buying adjustment. `price_effects.py`
  measures December and January excess for every increase against placebo months: the six
  unannounced 2-5% increases are all inside the noise (pooled 2024-2026 December excess -1.3%,
  95% CI -4.8% to +2.3%); only the announced 9% increase of 2023 moved demand (+19.1% in December,
  -12.9% in January, both as percent change = exp(log excess) - 1, concentrated in distributors and aftermarket, a timing shift with no net
  gain). An uplift proportional to the increase is ruled out by the data.
- Lost accounts (16 series): P50 zero. Across 155 origin-series cases none resumed within 19
  months; a decayed or probability-weighted level would only have added error. P90 shows the
  "account returns" scenario. We call a series dormant when it has had no order for 6 or more months after a history of orders (`DORMANT_MONTHS = 6` in `anomalies.py`) and lost when it has been silent for 12 or more months, longer than any ordering cycle in the data (6 months); the model treats both the same. Of the 16, 11 are lost and 5 dormant. Zero of 155 backtest cases resumed, so the upper 95% bound on the chance of an account resuming is 1 - 0.05^(1/155) = 0.0191, about 2% (`outputs/review/plan_dormant.parquet`, column `reactivation_prob_upper95`). The P90 sums to 19,361 units; it is the value at stake if an account returns, not a probability-weighted quantity.

## 10. Known limitations

- The backtest scores against reconstructed unconstrained demand where needed; the clean subset
  removes every reconstructed target month and gives the same ranking and numbers within 0.0004.
- There is no untouched holdout: all five origins were visible during development (section 6e). The
  evidence for each choice is retrospective, and the level-method choice is mixed on the late origins.
- On the two late origins the final model's bias is +0.6% (-1.8% at 2024-10, +3.0% at 2025-03,
  `outputs/scorecard.parquet`), against -0.7% over all five (before D89: +3.2%, +1.1%, +5.3% and -0.2%).
- The macro level adjustment (D89) was chosen on 196 searched variants and two effectively adjusted selection origins; most of its confirmation gain is at 2024-10, and part of it may be correcting the late-origin positive bias rather than a causal macro effect (D87, D89). The forecast sanity rule for year-on-year monthly totals was changed from +-25% to the historical range at each month's reference lag (12-month references 0.419-2.920, 24-month 0.851-2.423) because the macro multiplier failed the fixed bound; the 12-month range is dominated by the 2020-21 COVID swing (+192.0%), so the check is weak, and the forecast peaks at +26.2% in 2027-03, driven by the macro path, against a largest change since 2023 of +20.7% in 2024-10 (D89; `outputs/forecast_sanity.json`, `outputs/experiments/macro_level/history_yoy.parquet`).
- The 80% ranges of the largest rows were too narrow (top P50 decile covered 75.5%); after the top-decile multiplier (D62) it covers 79.2% in sample and 78.4% leave-one-origin-out, still a little under 80%.
- The stockout estimator and anomaly rules were designed once on all history (section 3).
- Five origins give a good view of row-level error but a thin one of level error; the level part of
  the aggregate intervals therefore uses the 52 monthly origins since 2022-06 instead.
- EV level: a regime change (growth to plateau) the model does not anticipate; documented, flagged.
- New-launch levels are uncertain and replacement volumes are not conserved in history.
- One historical analogue for a customer shutdown; the adjustment is deliberately modest.
- The resume probability of the 16 lost accounts cannot be estimated from history (0 of 16).
