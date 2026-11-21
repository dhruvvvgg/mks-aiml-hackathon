# Methods

How the pipeline turns seven raw files into `submission.csv`, and why each modelling choice was
made. Full result tables are generated into `docs/generated/BACKTEST.md`; numbers quoted here
come from those tables and from `outputs/*.json`. Decisions are logged in `docs/DECISIONS.md`.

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
| forecast | `forecast.py` | `outputs/forecast_full.parquet`, hierarchy, `submission.csv` |
| sanity | `sanity.py` | `outputs/forecast_sanity.json` |
| insights | `insights.py` | `outputs/insights.json`, `outputs/exception_list.parquet` |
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
setting's result (0.0827) is stored.

The training target `demand_train` additionally caps one-off orders at 1.5x the median of the
previous 12 months' orders. A candidate is an order more than 4x that median and 20 units above
it; it is a one-off only if the next order is back below 2.5x the median, otherwise it is a level
shift (new region ramp, launch growth, longer order cycle) and is kept. This gives 451 one-offs
and 114 level shifts. The decision is known only in the month of that next order, so features at
an origin and training labels for an origin use a cap only if the confirming order is at or
before that origin. With these causal rules nothing a model sees was informed by later data; the
leakage test scrambles all future values and all not-yet-known cap times and checks that every
feature is unchanged.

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
forecast and same month two years back. The regional calendar index is top five at 2024-10 but
not at 2025-03.

## 6. Models compared

All on the same rows: rolling origins 2023-04, 2023-10, 2024-04, 2024-10 (the task's own
calendar: October origin, November to May of the year after next) and 2025-03, 19 months each,
278,337 series-months of series known at the origin, scored against unconstrained demand.
Headline numbers use the **clean subset** (97.3% of rows): target months whose units were read
straight from the raw file and needed no reconstruction. All-month numbers are in
docs/generated/BACKTEST.md; they differ by at most 0.0004 WAPE and the ranking is the same.

| Model (clean subset) | Row WAPE | Bias | Month-total WAPE | Family x region x month WAPE | SKU 19-month total WAPE |
|---|---|---|---|---|---|
| seasonal naive on recorded shipments | 0.373 | -4.0% | 0.079 | 0.108 | 0.167 |
| 12-month moving average | 0.500 | -4.1% | 0.082 | 0.137 | 0.159 |
| seasonal naive | 0.364 | -4.3% | 0.078 | 0.106 | 0.162 |
| Croston / SBA / TSB | 0.501-0.503 | -5.5% to -10.2% | 0.086-0.115 | 0.143-0.163 | 0.172-0.178 |
| order-cycle model | 0.334 | -0.2% | 0.058 | 0.113 | 0.167 |
| LightGBM L1 + tweedie (raw) | 0.288 | -1.3% | 0.083 | 0.104 | 0.152 |
| **final: LightGBM shape x family cycle level** | **0.282** | **-0.2%** | **0.053** | **0.087** | **0.138** |

The ablation (`docs/generated/ABLATION.md`) adds one piece at a time on the clean subset: seasonal
naive on shipments 0.373 -> stockout correction 0.364 -> order-cycle model 0.334 -> global ML model
without event features 0.290 -> with event features 0.288 -> hybrid rescaling 0.282 (month-total
WAPE 0.087 -> 0.054) -> generative model, equal-weight ensemble 0.276 -> lifecycle rules 0.276 (no
measurable change: the backtest windows contain almost no lost-account or run-down rows) ->
interval calibration (coverage 0.814 -> 0.809).

What the measures reward:

- Row WAPE: getting each SKU-region-month right, the planner's view. Optimised by a median-like
  forecast, so it tolerates under-forecasting skewed rows.
- Bias: systematic over- or under-supply over the whole business.
- Month-total and family x region WAPE: what a manager and a production planner see; timing errors
  between series cancel.
- SKU 19-month total WAPE: the procurement view (how much of each part to buy over the window).
- MASE (in the generated tables): every series counts equally, so sparse series are not drowned
  out by big ones. Final model 0.695 against 0.908 for seasonal naive.
- Zero hit rate: share of true zero months forecast as zero. Seasonal naive copies zeros
  (0.968) but misses volume; the final model gets 0.923.

Why the final model is a hybrid. The global model is best per row but learned a level drift from
its training years: its bias moves from -11.8% (2023-10 origin) to +8.8% (2024-10), and the drift is
the same in every region, channel and customer. The order-cycle model's flat level is almost
unbiased. Rescaling the global model so each family's 19-month total equals the cycle model's
keeps the row accuracy and removes the drift. Anchoring per series, per family x region x
horizon, per family x region or in total was compared in an exploratory run that was not stored;
per family was kept.

Why no macro level. A separate test (`outputs/level_model_test.parquet`) fitted level models on
earlier origins and scored 19-month family totals out of sample (210 family-windows): flat
level 0.064 WAPE, PMI path 0.175, PMI + orders 0.158, auto production 0.116, all five indicators
0.377, momentum 0.145, macro as of the origin 0.149. The macro relationships are real in
sample (section 7) but do not transfer to 19-month level forecasts with this history.

Other level and combination work in sprint 2 (all rejected on the clean backtest, details in
docs/DECISIONS.md D35, D37, D41): 12- and 24-month means, damped trends and equal-weight
combinations of level estimates (helped 2022 origins, hurt every origin from 2023-06);
levels by region, powertrain or total; learned blends per segment and WLS reconciliation (both rerun in
sprint 4 with the final base models: `outputs/experiments/segment_ensembles.parquet`,
`outputs/experiments/reconciliation.parquet`, `docs/generated/EXPERIMENTS.md`); monthly instead of
every-second-month training origins and sprint 1 hyperparameter variants (exploratory, not stored).

Where the final model is weak (generated tables, clean subset):

- Middle East & Africa: row WAPE 0.365 against 0.25-0.31 elsewhere; short history and lower
  volumes per row.
- EV SKUs: WAPE 0.372 and pooled bias +9.4%. By origin the EV bias runs -14.6%, -9.2%, +0.2%,
  +22.6%, +41.2%: the shape model learned EV growth from the 2021-23 ramp and kept it after EV
  demand plateaued in 2024-25. Rescaling per family x powertrain, partial pooling and an
  EV-adoption-index level were tested and none held up leave-one-origin-out (D34); EV parts are on
  the exception list.
- Erratic and lumpy series: WAPE 0.37-0.38 (still well below seasonal naive).
- Series with no clear ordering pattern (cycle k = 0): WAPE 0.86, 0.3% of volume.
- Short horizons: at h = 1-4 the raw global model is slightly better than the anchored one
  because the anchor works on the 19-month total; from h = 5 on the hybrid is better.
- At two origins the raw global model beat the hybrid on rows: 2023-04 (0.283 vs 0.286) and
  2024-04 (0.267 vs 0.269).
- Level: the final model inherits the cycle model's level error, -4.2% to +5.3% by origin.

## 6b. Sprint 3: the final model is an ensemble

The final forecast is the equal-weight average of two different models, each rescaled so its
19-month family totals equal the cycle model's flat level:

1. the LightGBM hybrid above (global shape model, sections 5-6);
2. a customer-level generative model (`generative.py`) that encodes the rules found in the data
   (docs/DISCOVERY.md section 10): the current order pattern and slots, a habitual closure month per
   series with next-month catch-up, order size proportional to the months an order covers, a level
   from a 24-month window of normalised orders, one seasonal shape per region, a damped powertrain
   trend and multiplicative noise; simulated paths per series (`n_draws` in `generative.py`), mean used for P50. Its free
   parameters were chosen on the three early origins only.

Lifecycle and lost-account rules apply on top; P10 / P90 are the average of the two models' quantiles,
calibrated per order-pattern group. Scorecard (docs/generated/SCORECARD.md), clean subset:

| | LightGBM hybrid (sprint 2) | generative | ensemble (final) |
|---|---|---|---|
| row WAPE | 0.282 | 0.280 | 0.276 |
| bias | -0.2% | -0.2% | -0.2% |
| SKU 19-month WAPE | 0.138 | 0.133 | 0.130 |
| monthly company-total WAPE | 0.054 | 0.055 | 0.054 |
| per-origin WAPE spread | 0.024 | 0.018 | 0.016 |
| late-window WAPE (2024-10, 2025-03) | 0.287 | 0.278 | 0.278 |
| order-timing balanced accuracy | 0.961 | 0.920 | 0.912 |

The ensemble is better at all five origins. Alternatives tested and rejected in sprint 3 (two-part
model, temporal aggregation, TSB / IMAPA, segment-weighted ensembles, extra features, reconciliation,
level models) are in docs/DECISIONS.md D43-D52.

EV regime switch (D46): when EV same-store growth over the 12 months before the origin is below +10%,
EV parts are rescaled per family to their flat cycle level; ICE and Universal parts are left as
they are, so family totals fall by the EV reduction (D57). It never fires in the backtest (EV grew
63% or more before every origin) and fires at the forecast origin (-3.7% over 12 months; it would
not fire on a 3-month window, +21.7%, and only at a +20% threshold on a 6-month window, +10.8%).
An earlier version also rescaled ICE and Universal parts to their flat level, which kept every
family total fixed and only moved units from EV to ICE and Universal parts; on the backtest that
rescaling made ICE and Universal parts worse at every origin (WAPE 0.2691 -> 0.2733,
`outputs/ev_switch_family_test.parquet`), so it was dropped.

## 6c. Why P50 shows small values in months without an order

P50 is an expected value: the average of two models, each of which is itself close to an average
over possible futures. When one model expects an order in a month and the other expects a habitual
closure (or an order a month later), the average puts a small amount in that month. Over a series'
19 months the totals are right; month by month the value is spread. That is why the blended P50
scores worse on order timing (balanced accuracy 0.912) than either model's own timing.

Planners who schedule by month should read `expected_order_month` and `p_order` in
`forecast_full`: the generative model's probability that an order falls in the month, which has the
best timing score on the backtest (0.990, `outputs/order_timing.parquet`). Moving P50 onto those
months while keeping each series' total was tested and rejected: timing improves but row WAPE and
the late windows get worse (D55).

## 7. Intervals

- Row level: LightGBM quantile models at 0.10 and 0.90, rescaled by the same family anchor, then
  the lower and upper spreads multiplied by factors fitted on the clean backtest, separately for
  three order-pattern groups (monthly; every 2nd or 3rd month; other), aiming at 10% of
  actuals below P10 and 10% above P90 in each group. Calibrated coverage: 0.809 pooled;
  leave-one-origin-out 0.80-0.82 by origin; by family, region and horizon bucket 0.79-0.83 (from `outputs/backtest_predictions.parquet`). The
  bimonthly / quarterly group stays at about 0.84 (only 6% below P10) because off-slot zero months
  sit inside every interval (`outputs/interval_calibration.json`).
- Aggregates: summing row P10/P90 would be far too wide because row errors cancel. Aggregate
  intervals are P50_aggregate x exp(+-1.2816 sigma), with sigma^2 = window level variance + month
  noise. The level part is the robust spread of log(actual / forecast) of 19-month totals over
  every monthly origin since 2022-06 (`outputs/level_error_by_aggregate.parquet`); the month part
  comes from the backtest. The decomposed version covers 81-85% at every level
  (leave-one-origin-out, `outputs/aggregate_interval_ratios.parquet`); using only the five backtest
  origins' ratio quantiles covered too little in an exploratory run.
- New launches: P50 x empirical quantiles of actual / forecast of backtest cold starts; replacement
  successors use the quantiles of the six past replacements instead.
- Lost accounts: P50 0, P90 = the series' monthly level in the 12 months before it stopped (an
  explicit "account returns" scenario, not a calibrated quantile).
- Orion shutdown months: P10 at the full analogue effect, P90 unadjusted (see section 9).

## 8. Hierarchy

Forecasts are bottom-up: every aggregate (family, region, channel, customer, family x region,
total) is the sum of the integer row forecasts, so the hierarchy is coherent by construction.
`outputs/forecast_checks.json` records the maximum difference between each level's monthly sum
and the total (0) and between the rows and the total (0).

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
  analogue effect and P90 no effect. Recurring holidays (North America July, Europe August, Lunar
  New Year, Ramadan) are learned by the model from the calendar features.
- Price increases (+4.5% in 2027, +4.0% in 2028): no early-buying adjustment. `price_effects.py`
  measures December and January excess for every increase against placebo months: the six
  unannounced 2-5% increases are all inside the noise (pooled 2024-2026 December excess -1.3%,
  95% CI -4.8% to +2.3%); only the announced 9% increase of 2023 moved demand (+19.1% in December,
  -12.9% in January, both as percent change = exp(log excess) - 1, concentrated in distributors and aftermarket, a timing shift with no net
  gain). An uplift proportional to the increase is ruled out by the data.
- Lost accounts (16 series): P50 zero. Across 155 origin-series cases none resumed within 19
  months; a decayed or probability-weighted level would only have added error. P90 shows the
  "account returns" scenario.

## 10. Known limitations

- The backtest scores against reconstructed unconstrained demand where needed; the clean subset
  removes every reconstructed target month and gives the same ranking and numbers within 0.0004.
- Five origins give a good view of row-level error but a thin one of level error; the level part of
  the aggregate intervals therefore uses the 52 monthly origins since 2022-06 instead.
- EV level: a regime change (growth to plateau) the model does not anticipate; documented, flagged.
- New-launch levels are uncertain and replacement volumes are not conserved in history.
- One historical analogue for a customer shutdown; the adjustment is deliberately modest.
- The resume probability of the 16 lost accounts cannot be estimated from history (0 of 16).
