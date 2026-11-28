# Sprint 2 report: hardening and improving the model

Superseded note (D87-D90): the figures in this report are the model and forecast at the end of sprint 2. The current final model (macro level adjustment, shipped on `exp/macro-level`) has row WAPE 0.2727, bias -0.68%, company-total monthly WAPE 3.65% and a 19-month submission total of 2,822,368 units (`outputs/scorecard.parquet`, `submission.csv`); see `docs/SPRINT4_REPORT.md` and `docs/PROGRESS.md`.

Scope: the open issues from the sprint 1 review, a re-check of every first-pass data finding,
and further model research. No dashboard work. Every number is read from pipeline outputs
(`outputs/*.json`, `outputs/*.parquet`, `docs/generated/BACKTEST.md`, `docs/generated/ABLATION.md`);
every decision is in `docs/DECISIONS.md` (D27-D41 are new).

Note: figures are restated from the current stored outputs where the same quantity exists; numbers
from runs that were not stored have been removed.

## 1. What changed

| Area | Change | Decision |
|---|---|---|
| Leakage | One-off caps detected against the previous 12 months and confirmed by the next order (level shifts kept); features and labels use a cap only once it is confirmed; holes filled from earlier months only | D27 |
| Scoring | Every backtest metric reported on all months and on the clean subset; clean is the headline | D28 |
| Data | Estimated shortage demand floored at shipped units (some estimates were below shipped units) | D29 |
| Lost accounts | P50 0 kept on backtest evidence; P90 = pre-stop level; flagged | D30 |
| Orion shutdown | P50 x0.47, P10 x0.22, P90 unadjusted | D31 |
| Price rises | Placebo-tested by family, region, channel, customer (`price_effects.py`); zero kept | D32 |
| Launches | Replacement successors: geometric mean of reference and predecessor level; own interval band | D33 |
| Intervals | Calibration per order-pattern group | D36 |
| Engineering | Backtest split into cached model components and cheap assembly; ablation stage; `make verify` | D38, D39 |
| Tests | New tests for first-pass findings, price effects, causal reconstruction, calibration groups, dormant rule, launch blend | |

## 2. Before and after on the clean backtest

Five rolling origins x 19 months, 270,713 clean series-months (97.3% of all).

| | Sprint 1 scoring (all months) | Sprint 2 scoring (clean subset) |
|---|---|---|
| Row WAPE, final model | 0.282 | 0.282 |
| Bias | -0.2% | -0.2% |
| Monthly company-total WAPE (per-origin, as in the scorecard) | 0.055 | 0.055 |
| Family x region x month WAPE | 0.087 | 0.087 |
| SKU 19-month total WAPE | 0.138 | 0.139 |
| Seasonal naive row WAPE | 0.364 | 0.364 |
| [P10, P90] coverage (target 0.80) | - | 0.808 |
| Coverage monthly / every 2nd-3rd month / other order patterns | - | 0.80 / 0.86 / 0.82 |
| Replacement-launch WAPE / bias (six past successors) | 0.558 / +21.3% | 0.522 / +12.0% |
| All launches (230 cold-start series) WAPE / bias | 0.648 / -7.5% | 0.648 / -7.5% |

Both columns are read from the current stored outputs (`backtest_metrics.parquet`, `ablation.parquet`,
`scorecard.parquet`, `interval_calibration.json`, `launch_loo.parquet`). A dash means the sprint 1
figure came from a run that was not stored; the coverage by order pattern is the in-sample value of
the current final model.

The point accuracy did not move: removing the leak and scoring only clean months confirmed the
sprint 1 numbers rather than improving them. Clean and all-month results differ by at most 0.0004
WAPE and rank the models identically (D28). The gains this sprint are in the intervals, the
launches, the evidence behind every assumption, and reproducibility.

## 3. Ablation (clean subset)

From `docs/generated/ABLATION.md`; each step adds one piece to the previous one.

| Step | Row WAPE | Change | Bias | Month-total WAPE | SKU 19-month WAPE |
|---|---|---|---|---|---|
| 0 seasonal naive on recorded shipments | 0.373 | | -4.0% | 0.081 | 0.167 |
| 1 + stockout correction | 0.364 | -0.009 | -4.3% | 0.081 | 0.162 |
| 2 + order-cycle model | 0.334 | -0.030 | -0.2% | 0.060 | 0.167 |
| 3 + global ML model (no event features) | 0.290 | -0.044 | -1.0% | 0.087 | 0.152 |
| 4 + calendar-event features | 0.288 | -0.002 | -1.6% | 0.088 | 0.152 |
| 5 + hybrid rescaling to the cycle family level | 0.282 | -0.006 | -0.2% | 0.055 | 0.139 |
| (sprint 3) + generative model, equal-weight ensemble | 0.276 | -0.006 | -0.2% | 0.054 | 0.130 |
| 6 + lifecycle rules (lost accounts, EOL run-down) | 0.276 | 0.000 | -0.2% | 0.054 | 0.130 |
| 7 + interval calibration | 0.276 | 0.000 | -0.2% | 0.054 | 0.130 |

In the current pipeline interval calibration moves [P10, P90] coverage from 0.815 to 0.818 (with the top-decile multiplier, D62)
(`outputs/ablation.parquet`); for the sprint 2 hybrid the calibrated coverage is 0.808 (scorecard),
and its uncalibrated coverage was not stored. Every piece except the
lifecycle rules earns its place on the backtest. The lifecycle rules change nothing measurable
because the backtest windows contain almost no lost-account or EOL run-down rows. They stay because
they are business rule 5 and because the lost-account rule has its own backtest (D30).

## 4. The open issues from sprint 1

1. **Clean backtest score.** Done (D27, D28). The leak is removed at its source: caps and
   imputation are causal. The leakage test now also scrambles cap times not yet known at the
   origin. Clean-subset metrics are the headline everywhere, and the model ranking is unchanged.
2. **Fresh-clone reproducibility.** `make verify` added (D39). The result for the final commit is
   in `outputs/verify_report.json` and in section 7 below.
3. **Dormant accounts.**
   - The 16 series stopped ordering between 2025-03 and 2025-12. All are active SKUs with no EOL
     and no successor.
   - Their customers still order other series in the same region at flat volumes. No
     customer, family, channel or powertrain is over-represented, and no stockout, event or master
     change lines up with the stops.
   - In monthly series, apart from these stops, gaps in orders were short (exploratory check,
     counts not stored).
   - Backtest at every monthly origin: in 155 origin-series cases with 3-19 months of silence,
     none resumed within 19 months. A zero forecast is therefore the best median; the
     alternatives compared in an exploratory run (not stored) all added error.
   - P50 stays 0. P90 is the pre-stop monthly level (about 1,019 units a month together), and the
     series are flagged. That they appear in test.csv is most likely because their SKUs are
     active; history gives no basis for expecting them back.
4. **EV bias.**
   - Cause: the shape model learned EV growth from the 2021-23 ramp. EV bias by origin is
     -15.4%, -10.7%, +1.0%, +23.4%, +40.7% (`outputs/backtest_predictions.parquet`, EV, clean rows, LightGBM hybrid): under-forecast while EV grew, over-forecast once EV
     demand plateaued in 2024-25. The flat cycle level has the opposite pattern (-48% early,
     -1% late).
   - Tried: rescaling per family x powertrain (EV -28%, row WAPE 0.2879); an EV level driven by the EV
     adoption index (the implied elasticity is not stable).
   - None held up, so nothing is changed. All EV parts are on the exception list. The forecast
     still has EV +11.4% (LightGBM hybrid alone, current pipeline, `outputs/forecast_full.parquet`; `outputs/experiments/discovery_stats.parquet` keeps the pre-D86 figure, +11.0%) against the same months a year earlier.
5. **Ablation.** Section 3.
6. **Overall level.**
   - Tried on every monthly origin since 2021-10: 12- and 24-month means, damped trends (0.25,
     0.5), equal-weight combinations, and levels by family, region, powertrain and total.
   - The cycle + 12-month-mean combination helped the 2022 origins but was worse on every origin
     from 2023-06 (exploratory run, not stored). The stored `level_models` experiment
     (D43) found that the best level method on early windows lost on later ones at family x region. Damped trends raised WAPE.
   - Macro and momentum levels had already failed in sprint 1. The flat cycle level stays (D35).
     Its level error by origin is -4.2% to +5.3%.
7. **Launches.**
   - On the six past replacements, forecast with only pre-launch information (558 successor
     months): reference level 0.558 / +21.3%, predecessor level 0.555 / +5.9%, equal-weight
     geometric blend 0.522 / +12.0%. The blend is adopted for successors (D33).
   - Predecessor plus successor volume is not conserved through a transition (successor months
     6-17 over the predecessor's last 12 months: 0.51-1.69 across the six pairs), so no conservation constraint is imposed.
   - Successor intervals come from these 558 rows: P10 0, P90 1.78 x P50.
   - The three planned launches are forecast at 1,546 (PMP-020), 1,399 (PTC-029) and 785
     (THM-012) units over the window.
8. **Price rises.**
   - December and January excess was measured for every increase 2020-2026, overall and by
     family, region, channel and customer, against placebo months and same-size random groups.
   - The six unannounced 2-5% increases are all inside the noise. Pooled 2024-2026 December excess
     is -1.3% (95% CI -4.8% to +2.3%); the minimum detectable single-year effect is 5.3% (`outputs/price_effects.json`, 0.0526).
   - The announced 9% increase of 2023 gave a +19.1% percent change in December (p 0.027) and -12.9% in January.
     This is the only estimate of the effect: `drivers.py` no longer computes its own (D53).
     This was a timing shift with no net gain, concentrated in Tier-1 distributors and the
     aftermarket.
   - Zero kept for +4.5% and +4.0% (D32).
9. **Orion shutdown.**
   - Orion's history shows no shutdown of its own (exploratory check, not stored).
   - The Nexon strike is the only single-customer collapse in history: 0.22 of normal, with a
     no rebound afterwards (0.92 of normal in the following months).
   - Adjustment made modest with a wide band (D31): P50 x0.47, P10 x0.22, P90 unadjusted. 3,148 units
     fewer than a normal July-August (`outputs/insights.json`).

## 5. First-pass findings re-checked (`tests/test_first_pass.py`)

Every finding has at least one test against the real data:
- duplicates and the latest-load rule, including the restatements;
- the date layouts, the 2062 years and the Month+1 rows;
- blanks, '-', separators, the 491 negatives and the x100 / x10 / x0.1 unit repairs;
- one price per SKU and price period, the exact 1.06 surcharge, and no zero prices left;
- 12 customers, 4 channels, 6 regions, the 14 unresolved rows;
- lost rows and the ERP gap never treated as zero, and the 26 rebuilt rows;
- shipped = Shipped_Units and demand = Requested_Units for listed stockouts, and backorders
  adjusted only in unlisted months;
- the macro repairs;
- BSS-018's pre-launch sales kept and registered, rule 5 in the submission, and non-overlapping
  customer periods.

One finding was not handled: some estimated shortage months were below shipped units. It is now
fixed (D29).

## 6. Experiments that did not work (kept as evidence)

| Experiment | Result | Decision |
|---|---|---|
| Level combinations, damped trend, other level groupings | better on 2022 origins, worse from 2023-06 | D35 |
| EV fixes (family x powertrain, partial pooling, EV-index level) | not robust leave-one-origin-out | D34 |
| Learned combination weights (global and per segment) | small row WAPE gain, worse bias and aggregates | D37 |
| WLS reconciliation (structural, variance) | no row gain, variance-weighted within 0.002 of bottom-up on aggregates and structural worse, 10,973-29,304 rows clipped | D37 |
| Monthly training origins | negligible pooled gain, some origins worse, aggregates worse (exploratory run, not stored) | D41 |
| Decayed / probability-weighted level for lost accounts | adds error, growing with the level used | D30 |
| Proportional price pull-forward | ruled out by the placebo test | D32 |

## 7. Verification

- `make test`: all tests passed.
- `make pipeline` sanity checks: 18 of 18 pass (`outputs/forecast_sanity.json`).
- `submission.csv`: 58,219 rows, keys equal to test.csv, non-negative integers, no blanks, zero
  after EOL and before launch (tests).
- `make verify` passed on a fresh clone (see `docs/PROGRESS.md`): `submission.csv`, `forecast_full`,
  `forecast_hierarchy`, `backtest_predictions`, `sales_clean` and `demand_panel` are byte-identical
  to the working copy (`outputs/verify_report.json`).
- Number audit: every number quoted in this report, METHODS, INSIGHTS and D27-D41 was recomputed
  from outputs by an independent check. Mismatches were found and corrected. Figures from
  exploratory runs are labelled as such.
- Commit history: author and committer dhruvvvgg for every commit, no trailers.

## 8. Remaining risks

- **EV level.** The model expects EV +11% while EV demand and the EV index have flattened. At the
  latest backtest origin EV was over-forecast by 41%. This is the largest known single risk.
- **Overall level.** Error of -4.2% to +5.3% by origin; about 140k units at 5%.
- **New launches.** WAPE 0.65 for launches in general and 0.52 for replacements; successor volume
  can land anywhere from half to 1.7x the predecessor's.
- **Lost accounts.** If they return, about 1,019 units a month are missing from the P50 (covered by
  the P90).
- **Orion.** The adjustment rests on one analogue of a different kind (a strike).
- **Short-horizon accuracy.** For the first four months, the raw ML model is slightly better than
  the rescaled one.

## 9. What the dashboard sprint needs to know

- Schemas: `docs/SCHEMAS.md`. No existing column was removed or renamed (D40).
  - `backtest_metrics` and `backtest_segments` gained a `subset` column. Filter
    `subset == "clean"` for the headline.
  - `backtest_predictions` gained `clean`, `dormant`, `seasonal_naive_shipped` and
    `hybrid_pre_lifecycle`.
  - New files: `outputs/ablation.parquet`, `outputs/price_effects_overall.parquet`,
    `outputs/price_effects_segments.parquet`, `outputs/price_effects.json`,
    `outputs/launch_replacement_backtest.parquet` and `outputs/verify_report.json`.
- Forecast and accuracy view: plot clean-subset metrics, and mention that all-month numbers are
  the same within 0.0004.
- Exception list: now 440 series, 334 of them EV parts. Group by reason, or the EV flag will
  dominate.
- Lost accounts: P50 is 0 with a non-zero P90. Show the P90 as an "if the account returns"
  scenario, not as an ordinary range.
- Orion rows: their P10-P90 band is deliberately wide, and `event_adjusted` names the factors.
- Price view: `price_effects_overall` (year table with placebo p-values) and
  `price_effects_segments` (with `outside_placebo_90`) support a "do customers buy early?" view.
- Ablation: `outputs/ablation.parquet` feeds an "what each piece adds" chart directly.
- `make pipeline` is a long run. Model components are cached in `outputs/cache`, so a rerun after
  a post-processing change is much faster.
