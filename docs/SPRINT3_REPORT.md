# Sprint 3 report: the strongest model this data supports

Superseded note (D87-D90): the figures in this report are the model and forecast at the end of sprint 3. The current final model (macro level adjustment, shipped on `exp/macro-level`) has row WAPE 0.2727, bias -0.68%, company-total monthly WAPE 3.65% and a 19-month submission total of 2,822,368 units (`outputs/scorecard.parquet`, `submission.csv`); see `docs/SPRINT4_REPORT.md` and `docs/PROGRESS.md`.

Scope: judge every candidate on one scorecard, fix the known holes (EV, level, launches, exception
list), and try different modelling approaches. No dashboard work. Every number comes from pipeline
outputs (`outputs/scorecard.parquet` -> `docs/generated/SCORECARD.md`, `docs/generated/ABLATION.md`,
`outputs/*.json`); decisions are D42-D52 in `docs/DECISIONS.md`.

## 1. Scorecard before and after (clean rolling-origin backtest, 5 origins x 19 months)

| Measure | Sprint 2 final (LightGBM hybrid) | Sprint 3 final (ensemble) |
|---|---|---|
| Row WAPE | 0.2821 | 0.2758 |
| Bias | -0.2% | -0.2% |
| RMSSE (zero-safe, every series equal) | 0.937 | 0.913 |
| Order-timing balanced accuracy | 0.963 | 0.913 |
| Monthly WAPE: company / family / region / channel / customer | 0.055 / 0.077 / 0.063 / 0.062 / 0.064 | 0.054 / 0.077 / 0.061 / 0.060 / 0.063 |
| SKU 19-month total WAPE | 0.139 | 0.130 |
| Pinball P10 / P50 / P90 | 0.0533 / 0.1411 / 0.0811 | 0.0518 / 0.1379 / 0.0782 |
| [P10, P90] coverage (target 0.80) | 0.808 | 0.818 |
| Per-origin WAPE spread (max - min) | 0.023 | 0.016 |
| Late windows (2024-10, 2025-03) WAPE / bias | 0.287 / +3.2% | 0.278 / +3.2% |
| EV bias, all / late windows | +9.3% / +32.0% | +3.0% / +23.4% |
| MEA WAPE / lumpy-erratic WAPE | 0.365 / 0.379 | 0.352 / 0.368 |
| Procurement cost, plan on P50, shortage 4x holding | 0.709 | 0.693 |
| Procurement cost, plan on P90, shortage 4x / 9x holding | 0.614 / 0.811 | 0.609 / 0.782 |

The sprint 3 interval figures (pinball P90, coverage, P90 cost) are after the top-decile multiplier (D62), added later in the fix pass: D62 gives the before-and-after comparison. Point accuracy is unchanged.

Row WAPE improves at every origin: 2023-04 0.286 -> 0.282, 2023-10 0.280 -> 0.275, 2024-04
0.270 -> 0.266, 2024-10 0.282 -> 0.274, 2025-03 0.293 -> 0.282.

The trade-offs are stated, not hidden:
- Order-timing accuracy falls, because the average puts small volumes into months where one model
  expects a habitual closure.
- (Corrected in sprint 4.) This report first said planning on P90 was costlier at 9x. The sprint 2
  column had been scored with the wrong quantiles; with its own calibrated quantiles the sprint 2
  model is worse on pinball, coverage and cost (D56). The sprint 2 quantile figures above are the
  corrected ones.

Level and bias are unchanged by design: both models are rescaled to the same family level.

## 2. What won and why

| Approach | Row WAPE | Result |
|---|---|---|
| Generative customer-level model | 0.280 | Kept, as half of the ensemble |
| Equal-weight ensemble with the LightGBM hybrid | 0.276 | Final model |
| Two-part model (order probability x size; best of the ten variants, med_l1log_rs) | 0.283 | Rejected (D48) |
| Temporal aggregation (ADIDA, best variant adida_q_mask_ses), TSB, IMAPA | 0.319 / 0.496 / 0.503 | Rejected (D49) |
| Segment-weighted ensembles (weights fitted on early windows) | worse than equal weights on both late windows | Rejected (D50) |
| Feature additions (phase, order statistics, hierarchy, macro lags, Poisson, one-off weighting) | at most -0.0006 inside the ensemble | Rejected (D51) |
| WLS reconciliation | no row gain | Rejected (D52) |
| Level models (seasonal naive, damped growth, combinations) | win on early windows, lose on later ones | Rejected (D43) |

**The generative model** came from studying the data as a generator (docs/DISCOVERY.md
section 10):
- deterministic order slots;
- a habitual closure month in 724 monthly series (zero in at least 80% of years, at least 4 years observed; `outputs/experiments/discovery_stats.parquet`), with next-month catch-up;
- order size proportional to the months an order covers;
- near-stationary levels around a common path.

It is a different kind of model from the LightGBM hybrid (explicit rules, simulated paths) and
makes different errors. That is why the untuned 50/50 average beats the LightGBM hybrid at every origin and the generative
model at four of five (at 2025-03 the generative model alone is 0.2809 against 0.2821). Its free
parameters were re-chosen on the three early windows only, and gave the same settings.

Deep global models were not run: no PyTorch is available offline, and the generative model already
encodes the structure explicitly (D52).

## 3. EV and level by window

EV bias by origin (clean backtest):

| Model | 2023-04 | 2023-10 | 2024-04 | 2024-10 | 2025-03 |
|---|---|---|---|---|---|
| LightGBM hybrid | -15.4% | -10.7% | +1.0% | +23.4% | +40.7% |
| Ensemble | -17.3% | -15.7% | -5.1% | +15.4% | +31.4% |

The cause is a regime change: EV grew with launches until 2024 and then plateaued. Things that did
not work for EV:
- an EV-only model without trend features (worse);
- always rescaling EV to its own flat level (pooled row WAPE rises: +0.0018 inside the
  ensemble, 0.2775 against 0.2757, and +0.0060 for the LightGBM hybrid alone, though it is lower at the two late origins);
- an EV level tied to the adoption index (no stable relation).

What changed in sprint 3 was a causal regime switch (D46). If EV same-store growth over the 12 months
before the origin is below +10%, EV parts are held at the flat cycle level.
- Before every backtest origin EV grew 63% or more, so the switch never fires there.
- Before the forecast origin EV fell 3.7%, so it fired in sprint 3: the forecast's EV change against the
  same months a year earlier went from +8.3% to +4.6% (corrected in sprint 4; the switch-off figure first quoted here had no stored source and is withdrawn). The rest is new EV parts ramping up.
- It cannot be validated by a backtest, because no backtest window had a plateau.
- Superseded by D64: the hold now fires only when the 3, 6 and 12-month growth rates are all below
  +10%. At the forecast origin they are +21.7%, +10.8% and -3.7%, so it does not fire. The current
  forecast does not hold EV: its EV change against the same 19 months a year earlier is +8.3%
  (`outputs/insights.json`), and the hold (+4.6%) is a stored scenario.

Level error by origin is unchanged (both models share the cycle level): +0.5%, -3.8%, -4.2%,
+1.1%, +5.3%. Level was tested as its own problem at family x region, family x powertrain,
powertrain and total level. The best method on early windows lost on later ones every time (D43).

## 4. Other holes

- **Launches.** Leave-one-pair-out over the six replacements picks the same blend in all six
  folds: WAPE 0.522, bias +12%. Per pair the bias runs from -17% to +58%. The range is the
  message; nothing was tuned further (D44).
- **Exception list.** It is ranked by units at risk. The headline is 56 series: the top 50 plus the
  top 3 of every reason. They cover 31% of all units at risk. The full list of 440 series is kept
  (`outputs/exception_headline.parquet`, `outputs/exception_list.parquet`; D47).

## 5. Ablation (clean subset, from docs/generated/ABLATION.md)

| Step | Row WAPE | SKU 19-month WAPE | Month-total WAPE |
|---|---|---|---|
| Seasonal naive on recorded shipments | 0.373 | 0.167 | 0.081 |
| + stockout correction | 0.364 | 0.162 | 0.081 |
| + order-cycle model | 0.334 | 0.167 | 0.060 |
| + global ML model (no event features) | 0.290 | 0.152 | 0.087 |
| + calendar-event features | 0.288 | 0.152 | 0.088 |
| + hybrid rescaling to the cycle family level | 0.282 | 0.139 | 0.055 |
| + generative model, equal-weight ensemble | 0.276 | 0.130 | 0.054 |
| + lifecycle rules | 0.276 | 0.130 | 0.054 |

Interval calibration brings coverage from 0.815 to 0.818 (target 0.80; after the top-decile multiplier, D62).

## 6. Remaining risks

- **EV.** The plateau hold rested on regime evidence, not on a backtest, and since D64 it is a scenario
  rather than the forecast: the forecast carries EV at the model level, and if EV keeps falling as the
  12-month window says it over-calls it (the hold is 9,741 EV units lower, `outputs/ev_switch.json`).
  EV parts stay on the exception list.
- **Level.** Error of -4.2% to +5.3% by window; nothing beat the flat level out of sample.
- **Order timing.** The ensemble is softer on timing than either model alone. A planner scheduling
  by month should look at P10/P90, not only P50.
- **Few windows.** Five backtest origins, two of them late. Row WAPE differs by 0.016 between the
  best and worst origin for the final ensemble, so small differences between candidates are within
  origin-to-origin noise.
- **Unchanged from sprint 2.** Launches (leave-one-pair-out WAPE 0.522 for replacements, 0.648 across all
  cold starts), lost accounts (P50 zero), and the Orion shutdown (one analogue).

## 7. What the dashboard sprint needs

- `docs/generated/SCORECARD.md` and `outputs/scorecard.parquet` give one table to show model
  quality on all measures.
- `backtest_predictions` gained three columns (`hybrid` still means the final P50):
  - `hybrid_lgb`: the sprint 2 model;
  - `generative`: the generative model;
  - `ev_plateau_switch`.
- `forecast_full` gained `hybrid_lgb` and `generative`. Its `model` text names the ensemble and,
  where it applies, the EV plateau rescale.
- `outputs/forecast_checks.json` gained `ev_same_store_growth_12m` and `ev_plateau_switch` (now false at the forecast origin, with `ev_same_store_growth_by_window`, D64).
- Exception list: show `exception_headline.parquet` (56 series, ranked by `units_at_risk`), and
  keep the full list one click away.
- No existing column was removed or renamed (docs/SCHEMAS.md).

## 8. Verification

Results (also in docs/PROGRESS.md): all passed. `make verify` passed at commit 012dc89 with byte-identical outputs; sanity 18/18; the number audit found mismatches, all fixed. Checks run:
- `make verify` (fresh clone, byte comparison);
- the full test suite;
- forecast sanity checks;
- the number audit of this report, METHODS and INSIGHTS;
- the commit-history check.
