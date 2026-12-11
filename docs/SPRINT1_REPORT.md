# Sprint 1 report: data and modelling backbone

Superseded note (D89): the figures in this report are the model and forecast at the end of sprint 1. The current final model (macro level adjustment, adopted in D89) has row WAPE 0.2727, bias -0.68%, company-total monthly WAPE 3.65% and a 19-month submission total of 2,822,368 units (`outputs/scorecard.parquet`, `submission.csv`); see `docs/SPRINT4_REPORT.md` and `docs/PROGRESS.md`.

Scope: milestones 1-8 (setup, discovery, cleaning, anomalies and unconstrained demand, drivers,
backtest harness, models, intervals / hierarchy / lifecycle, submission). No dashboard work.
Every number below is read from pipeline outputs (`outputs/*.json`, `outputs/*.parquet`,
`docs/generated/BACKTEST.md`).

Note: figures are restated from the current stored outputs where the same quantity exists; numbers
from runs that were not stored have been removed.

## 1. What was built

`make all` runs the whole chain from the raw CSVs to `submission.csv` and the tests in one run;
a fresh clone reproduces it exactly (every backtest prediction and every
non-launch forecast row identical between two independent runs).

| Stage | Output | Highlights |
|---|---|---|
| Cleaning (`clean.py`) | `data/clean/sales_clean.parquet` (244,578 rows, one per Date-SKU-Region), `outputs/data_quality_report.json`, `outputs/audit_log.parquet`, `docs/DATA_QUALITY.md` | 30+ rules, every changed cell audited; numeric error mechanisms repaired, not deleted; India 2021 units x0.1 (385 rows, rule T13) found by cross-checking the stockout file |
| Anomalies (`anomalies.py`, `cycles.py`) | `outputs/anomaly_register.parquet` (23,035 rows, 33 types), `order_cycles`, `dormant_series`, `event_effects`, `data/clean/demand_panel.parquet` | unconstrained demand with a validated stockout correction; ordering cycles and changes; 16 lost accounts; measured effect of every calendar event |
| Drivers (`drivers.py`, `level_test.py`) | `leadlag_long`, `leadlag_table`, `ev_shift`, `price_pullforward`, `level_model_test` | lead-lag by family with sub-period stability; EV shift; pull-forward only for the announced 9% rise; macro does not help the 19-month level out of sample |
| Backtest (`backtest.py`, `features.py`, `ml.py`, `hybrid.py`) | `backtest_predictions`, `backtest_metrics`, `backtest_segments`, `backtest_aggregate_scores`, `interval_calibration.json`, `docs/generated/BACKTEST.md` | 5 rolling origins x 19 months, baselines and models, segments, intervals, cold starts |
| Forecast (`forecast.py`, `lifecycle.py`, `sanity.py`, `insights.py`) | `submission.csv`, `outputs/forecast_full.parquet`, `forecast_hierarchy`, `forecast_checks.json`, `forecast_sanity.json`, `insights.json`, `exception_list.parquet` | P10/P50/P90 per row, coherent hierarchy with aggregate ranges, lifecycle and event handling, 18/18 sanity checks |
| Tests (`tests/`) | test suite | every cleaning rule, normalisers, cycles, a leakage test, submission format, lifecycle rules, hierarchy coherence, loader smoke test |
| Docs | DECISIONS, DISCOVERY, DATA_QUALITY, METHODS, INSIGHTS (draft), SCHEMAS, PROGRESS | |

## 2. Backtest results against baselines

Five origins (2023-04, 2023-10, 2024-04, 2024-10 which mimics the task's October origin, 2025-03),
19 months each, 278,337 series-months, scored on unconstrained demand. The table is recomputed
with the current pipeline from `outputs/backtest_metrics.parquet` (all target months); "final hybrid"
is the sprint 2 LightGBM hybrid (`hybrid_lgb`).

| Model | Row WAPE | Bias | Month-total WAPE | Family x region x month WAPE | SKU 19-month total WAPE | MASE |
|---|---|---|---|---|---|---|
| 12-month moving average | 0.500 | -4.0% | 0.081 | 0.136 | 0.158 | 0.895 |
| seasonal naive | 0.364 | -4.3% | 0.078 | 0.106 | 0.162 | 0.908 |
| Croston | 0.503 | -5.5% | 0.086 | 0.143 | 0.170 | 0.918 |
| SBA | 0.503 | -10.2% | 0.115 | 0.162 | 0.177 | 0.926 |
| TSB | 0.501 | -5.5% | 0.086 | 0.143 | 0.171 | 0.908 |
| order-cycle model | 0.334 | -0.2% | 0.059 | 0.113 | 0.167 | 0.830 |
| LightGBM L1 + tweedie (raw) | 0.288 | -1.7% | 0.084 | 0.105 | 0.151 | 0.711 |
| **final hybrid** | **0.282** | **-0.2%** | **0.055** | **0.087** | **0.138** | **0.695** |

- Against seasonal naive (the best simple baseline) the final model is 8.2 WAPE points better per
  row and better in every family, region, channel, customer, powertrain, intermittency class,
  cycle type and horizon in the segment tables.
- Intervals: calibrated row P10-P90 coverage 0.818 in the current pipeline (after the top-decile multiplier, D62) (leave-one-origin-out 0.80-0.82
  by origin). Aggregate intervals cover 0.81-0.85 leave-one-origin-out at every level.
- Hierarchy: bottom-up, coherent by construction; checked to zero difference at every level.

### Where the models are weak

- **Level.** The final model's level is the order-cycle model's flat level; by origin its bias was
  +0.5%, -3.8%, -4.2%, +1.1% and +5.3%. Nothing tried predicted the level better (macro path,
  momentum: all worse out of sample).
- **Raw global model drift.** Without anchoring, LightGBM's bias swung from -12.2% to +8.4% by
  origin; this is why the hybrid exists. At short horizons (1-4 months) the raw model is slightly
  better than the anchored one (h = 1-3: 0.261 vs 0.266).
- **Two origins where the hybrid loses on rows**: 2023-04 (raw LightGBM 0.282 vs hybrid 0.286) and
  2024-04 (0.268 vs 0.270).
- **Middle East & Africa** (WAPE 0.365), **Latin America** (0.308), **EV SKUs** (0.373, bias +9.3%).
- **Lumpy and erratic series** (0.378 and 0.381) and series with no ordering pattern (0.85, 0.3% of volume; `outputs/backtest_segments.parquet`, hybrid_lgb, cycle k = 0).
- **New launches**: 230 cold-start series, WAPE 0.648, bias -7.5%. The P10 of a launch row is 0
  because many early months have no order.
- **One-off orders** (about 5x normal; 451 flagged in the current pipeline, median 5.28x the trailing
  median order) are not forecast; they appear in actuals as
  under-forecasts.

## 3. Main decisions (full list with evidence in docs/DECISIONS.md)

1. **Unconstrained target with a validated stockout correction** (D12). Unlisted shortage months
   are estimated from shipped units, the month fill rate and a shrunk series factor; on hidden listed
   months this recovers requested units with row WAPE 0.083 vs 0.338 uncorrected.
2. **Explicit order-timing model** (D14). Customers order on fixed period-and-slot patterns; the
   cycle model alone beats seasonal naive and every moving-average / Croston method, and its slot
   flag is the single most important feature of the global model.
3. **Hybrid: global model shape, cycle-model family level** (D18). Keeps the global model's row
   accuracy and removes its learned level drift.
4. **No macro in the forecast level** (D19). Macro relationships are strong in sample but did not
   hold out of sample: only 4 of 56 lead-lag pairs are stable. The comparison behind this
   (`outputs/level_model_test.parquet`): WAPE (sum of absolute errors divided by sum of actuals) of
   19-month family totals over 210 family-windows, against the flat order-cycle level (WAPE 0.064).
   The four macro-path variants and the "macro as of the origin" variant have a WAPE 1.82x to 5.91x
   the flat level (PMI 2.74x, PMI + orders 2.47x, auto production 1.82x, all five indicators 5.91x,
   macro as of the origin 2.33x). The earlier wording "2-6x" overstated the low end (1.82x).
   Only the 19-month horizon was tested, so nothing here says how macro behaves at other horizons.
   Superseded by D89 (2026-11-29): the published P50 is conditional on the macro path in macro_indicators.csv.
5. **Repair, never delete; never guess** (D03-D11). Each error mechanism has an exact signature;
   ambiguous labels go to an unresolved bucket (14 rows).

Others worth knowing: lost accounts forced to zero (D15, D25), launch level from established
series (D26), Orion shutdown from the Nexon analogue (D21), decomposed aggregate intervals (D24).

## 4. The forecast

- 2.82M units over Nov 2026-May 2028 (rounded point forecasts: 2026: 316,295; 2027: 1,822,148; 2028 Jan-May: 683,925;
  `outputs/insights.json` forecast_by_year; 2.76M before D89), about $2.53B at 2026 list prices plus +4.5% (2027) and +4.0% (2028).
- 6.0% above the same 19 calendar months one year earlier (`outputs/forecast_sanity.json`); EV +10.6%,
  ICE +0.6% (`outputs/insights.json`; current pipeline; 3.8%, +8.3% and -1.8% before D89). The forecast carries EV parts at the model level; the EV hold
  of sprint 3 no longer applies (D64, see section 1 of the sprint 4 report).
- Rule 5: 156 rows after EOL are zero; launches are zero before their launch month.
- North America July 2027 and Europe August 2027 dips present (0.56 and 0.42 of the April-May / October-November level, `outputs/forecast_sanity.json`; 0.57 and 0.44 before D89); the Orion shutdown is
  applied on top.
- 442 series on the planner exception list (`outputs/exception_list.parquet`; 440 before D89).

## 5. Open risks

- **Level risk**: a 5% level error on 2.82M units is about 141k units (138k on 2.76M before D89); the anchor's backtest level
  error ranged from -4.2% to +5.3%.
- **Lost accounts**: 16 series set to zero on the evidence that none ever resumed; if some are only
  paused, the forecast misses about 1,019 units a month.
- **New launches and the EV transition**: the least certain part of the portfolio; successors replace
  ICE parts with EV parts and replacement volumes were never conserved in history (successor / predecessor 0.51-1.69x).
- **Orion shutdown** is based on one analogue (a strike, not a planned retooling); a planned shutdown
  could come with a pre-build the forecast does not include.
- **Price increases**: no early buying is assumed for +4.5% / +4.0%; if a large increase is announced
  early, history suggests about +19% in December and -13% in January.
- **Minor leakage in target reconstruction** (full-history one-off caps and hole imputation) makes backtest scores very slightly optimistic.
- **Customer master**: test.csv carries one customer per series; customer switches inside the window
  (23 happened in history) are not anticipated.

## 6. What the dashboard sprint needs to know

- Read only `data/clean/` and `outputs/`; column definitions are in `docs/SCHEMAS.md`. All months are
  `YYYY-MM` strings. Regenerate everything with `make pipeline` or individual
  stages; the generated data is committed so the dashboard can start without running it.
- History views: `data/clean/demand_panel.parquet` (one row per series-month inside each series' life,
  with `Units_Sold` shipped, `demand` unconstrained, `demand_flag`, `month_status`, `cycle_k`,
  `spike`, `imputed`). Use `demand` for "what customers wanted" and `Units_Sold` for "what shipped".
- Forecast views: `outputs/forecast_full.parquet` (P10/P50/P90, `point_forecast` = submitted integer,
  flags, `price_assumed`, `revenue_p50_usd`) and `outputs/forecast_hierarchy.parquet` for aggregates
  with proper aggregate P10/P90. Do not sum row P10/P90 for aggregates (kept as `row_p10_sum` only for
  reference).
- Data health: `outputs/data_quality_report.json` (issues with rows affected, before/after) and
  `outputs/audit_log.parquet`.
- Anomaly monitor: `outputs/anomaly_register.parquet` (Date, SKU_ID, Region may be null for series-,
  SKU- or event-level entries; `scope` says which).
- Forecast & accuracy: `outputs/backtest_segments.parquet` (WAPE and bias by family, region, channel,
  customer, horizon, intermittency, cycle type, for every model), `outputs/backtest_metrics.parquet`,
  `outputs/backtest_aggregate_scores.parquet`; row-level `outputs/backtest_predictions.parquet` for
  forecast-vs-actual drill-downs.
- Optional views already have inputs: macro lead-lag heatmap (`leadlag_long.parquet`, periods full /
  first_half / second_half / ex_covid), stockouts and lost sales (`demand_panel` + `stockouts_clean` +
  `unconstrained_validation.json`), lifecycle (`forecast_full` flags + `lifecycle_params.json`),
  exception list (`exception_list.parquet`), event effects (`event_effects.parquet`), EV shift
  (`ev_shift.parquet`), price pull-forward (`price_pullforward.parquet`).
- What-if (e.g. PMI -3): there is no validated elasticity for the 19-month level (see
  `level_model_test.parquet`); the honest options are the in-sample lead-lag slopes with a clear
  "explanatory, failed out-of-sample test" label, or showing the aggregate P10/P90 band as the
  planning range.
- Insight text for the views should be computed from `outputs/insights.json`.
