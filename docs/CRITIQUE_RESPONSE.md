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
| 3.2 | the final model beats the generative model at 2024-10 only as a near tie and loses at 2025-03 | measured per origin from the stored scorecard, the final model beats the generative model at 2024-10 and loses to it at 2025-03; it wins at every origin against the other candidates | stated this way in `docs/generated/VALIDATION.md` 3.2, with the origins where it does not win listed |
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
| 3.1 (fix pass: blend weight) | Kept | The early-origin pick for the generative weight is w = 0.4; the weight in use is w = 0.5. On the late origins w = 0.5 scores better (WAPE 0.2779 against 0.2791), the two are level on the early origins (0.2742 against 0.2741), and the all-origin WAPE is flat from 0.5 to 0.6, so w = 0.5 is kept and the choice is not tuned further. | `docs/generated/VALIDATION.md` 3.1 (a); `docs/METHODS.md` section 6e |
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
| 4.1 | Partial | Kept the EV switch as the base and published decline, flat and recovery scenarios, with the SKUs driving each and the EV P90 checked against the recovery case. The critique's figures match (see the table above). | `docs/DECISIONS.md` D57, D58; `docs/generated/PLANNING.md` 4.1; `outputs/review/plan_ev_scenarios.parquet`; `outputs/review/plan_ev_decline_drivers.parquet`; `docs/INSIGHTS.md` finding 1 |
| 4.1 (fix pass) | Accept | The EV P90 check no longer uses summed row P90s, which overstate a band because row quantiles do not add. It uses an aggregate EV P90 (EV P50 times the family-level aggregate interval ratio) against the recovery scenario (D63). | `docs/DECISIONS.md` D63; `outputs/review/plan_summary.json` (`ev_scenarios.p90_cover`); `docs/INSIGHTS.md` finding 1 |
| 4.2 | Partial | Reframed the model as customer release cycles plus regional shutdown calendars, with the zero-month table by region and month. Added robustness runs (shutdown logic off, parameters moved), performance by history length and sparsity, and the count of series that fall back to pooled behaviour. The held-out-customer test is explained as not applicable. The evaluation's zero counts did not reproduce; the stored table is used. | `docs/METHODS.md` section 6d; `docs/generated/VALIDATION.md` 4.2; `outputs/review/val_zero_calendar.parquet`; `outputs/review/val_generative_robustness.parquet`; `outputs/review/val_generative_segments.parquet`; `outputs/review/val_generative_fallback.parquet`; `outputs/review/val_generative_interval.parquet` |
| 4.3 | Partial | Macro stays out of the P50. Tested macro-based interval widening once, on early origins then late; it was rejected and the lead-lag result is kept as a labelled monitoring signal. | `docs/DECISIONS.md` D59; `docs/generated/PLANNING.md` 4.3; `outputs/review/plan_macro_interval_test.parquet`; `outputs/dashboard/macro_leadlag_heatmap.parquet`; `outputs/dashboard/whatif_support.json` |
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

The interactive app is not built; it is the next sprint (`docs/PROGRESS.md`, row 9, and `docs/WALKTHROUGH.md` section 6). What exists is every table the app reads. Each row names the need and the stored output that serves it.

| item | verdict | dashboard need | output that serves it (app: next sprint) |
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

## Final checks

- Number audit: every number in the jury-facing docs checked against stored outputs; all findings fixed; zero mismatches and zero unsourced figures remain (`outputs/number_audit.json`, critique_round).
- `make verify` passed on a fresh clone with byte-identical outputs (`outputs/verify_report.json`); all tests and the 18 sanity checks pass; `submission.csv` is valid (see `docs/PROGRESS.md`).
- Fix pass: second case study, walkthrough rewrite, top-decile intervals (D62), aggregate EV P90 (D63). The number audit again ended at zero (`outputs/number_audit.json`, fix_pass), and `make verify` passed on a fresh clone (see `docs/PROGRESS.md`).
