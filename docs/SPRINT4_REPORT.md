# Sprint 4 report: closing the gaps from the sprint 3 review

Scope: five gaps from an outside review of sprint 3, then a dashboard-ready backend. No dashboard,
app or chart work. The final P50 model's backtest is unchanged by this sprint: row WAPE 0.2758, bias -0.2%; the
forecast at the end of the sprint was 2,764,379 units as rounded point forecasts (`outputs/forecast_checks.json`; P50 sum
2,764,311, against 2,764,282 under the earlier mix-shift design and 2,754,542 with the EV hold applied;
`outputs/ev_switch.json`). These figures are the stored values after D86 (the `announced_next` leak fix,
`docs/leak_fix_d86.json`); before D86 they were row WAPE 0.2757, 2,764,167 units, P50 sum 2,764,198,
2,764,171 and 2,754,945. The forecast no longer holds EV (D64, which supersedes the hold described
in section 1). Superseded by D87-D90 (macro level adjustment, now the final model): the current stored values are row WAPE 0.2727, bias -0.68%, company-total monthly WAPE 3.65%, P10-P90 coverage 81.8% (`outputs/scorecard.parquet`, 'sprint 3 final (ensemble)') and 2,822,368 units (`outputs/forecast_checks.json`); the figures in this report are as of D86. Decisions are D53-D56 in `docs/DECISIONS.md`; every number below comes from the
outputs named next to it.

## 1. EV switch: the judgement and its cost (D54)

As built in this sprint, the switch held EV parts at the flat cycle level when 12-month EV same-store
growth was below +10%. Superseded by D64: the hold now fires only when 3, 6 and 12-month growth are all
below +10%, which they are not at the forecast origin, so the forecast does not hold EV and the hold is a
scenario. No backtest origin had a plateau, so the rule cannot be validated by a backtest; this sprint
showed its cost and fragility instead (`outputs/ev_switch.json`, `outputs/ev_switch_thresholds.parquet`,
`outputs/ev_switch_sensitivity.parquet`, section "EV plateau switch" in
`docs/generated/SCORECARD.md`).

| | Hold (scenario) | No hold (the forecast) |
|---|---|---|
| EV units, 19 months | 275,009 | 284,750 |
| Change against the same 19 months a year earlier | +4.6% | +8.3% |

- The switch-off series is stored as `p50_ev_switch_off` in `forecast_full` and
  `hybrid_ev_switch_off` in `backtest_predictions`.
- Threshold: at the forecast origin the 12-month growth is -3.7%, so a 12-month-only rule would fire at
  +5%, +10% and +20%. Threshold choice does not flip that decision.
- Window: it does flip. Growth over the last 6 months against a year earlier is +10.8% (fires only
  at +20%); over the last 3 months +21.7% (never fires). This sprint kept the 12-month window because it
  compares whole seasonal years, but the latest months point the other way; D64 resolved this by
  requiring all three windows to agree, which they do not.
- Before every backtest origin growth was +41% or more on any window, so the switch never fired.
- What a planner should watch: monthly EV same-store growth against a year earlier. The hold would
  apply only if the 3, 6 and 12-month rates all fell below +10%.
- Correction: sprint 3 quoted an earlier figure for the switch-off case. It had no stored source and
  could not be reproduced; that figure is withdrawn and the stored value is +8.3% (+8.1% before D86).

## 2. Order timing in the blended P50 (D55)

| Timing source (clean backtest) | Balanced order-timing accuracy |
|---|---|
| Generative model order probability >= 0.5 | 0.990 |
| Seasonal naive | 0.983 |
| LightGBM hybrid | 0.963 |
| Blended P50 (final) | 0.913 |

- `forecast_full` gained `p_order` (the generative model's probability that an order falls in the
  month) and `expected_order_month` (p_order >= 0.5). Launches, which have no fitted cycle, follow
  the launch curve's monthly orders.
- Cheap fix tested: the blend moved onto the generative model's order months, each series' total
  kept. Timing rose to 0.986 but row WAPE went from 0.2758 to 0.2787, late-window WAPE from 0.2780
  to 0.2816 and customer monthly WAPE from 0.0629 to 0.0632. Rejected; P50 stays the blend.
- `docs/METHODS.md` section 6c explains why an expected-value P50 shows small values in months
  without an order.

## 3. Quantiles for procurement (D56)

Each source was calibrated leave-one-origin-out per group, so none is scored on an origin it was
fitted on (`outputs/quantile_choice.parquet`, all origins):

| Source | Pinball P10 | Pinball P90 | Coverage | P90 cost at 2x / 4x / 9x |
|---|---|---|---|---|
| (a) blended quantiles | 0.0518 | 0.0788 | 0.811 | 0.530 / 0.604 / 0.788 |
| (b) sprint 2 LightGBM hybrid quantiles | 0.0534 | 0.0813 | 0.808 | 0.539 / 0.617 / 0.813 |
| (c) blend recalibrated by cycle group x horizon | 0.0520 | 0.0794 | 0.809 | 0.532 / 0.607 / 0.794 |

- This table scores the sources before the top-decile multiplier (D62). The final model after D62 has pinball P10 0.0518, P90 0.0782, coverage 0.818 and P90 cost 0.540 / 0.609 / 0.782 at 2x / 4x / 9x (`outputs/scorecard.parquet`).
- The blended quantiles stay the procurement source; P10 <= P50 <= P90 and aggregate ranges still
  come from `forecast_hierarchy`.
- Correction: sprint 3 reported that P90 planning got costlier at 9x. The sprint 2 column had been
  scored with the blend's quantiles. Scored with its own, sprint 2 is worse on pinball and cost at every ratio. The
  scorecard now uses `p10_lgb` / `p90_lgb` for that row, and the sprint 3 report is corrected.

## 4. Every quoted number traceable

- `outputs/experiments/` holds one tidy table per experiment (experiment, approach, variant,
  origin, metric, value, source): two-part model, temporal aggregation and intermittent classics,
  segment ensembles, reconciliation, level models, EV variants, feature additions, generative
  variants and grid, launch leave-one-pair-out, and the discovery statistics.
- The scripts are in `experiments/`; `make experiments` reruns them all (a long run, not part
  of `make all`). Every row was rerun in this sprint. The feature retrains reproduce the stored
  sprint 3 forecasts exactly.
- `docs/generated/EXPERIMENTS.md` is generated from those tables by the report stage.
- Every figure that earlier reports quoted without a stored source was rerun and compared with its
  table (see `docs/generated/EXPERIMENTS.md`). Most reproduced. The ones that did not were corrected
  in the docs:
  - the EV switch-off change (the earlier unsourced figure is withdrawn; the stored value is +8.3%,
    section 1);
  - distributors and aftermarket before the 2023 increase: the earlier approximate figure is
    replaced by +42% and +44%;
  - level models (D43): "every growth term was worse on test" holds only at family x region;
  - temporal aggregation (D49): the aggregation level changes WAPE by 0.006 (SES) to 0.013 (mean).
- The launch leave-one-pair-out selection rule was not stored in sprint 3. It is reconstructed
  (pick the level choice with the lowest WAPE on the other five pairs) and gives the quoted 0.522,
  +12% and six of six folds.

## 5. One source for the price-rise effect (D53)

- Why the two values differed: `drivers.py` reported a plain ratio over all non-electrical series
  with its own reference months and "typical" level; `price_effects.py` reported a log excess on
  matched series with a placebo test (Dec +17.5, Jan -13.8 log points). Same data; different
  series, baselines and definitions, and different units (a plain ratio against log points).
- Decision: the `price_effects.py` estimate is the only one, and it is reported as a percent
  change. December 2022 +19.1% (placebo p 0.027), January 2023 -12.9%, the two months together
  +1.6%. `price_pullforward.parquet`, `insights.json`, D21, D32, `SPRINT2_REPORT.md`,
  `INSIGHTS.md`, `METHODS.md` and `DISCOVERY.md` read or quote this value.
- `tests/test_price_single_source.py` fails if two outputs report different values for the effect.

## 6. Backend ready for the dashboard

- `outputs/dashboard/`:
  - monthly history and forecast per grain (total, family, region, channel, customer, powertrain,
    family x region), with aggregate P10/P90 from `forecast_hierarchy`;
  - backtest accuracy by family, region and horizon;
  - a P90 procurement plan;
  - data health;
  - an anomaly summary;
  - a SKU profile (zero months, cycle, seasonal peak, lifecycle status);
  - the macro lead-lag heatmap;
  - expected orders per family x region x month;
  - `whatif_support.json`.
- What-if: only 4 of 56 family-indicator pairs are stable. Slopes fitted on the first half keep
  their sign and beat the mean on the second half for all four, one of them weakly. A what-if is
  limited to those pairs; no elasticity is invented.
- `insights.json` gained planner-ready sections:
  - EV switch, dormant accounts, grouped exceptions;
  - stockout and lost-sales totals, lifecycle transitions;
  - the corrected macro lead-lag result, order timing and the quantile source;
  - a `views` entry for each of the 12 dashboard views in the problem statement, with its input
    files, the numbers used and a computed insight sentence.
- `docs/SCHEMAS.md` documents every new table and column. No existing column was removed or renamed.

## 7. Left open

- The EV hold rested on judgement, and the latest three months argue against it. Since D64 the
  forecast does not apply it; it is the largest single call that no backtest supports, now shown as a
  scenario (hold 275,009 EV units, forecast 284,750, rounded point forecasts; 280,673 and 290,623 after D88).
- Order timing: the P50 stays soft month by month; planners scheduling by month should use
  `expected_order_month`.
- The what-if covers only four indicator-family pairs. The validation windows overlap, so the
  effective sample is small.
- Launches still rest on six past replacements.

## 8. Verification

All passed (also recorded in `docs/PROGRESS.md`). `make verify` passed on a fresh clone at commit
41aa78b, the last commit that changed code, with byte-identical outputs. Checks run:
- the number audit;
- `make verify`;
- tests and sanity checks;
- submission validation;
- the commit-history check.

Number audit (final, before outside review; `outputs/number_audit.json`): independent read-only
auditors checked every number in README, METHODS, INSIGHTS, DISCOVERY, DECISIONS, PROGRESS, every
sprint report and the generated docs against stored outputs. Each finding was fixed: the stored
value put in, the source named, or the number removed. The fixed lines were then rechecked and
the last findings fixed the same way. Result: zero mismatches and zero unsourced figures remain.
