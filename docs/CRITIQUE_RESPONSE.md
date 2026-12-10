# Response to the review critique

This page is a map. For each numbered point in the critique evaluation it gives the verdict, what was done, and where the evidence is. It holds no results of its own: every figure lives in the cited file, so look there.

Verdicts, as used in the evaluation:

- Accept: the point held and was changed.
- Partial: part of it held; that part was acted on.
- Reject: the evidence contradicts the point. The evidence is documented in the file named in the row.
- Present: the work already existed but was not visible; it is now surfaced.

All validation evidence is retrospective. All five backtest origins were visible during development, so there is no untouched holdout and none is claimed (`docs/generated/VALIDATION.md`, "Status of this evidence").

Files cited, in short:

- `docs/generated/DATA_EVIDENCE.md`: data checks (sections 1.1 to 2.8 and 3.5), generated from `outputs/review/data_*`.
- `docs/generated/VALIDATION.md`: validation checks (sections 3.1 to 3.10, 4.2, 4.7), generated from `outputs/review/val_*`.
- `docs/generated/PLANNING.md`: scenarios, actions and money (sections 4.1 and 4.3 to 4.6, 5.1 to 5.5), generated from `outputs/review/plan_*`.

## Where the work differs from the evaluation

| item | evaluation said | what the repo shows | why it matters |
|---|---|---|---|
| 2.4 | the classification of missing rows uses each series' order cycle | the split between observed, zero, lost row and ERP gap uses only whether a row exists and the ERP dates; the order cycle enters later, in forecasting | the "a six-month buyer's zeros read as gaps" worry is handled by a different mechanism: a row with 0 units is a real zero month, never a gap. See `docs/generated/DATA_EVIDENCE.md` 2.4 and `docs/METHODS.md` "Target: what we forecast" |
| 3.2 | the final model beats the generative model at 2024-10 only as a near tie and loses at 2025-03 | measured per origin from the stored scorecard, the final model beats the generative model at 2024-10 and loses to it at 2025-03; it wins at every origin against the other candidates except two: 2023-04, where raw LightGBM is ahead by 0.0004 WAPE (0.2819 against 0.2823), and 2025-03, where the generative model is ahead by 0.0013 (0.2809 against 0.2821); both from `outputs/review/val_origin_wins.parquet` (as measured before D89; with the macro level adjustment the final model wins 2025-03, 0.2800 against 0.2809, and 2023-04 is the only origin it does not win) | stated this way in `docs/generated/VALIDATION.md` 3.2, with the origins where it does not win listed |
| 3.6 | split active against dormant series in the backtest | no dormant rows exist in the backtest windows, so the split cannot be made; months since the last order at the origin is used as a recency proxy | both tables are in `docs/generated/VALIDATION.md` 3.6 |
| 4.1 | the critique's EV figures (units fallen, SKUs, SKUs down) | they match: 4,830 units, 66 SKUs, 41 down | recorded in `docs/DECISIONS.md` D58 and `docs/generated/PLANNING.md` 4.1 |
| 4.2 | regional zero-count figures for the shutdown calendar | the evaluation's counts did not reproduce; the stored table is used instead. The peak months by region are the same ones, but the counts differ | the stored table is `outputs/review/val_zero_calendar.parquet`, shown in `docs/generated/VALIDATION.md` 4.2 and `docs/METHODS.md` section 6d |

## 1. Problem understanding and target definition

| item | verdict | what was done | evidence |
|---|---|---|---|
| 1.1 | Partial + Present | Added a target taxonomy with one row per situation and a real example for each, and a worked case from raw shipment to demand. | `docs/METHODS.md` "Target: what we forecast"; `docs/generated/DATA_EVIDENCE.md` 1.1; `outputs/review/data_taxonomy.parquet`; `docs/WALKTHROUGH.md` section 2 |
| 1.2 | Accept | Every calendar event now carries a label (demand, supply, observation, none) and a flag for whether the forecast uses it. | `docs/generated/DATA_EVIDENCE.md` 1.2; `outputs/review/data_event_effect_on.parquet`; `outputs/review/data_anomaly_effect_on.parquet`; `docs/SCHEMAS.md` (`events_clean`) |
| 1.3 | Accept | Added `series_status` to the forecast file so required output rows are separated from active demand series, and explained it. | `outputs/forecast_full.parquet` (`series_status`); `docs/METHODS.md` section 8; `docs/SCHEMAS.md` (`forecast_full`) |
| 1.4 | Present | The hierarchy check is shown as a table of the largest gap at each level, backed by a test. | `docs/WALKTHROUGH.md` "Hierarchy coherence"; `outputs/forecast_checks.json`; `docs/METHODS.md` section 8 |

## 2. Data preparation

| item | verdict | what was done | evidence |
|---|---|---|---|
| 2.1 | Reject | Kept the sign fix. The tests behind it (matching negative revenue, no neighbouring shipment, size against the series' normal order, spread over years and channels) are written up, plus a sensitivity run that drops the negatives instead of flipping them. | `docs/generated/DATA_EVIDENCE.md` 2.1; `outputs/review/data_negatives.parquet`; `outputs/review/data_negatives_by_group.parquet`; `outputs/review/data_sensitivity.parquet`; `docs/DATA_QUALITY.md` "Evidence for the repairs" |
| 2.2 | Partial | Reported the tolerances used, the residual after repair, and a sensitivity run that treats repaired cells as missing. | `docs/generated/DATA_EVIDENCE.md` 2.2; `outputs/review/data_unit_repairs.parquet`; `outputs/review/data_sensitivity.parquet` |
| 2.3 | Reject | Kept the customer map. The match scores, margins, the empty ambiguous bucket and the match against the test file's customer names are documented. | `docs/generated/DATA_EVIDENCE.md` 2.3; `outputs/review/data_customer_checks.parquet`; `outputs/customer_map.csv` |
| 2.4 | Partial | Wrote the rule for each status with one example of each, and ran a sensitivity check (lost rows as zero against imputed). The split does not use the order cycle; see the table above. | `docs/generated/DATA_EVIDENCE.md` 2.4; `outputs/review/data_missing_rules.parquet`; `outputs/review/data_missing_examples.parquet`; `outputs/review/data_sensitivity.parquet`; `docs/DATA_QUALITY.md` "Series-month status in the panel" |
| 2.5 | Reject | Kept the year-2062 fix. The load-timestamp check that confirms it, and the audit-log values, are documented. | `docs/generated/DATA_EVIDENCE.md` 2.5; `outputs/review/data_year2062.parquet`; `outputs/audit_log.parquet` |
| 2.6 | Partial | Added a summary of the restated duplicates (direction and size of the restatement). Determinism is covered by the fresh-clone check. | `docs/generated/DATA_EVIDENCE.md` 2.6; `outputs/review/data_restated.parquet`; `outputs/review/data_restated_summary.parquet`; `outputs/verify_report.json` |
| 2.7 | Partial | Added a "checked and ruled out" table covering every listed error type, each with its test and result; the previously untested ones were run. | `docs/generated/DATA_EVIDENCE.md` 2.7; `outputs/review/data_ruled_out.parquet` |
| 2.8 | Accept | Ranked the anomaly register by size of correction or event, separating row-level data errors from series-level demand events, and listed the top entries. The ranking is impact of the fix, not a measured forecast change; the measured changes are the sensitivity runs in 2.1, 2.2 and 2.4. | `docs/generated/DATA_EVIDENCE.md` 2.8; `outputs/review/data_anomaly_top.parquet`; `outputs/review/data_anomaly_by_type.parquet`; `outputs/dashboard/anomaly_summary.parquet` |

## 3. Validation

| item | verdict | what was done | evidence |
|---|---|---|---|
| 3.1 | Partial | Re-picked every replayable choice on the three early origins and scored it on the two late ones; added blend-weight perturbation and leave-one-origin-out. The result is labelled retrospective, and the ablation says the same. | `docs/generated/VALIDATION.md` 3.1; `docs/METHODS.md` section 6e; `outputs/review/val_blend_grid.parquet`; `outputs/review/val_interval_multipliers.parquet`; `outputs/review/val_interval_refit.parquet`; `outputs/review/val_level_selection.parquet`; `outputs/review/val_generative_grid.parquet`; `outputs/review/val_loo_origin.parquet`; `docs/generated/ABLATION.md` |
| 3.1 (fix pass: blend weight) | Kept | The early-origin pick for the generative weight is w = 0.4; the weight in use is w = 0.5. On the late origins w = 0.5 scores better (WAPE 0.2727 against 0.2737; 0.2780 against 0.2792 before D89), the two are level on the early origins (0.2727 against 0.2726; 0.2742 against 0.2742 before D89), and the all-origin WAPE is flat from 0.5 to 0.6, so w = 0.5 is kept and the choice is not tuned further. | `docs/generated/VALIDATION.md` 3.1 (a); `docs/METHODS.md` section 6e |
| 3.2 | Present | Stated per origin where the final model wins and where it does not. It differs from the evaluation at 2024-10; see the table above. | `docs/generated/VALIDATION.md` 3.2; `outputs/review/val_origin_wins.parquet`; `outputs/scorecard.parquet` |
| 3.3 | Partial | Wrote down which parts are causal per origin (gap filling, caps) and which were designed once on all history (stockout estimator, anomaly rules). | `docs/METHODS.md` section 3 ("What is causal and what is not") and section 10 |
| 3.4 | Present | Shows what the clean filter excludes next to how the reconstruction itself was validated. | `docs/generated/VALIDATION.md` 3.4; `outputs/review/val_clean_filter.parquet`; `docs/METHODS.md` section 3 |
| 3.5 | Partial | Broke the reconstruction error down by fill-rate band, reason and family, with a flag for any segment far worse than the whole. | `docs/generated/DATA_EVIDENCE.md` 3.5; `outputs/review/data_stockout_segments.parquet` |
| 3.6 | Accept | Regenerated the segment tables for the final model and added volume class, history length, a recency proxy and the share of series where the final model loses to seasonal naive. Active against dormant cannot be split in the backtest; see the table above. The walkthrough leads with three metrics. | `docs/generated/VALIDATION.md` 3.6; `outputs/review/val_segments.parquet`; `outputs/review/val_series_vs_snaive.parquet`; `docs/WALKTHROUGH.md` "Lead with three numbers" |
| 3.7 | Partial | Reported interval width against a naive interval, by segment and horizon, with coverage and a calibration table by decile. | `docs/generated/VALIDATION.md` 3.7; `outputs/review/val_interval_width.parquet`; `outputs/review/val_calibration.parquet`; `docs/METHODS.md` section 6e |
| 3.7 (fix pass) | Accept | The calibration table showed the top P50 decile under-covered, so an extra multiplier for the top decile was added after the cycle-group calibration and chosen leave-one-origin-out (D62). The table, width, coverage, pinball and P90 cost figures in the docs now restate the stored outputs after it. | `docs/DECISIONS.md` D62; `outputs/interval_top_decile.parquet`; `outputs/interval_calibration.json` (`top_decile`); `outputs/review/val_calibration.parquet`; `outputs/scorecard.parquet` |
| 3.8 | Reject | Kept the hierarchy intervals. Aggregate ranges come from their own error ratios, and row-quantile sums are stored separately. One sentence says so in the methods and the walkthrough. | `docs/METHODS.md` section 7; `docs/WALKTHROUGH.md` "Hierarchy coherence"; `outputs/forecast_hierarchy.parquet`; `outputs/aggregate_interval_ratios.parquet` |
| 3.9 | Reject | Kept the ablation. Added the sentence that every step is scored against the same demand target on the same clean rows. | `docs/generated/ABLATION.md` (intro); `outputs/ablation.parquet` |
| 3.10 | Accept | Stated the exact comparison from the stored experiment (metric, horizon, candidates, windows). | `docs/generated/VALIDATION.md` 3.10; `outputs/level_model_test.parquet`; `outputs/review/val_macro_level.parquet`; `outputs/review/val_macro_level_by_year.parquet` |

## 4. Model choices

| item | verdict | what was done | evidence |
|---|---|---|---|
| 4.1 | Partial | Kept the EV switch as the base and published decline, flat and recovery scenarios, with the SKUs driving each and the EV P90 checked against the recovery case. The critique's figures match (see the table above). Superseded by D64 (see "Data-cleaning audit and council review fix pass"): the forecast no longer holds EV, the hold is the `hold` scenario beside base, decline, recovery and path_3m. | `docs/DECISIONS.md` D57, D58; `docs/generated/PLANNING.md` 4.1; `outputs/review/plan_ev_scenarios.parquet`; `outputs/review/plan_ev_decline_drivers.parquet`; `docs/INSIGHTS.md` finding 1 |
| 4.1 (fix pass) | Accept | The EV P90 check no longer uses summed row P90s, which overstate a band because row quantiles do not add. It uses an aggregate EV P90 (EV P50 times the family-level aggregate interval ratio) against the recovery scenario (D63). | `docs/DECISIONS.md` D63; `outputs/review/plan_summary.json` (`ev_scenarios.p90_cover`); `docs/INSIGHTS.md` finding 1 |
| 4.2 | Partial | Reframed the model as customer release cycles plus regional shutdown calendars, with the zero-month table by region and month. Added robustness runs (shutdown logic off, parameters moved), performance by history length and sparsity, and the count of series that fall back to pooled behaviour. The held-out-customer test is explained as not applicable. The evaluation's zero counts did not reproduce; the stored table is used. | `docs/METHODS.md` section 6d; `docs/generated/VALIDATION.md` 4.2; `outputs/review/val_zero_calendar.parquet`; `outputs/review/val_generative_robustness.parquet`; `outputs/review/val_generative_segments.parquet`; `outputs/review/val_generative_fallback.parquet`; `outputs/review/val_generative_interval.parquet` |
| 4.3 | Partial | The published P50 is conditional on the macro path in macro_indicators.csv (D89); the no-macro forecast is kept as the scenario `p50_base_no_macro`, and the stated risk is the one in D89 and the README. At the time of this response (D59, before D89) macro stayed out of the P50; macro-based interval widening was tested once, on early origins then late, and rejected, and the lead-lag result is kept as a labelled monitoring signal. | `docs/DECISIONS.md` D59; `docs/generated/PLANNING.md` 4.3; `outputs/review/plan_macro_interval_test.parquet`; `outputs/dashboard/macro_leadlag_heatmap.parquet`; `outputs/dashboard/whatif_support.json` |
| 4.4 | Partial | Kept "no pull-forward" in the base. Broke the 2023 pull-forward down by channel and customer and stored a scenario for the 2027-01 and 2028-01 rises. The what-if view that shows it is next sprint. | `docs/generated/PLANNING.md` 4.4; `outputs/review/plan_price_2023_effects.parquet`; `outputs/review/plan_price_scenario.parquet` |
| 4.5 | Reject | Kept the Orion adjustment: the shutdown is at the customer, so its orders fall (a demand effect). Labelled it customer-side and stored the shutdown depth as a what-if parameter. | `docs/generated/PLANNING.md` 4.5; `outputs/review/plan_orion_whatif.parquet`; `docs/METHODS.md` section 6f; `docs/INSIGHTS.md` finding 5 |
| 4.6 | Partial | Kept P50 at zero with a P90 for the reactivation case. Added a lost against dormant definition, an upper bound on the reactivation probability from the historical checks, and a plain-words explanation of the P90. | `docs/DECISIONS.md` D61; `docs/generated/PLANNING.md` 4.6; `outputs/review/plan_dormant.parquet`; `outputs/dormant_series.parquet`; `docs/INSIGHTS.md` finding 2 |
| 4.7 | Accept | Added per-pair error and bias for the replacements, the ramp curve with its band, and a separate "known weakness" section. | `docs/generated/VALIDATION.md` 4.7; `outputs/review/val_launch_pairs.parquet`; `outputs/review/val_launch_curve.parquet`; `outputs/review/val_launch_headline.parquet`; `docs/INSIGHTS.md` finding 4 |
| 4.8 | Accept | Tied each Expert tier item to the file that shows it. | `docs/WALKTHROUGH.md` "Expert tier: each item and its evidence" |

## 5. Insights and business usefulness

| item | verdict | what was done | evidence |
|---|---|---|---|
| 5.1 | Accept | Added an action table (series, risk, units and value at risk, action, owner, confidence) and a top-five list for tomorrow. | `docs/generated/PLANNING.md` 5.1 and "Top 5 decisions for tomorrow"; `outputs/review/plan_actions.parquet`; `docs/INSIGHTS.md` "Top 5 decisions for tomorrow" |
| 5.2 | Accept | Added value at risk (revenue P90 minus P50), value at risk on exceptions, and a holding against shortage cost view. | `docs/generated/PLANNING.md` 5.2; `outputs/review/plan_money.parquet`; `outputs/forecast_full.parquet` (`revenue_p50_usd`) |
| 5.3 | Accept | Renamed the "procurement plan" to "P90 demand exposure" and listed the inputs a real plan would need. The old file is kept. | `docs/generated/PLANNING.md` 5.3; `outputs/dashboard/p90_demand_exposure.parquet`; `docs/INSIGHTS.md` "P90 demand exposure"; `docs/SCHEMAS.md` |
| 5.4 | Accept | Rewrote the insights so each one gives what happened, size, confidence, action and owner; diagnostics moved to an appendix. | `docs/INSIGHTS.md` (findings and "Appendix: diagnostics") |
| 5.5 | Partial (the evaluation says "partly covered") | Added the missing insights: stockout corrections that change future demand, cycle changes, reactivation risk, launches without analogues, P90 exposure by family, price pull-forward and unreliable master data. | `docs/generated/PLANNING.md` 5.5; `outputs/review/plan_insights_detail.parquet`; `docs/INSIGHTS.md` findings 2, 4, 8, 9 and 10 |

## 6. Originality

| item | verdict | what was done | evidence |
|---|---|---|---|
| 6.1 | Accept framing | The originality claim now leads with the mechanism and traceability, and appears at the top of the README and the methods. The "digital twin" label is not used. | `README.md` (first paragraph); `docs/METHODS.md` (first paragraph) |
| 6.2 | Accept | Built a worked case study of one customer-SKU from raw shipments to the planner action, generated from stored outputs. | `docs/CASE_STUDY.md`; `outputs/review/case_study.json`; `docs/WALKTHROUGH.md` sections 1 and 4 |
| 6.2 (fix pass) | Accept | Added a second case study beside the first. | `docs/CASE_STUDY.md`; `outputs/review/case_study.json` |

## 7. Dashboard plan

The interactive app is built and live at https://celeris-demand-dashboard.vercel.app (`docs/DASHBOARD.md`, `docs/PROGRESS.md` row 9, `docs/WALKTHROUGH.md` section 6). This section was written before the app existed, as a plan; each row names the need and the stored output that serves it.

| item | verdict | dashboard need | output that serves it |
|---|---|---|---|
| 7.1 | Reject the cut, accept the concern | Four top-level sections with views inside, a decision-first landing page, aggregates pre-computed for speed. The full view set stays because the Expert tier asks for it. | Pre-computed aggregates in `outputs/dashboard/monthly_total.parquet`, `monthly_family.parquet`, `monthly_region.parquet`, `monthly_channel.parquet`, `monthly_customer.parquet`, `monthly_powertrain.parquet`, `monthly_family_region.parquet`; schemas in `docs/SCHEMAS.md`; Expert tier mapping in `docs/WALKTHROUGH.md` |
| 7.2 | Accept | Landing page: forecast and range, change against demand history, backtest reliability, value at risk, top exceptions, upcoming events, actions. | `outputs/review/plan_summary.json` (`landing`, `top5_decisions_for_tomorrow`); `outputs/review/plan_actions.parquet`; `docs/generated/PLANNING.md` "Landing numbers" |
| 7.3 | Accept | Filter context and reliability warnings for thin selections and non-comparable aggregates. | `outputs/review/plan_filter_context.parquet`; `docs/generated/PLANNING.md` "Filter context and the three series" |
| 7.4 | Accept | Computed insight text that traces to its number, comparison and uncertainty. | `outputs/review/plan_insights_detail.parquet`; `outputs/review/plan_summary.json` (`definitions`, `missing_insights`); `docs/INSIGHTS.md` (each finding cites its source file) |
| 7.5 | Accept | Backtest accuracy kept apart from the future forecast. | `outputs/dashboard/backtest_accuracy.parquet` (separate from `monthly_*`); `docs/generated/PLANNING.md` "Landing numbers" (labelled past accuracy) |
| 7.6 | Accept | Shipments, reconstructed demand and forecast as three separate series. | `outputs/review/plan_three_series.parquet`; shipped, demand and p50 columns in `outputs/dashboard/monthly_*.parquet` |
| 7.7 | Accept | P10, P50 and P90 explained in plain words wherever shown. | `docs/generated/PLANNING.md` "What P10, P50 and P90 mean"; `outputs/review/plan_summary.json` (`definitions`); `docs/WALKTHROUGH.md` "Glossary" |
| 7.8a | Accept | Anomalies ranked by impact. | `outputs/review/data_anomaly_top.parquet`; `outputs/review/data_anomaly_by_type.parquet`; `outputs/dashboard/anomaly_summary.parquet` |
| 7.8b | Accept | Data health: corrected, reconstructed, excluded and still-uncertain shares. | `outputs/dashboard/data_health.parquet`; `outputs/review/val_clean_filter.parquet`; `outputs/review/data_taxonomy.parquet`; `outputs/review/data_unit_repairs.parquet`; `docs/generated/PLANNING.md` 5.5 (unreliable master data) |
| 7.8c | Accept | Lifecycle with predecessor mapping and launch band. | `outputs/dashboard/sku_profile.parquet`; `outputs/review/val_launch_curve.parquet`; `outputs/review/val_launch_pairs.parquet` |
| 7.8d | Accept | Stockouts: estimated lost demand separate from confirmed backorders. | `outputs/review/data_taxonomy.parquet`; `outputs/review/data_stockout_segments.parquet`; `docs/generated/DATA_EVIDENCE.md` 1.1 and 3.5 |
| 7.8e | Accept | What-if showing which assumption changed and the unit effect. | `outputs/review/plan_ev_scenarios.parquet`; `outputs/review/plan_price_scenario.parquet`; `outputs/review/plan_orion_whatif.parquet`; `outputs/dashboard/whatif_support.json` |

## 8. Presentation

| item | verdict | what was done | evidence |
|---|---|---|---|
| 8.1 | Accept | Each technical term is defined on first use in the methods, insights and walkthrough, with a glossary. | `docs/METHODS.md` ("Terms used throughout"); `docs/INSIGHTS.md` ("Terms used here"); `docs/WALKTHROUGH.md` "Glossary" |
| 8.2 | Accept | Removed or qualified each overclaim: the target is explained through the taxonomy, "procurement plan" renamed, coverage reported with width, EV shown as a scenario, the generative model tied to its robustness tests, the ablation labelled retrospective, and the headline WAPE always shown next to the baseline. | `docs/METHODS.md` sections 6d, 6e, 6f; `docs/INSIGHTS.md`; `docs/generated/ABLATION.md`; `docs/WALKTHROUGH.md` "Lead with three numbers" |
| 8.3 | Partial | Demand-basis figures are quoted throughout, with the basis stated, and MEA is defined on first use. | `docs/INSIGHTS.md` ("Terms used here"); `docs/WALKTHROUGH.md` section 1 and "Glossary"; `outputs/review/plan_summary.json` (`landing`) |
| 8.4 | Accept | Wrote one rule for overrides and listed every override in force with its scenario. | `docs/DECISIONS.md` D60; `docs/METHODS.md` section 6f |
| 8.5 | Accept | The walkthrough follows the combined ten-minute order, and does not lead with architecture, anomaly counts or rejected models. | `docs/WALKTHROUGH.md` "The ten minutes" |
| 8.5 (fix pass) | Accept | The spoken part of the walkthrough is held to 1,300 to 1,500 words; the reference material is moved to an appendix and is not spoken. | `docs/WALKTHROUGH.md` |

## 9. Not adopted

| item | verdict | reason | evidence |
|---|---|---|---|
| Nested CV or a new untouched holdout | Not adopted | Not possible now: all origins were visible during development. Item 3.1 is the substitute, and the evidence is labelled retrospective. | `docs/generated/VALIDATION.md` 3.1; `docs/METHODS.md` section 6e |
| Holt damped trend in place of the EV switch | Not adopted | Cannot be tested either, because no backtest origin had an EV plateau. Scenarios carry the uncertainty better. | `docs/DECISIONS.md` D54, D58; `outputs/ev_switch.json`; `outputs/review/plan_ev_scenarios.parquet` |
| Croston-style low rate for dormant accounts | Not adopted | No historical case resumed, so the expected value is near zero; the P90 already carries the reactivation risk. | `docs/DECISIONS.md` D61; `docs/generated/PLANNING.md` 4.6; `outputs/review/plan_dormant.parquet` |
| Building only four screens | Not adopted | It fails the Expert tier. The clutter concern is handled by grouping views and a decision-first landing page (item 7.1). | `docs/WALKTHROUGH.md` "Expert tier: each item and its evidence" |
| Held-out-customer test for the generative model | Not adopted | It does not apply to a per-series model. The robustness tests are used instead (item 4.2). | `docs/generated/VALIDATION.md` 4.2; `docs/METHODS.md` section 6d |

## 10. Data-cleaning audit and council review fix pass

One row per item of the pass (commit 99224c3), then the audit's seven data points. Every figure lives in the cited file. Three audit or review figures did not reproduce from the repo code; they are stated plainly after the first table.

| item | verdict | what was done | evidence |
|---|---|---|---|
| 1 | Accept | EV hold rule changed (D64): the hold fires only when 3, 6 and 12-month same-store EV growth are all below +10%. At the forecast origin they are +21.7%, +10.8% and -3.7%, so it does not fire, the forecast no longer holds EV and the hold is the scenario `p50_ev_switch_on`. Company forecast 2,754,902 -> 2,764,167 units at D64 (rounded point forecasts; 2,764,379 after D86; 2,822,368 after D89); EV in the forecast 284,274 at D64 (284,750 after D86; 290,623 after D89; hold scenario 275,009, 280,673 after D89). Every forecast-derived output changed (revenue, value at risk, exceptions, money view, Nov-Jan year on year, insights, dashboard tables, change by powertrain against the prior window). The rule never fired at any backtest origin, so it has no backtest support. | `docs/DECISIONS.md` D64; `outputs/forecast_checks.json` (`ev_plateau_switch`, `ev_same_store_growth_by_window`, `units_total_p50`); `outputs/ev_switch.json`; `outputs/ev_switch_thresholds.parquet`; `outputs/review/plan_summary.json` (`ev_scenarios`); `tests/test_submission_change.py` |
| 2 | Accept | Business_Unit resolved by family majority, exception logged (rule M03): PMP-004 carried Power & Drive Systems in the master while every other PMP SKU and all its sales and test rows carry Advanced Manufacturing. Only that column changed. | `docs/DECISIONS.md` D67; `outputs/audit_log.parquet` (M03); `outputs/data_quality_report.json`; `docs/DATA_QUALITY.md`; `tests/test_business_unit.py` |
| 3 | Accept, with a different count | Anomaly register: the ordering phase-shift detector skips a regime pair whose cycle and order slots are unchanged (a re-detection), and "series gap at end" entries that match a blank-region row in `sales_unresolved.parquet` are labelled "recoverable, region not applied". Register 23,269 -> 23,035 rows (34 -> 33 types); "ordering phase shift" 234 -> 0 (before values from the register at commit 99224c3~1, stored in `outputs/review/audit_quoted.json`) (all 234 had an unchanged cycle and mask); 5 of 21 "series gap at end" entries are now "recoverable, region not applied". The 125 cycle changes are kept. | `outputs/anomaly_register.parquet`; `src/celeris/anomalies.py` (`register_cycles`, `register_structure`); `tests/test_anomaly_register.py`; `docs/DISCOVERY.md` section 4; `docs/generated/DATA_EVIDENCE.md` 4.6 |
| 4 | Accept | Run-down guard: the EOL run-down share applies only where the successor SKU has forecast rows. Every successor in the master has test rows today, so no forecast row changed. | `docs/DECISIONS.md` D65; `tests/test_submission_change.py` |
| 5 | Accept, with a different error figure | "Upswing persists" added as a stored scenario, not the base (trailing 3-month growth +13.5%, halving every 3 months, applied to the same month a year earlier; only the gap above P50 is added, months 1-6 only: +12,153 units, +0.4%, all in months 1-3, as of D86; total P90 covers it in all 19 months; corrected after a double count and limited to months 1-6, D66). The forecast is not flat: November 2026 to January 2027 is +7.8% against the same months a year earlier (EV +15.5%, ICE +4.1%, Universal +7.5%) as of D86; after D89 it is +23.8% (EV +32.9%, ICE +20.4%, Universal +23.3%) and the scenario adds 0 units, because P50 already sits above its target. | `docs/DECISIONS.md` D66; `outputs/review/plan_summary.json` (`upswing_persists`, `forecast_yoy_nov_jan`); `outputs/review/plan_upswing_scenario.parquet`; `docs/generated/PLANNING.md` 4.2 and 4.2b |
| 6 | Accept | Data evidence section 4 added, one subsection per audit point (the second table below). None of the seven changes the cleaning output, the panel or the models. | `docs/generated/DATA_EVIDENCE.md` section 4; `outputs/review/data_summary.json` (`open_items`); `outputs/review/data_open_oneoff_cap.parquet`, `data_open_lost_vs_zero.parquet`, `data_open_stockout_missing.parquet`, `data_open_recoverable_regions.parquet`, `data_open_europe_price.parquet` |
| 7 | Accept | `make verify` now also compares `outputs/anomaly_register.parquet` and `data/clean/sales_unresolved.parquet` between two independent runs. The fresh-clone run for this pass is recorded in `docs/PROGRESS.md`, not here. | `src/celeris/verify.py` (`FILES`); `outputs/verify_report.json` |

Where the code did not reproduce an audit or review figure:

- Phase shifts: the register holds 0 "ordering phase shift" entries, not the about 14 the audit expected (`outputs/review/audit_quoted.json`). The earlier 234 were re-detections with an unchanged cycle and mask, and after removing them none is left (`outputs/anomaly_register.parquet`).
- One-off cap: removing the cap moves the 19-month total by -0.402% (-10,962 units on a base of 2,724,240), not the +0.515% the audit quoted (`outputs/review/data_summary.json` `open_items.oneoff_cap`: `change_pct`, `audit_quoted_change_pct`; `docs/generated/DATA_EVIDENCE.md` 4.1).
- Upswing held-out error: at the held-out 2025-03 origin the company-total absolute error over months 1 to 3 goes from 2.3% to 10.5% of actual demand with the overlay, scored on the final ensemble P50 (signed +1.0% before, +10.5% after; as of D86, after D89 the error goes from 0.8% to 10.5%, signed +0.1% before), not the 1.0% to 4.7% the audit quoted (`outputs/review/audit_quoted.json`; `outputs/review/plan_summary.json` `upswing_persists.backtest_record.held_out`; `docs/DECISIONS.md` D66). The overlay is therefore a scenario, not in P50.

The audit's seven data points (`docs/generated/DATA_EVIDENCE.md` section 4):

| point | what was measured or counted | evidence |
|---|---|---|
| 4.1 One-off cap on versus off | 451 months capped, 75,913 units capped out of the target; without the cap the 19-month total moves -0.402% (not +0.515%) | `outputs/review/data_open_oneoff_cap.parquet` |
| 4.2 Lost-row imputation versus zero | 925 lost-row months carry 47,092 imputed units in the lag history (never in the target); setting them to zero moves the total by -0.377% | `outputs/review/data_open_lost_vs_zero.parquet` |
| 4.3 Stockout months missing from the stockout file | 64 of 315 backorder-carried rows (20.3%) have no stockout row for the prior month; a floor, not corrected | `outputs/review/data_open_stockout_missing.parquet` |
| 4.4 Unlisted 2021-22 Electrical Assemblies estimate | 1,925 months, +23,284 units: an untestable assumption (no listed value to hide); hidden-row WAPE 0.083 on listed months against 0.370 on the other listed rows | `outputs/unconstrained_validation.json`; `docs/generated/DATA_EVIDENCE.md` 4.4 |
| 4.5 Lost-row imputation in off-phase months | 125 of 925 lost-row months are off-phase, 2,645 imputed units; not changed, because using the full-history cycle would leak information from after a backtest origin | `docs/generated/DATA_EVIDENCE.md` 4.5 |
| 4.6 Recoverable regions not applied | 14 unresolved rows (609 units) match one series each; they lie outside the series' span, so the production rule does not assign them; 5 "series gap at end" entries carry the recoverable label | `outputs/review/data_open_recoverable_regions.parquet` |
| 4.7 Europe Direct OEM Q1-2022 price x0.89 | 498 rows priced at list in the clean data; revenue at list is higher by 2,428,900 USD (recorded is 89.0% of list); units untouched | `outputs/review/data_open_europe_price.parquet` |

## 11. Automated PR review: announced_next leak (D86)

| Point | Verdict | What was done | Evidence |
|---|---|---|---|
| `features.py:145` set `announced_next` from the full-history calendar, so rows with an origin before the 15 Nov 2022 announcement (EV-030) saw the January 2023 price rise | Accept | Gated the flag on the origin: it is 1 only when the announcement month is on or before the row's origin month. Pipeline rerun, backend refrozen as `backend-freeze-v2`. | D86 in `docs/DECISIONS.md`; `tests/test_cycles_leakage.py::test_announced_next_is_gated_on_the_origin`; before and after in `docs/leak_fix_d86.json` (submission total, rows changed, row WAPE, bias, coverage) |

## Final checks

- Number audit: every number in the jury-facing docs checked against stored outputs; all findings fixed; zero mismatches and zero unsourced figures remain (`outputs/number_audit.json`, critique_round).
- `make verify` passed on a fresh clone with byte-identical outputs (`outputs/verify_report.json`); all tests and the 18 sanity checks pass; `submission.csv` is valid (see `docs/PROGRESS.md`).
- Fix pass: second case study, walkthrough rewrite, top-decile intervals (D62), aggregate EV P90 (D63). The number audit again ended at zero (`outputs/number_audit.json`, fix_pass), and `make verify` passed on a fresh clone (see `docs/PROGRESS.md`).
- Data-cleaning audit and council review fix pass: forecast, register and review outputs regenerated; EV hold superseded by D64 (section 10). Checks for this pass (number audit, fresh-clone `make verify`) go in `docs/PROGRESS.md`.
- Data-cleaning audit fix pass: number audit at zero (`outputs/number_audit.json`, data_audit_fix_pass); `make verify` passed on a fresh clone with the anomaly register and unresolved rows now compared (`outputs/verify_report.json`); see `docs/PROGRESS.md`.
