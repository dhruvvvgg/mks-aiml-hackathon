# Submission freeze (submission-final)

Label: `submission-final` (the dashboard export's freeze tag; no git tag is created). Same model and submission as
`backend-freeze-v2` (D86); adds the macro rejection record and the macro path scenario (D87, D88), which change no file below. Last verified pipeline commit: f5c8f62
(`make verify` on a fresh clone, all compared files byte-identical, `outputs/verify_report.json`).

From here on the dashboard reads these outputs and nothing else. It does not change them. Any backend change
(cleaning, models, scenarios, generated outputs) needs a new decision entry in `docs/DECISIONS.md`, a new
version of this file and a new tag. `tests/test_freeze.py` fails if any file below changes; files that a fresh
clone does not rebuild (`outputs/verify_report.json`, `outputs/number_audit.json`) are skipped when absent.
Rerunning `make verify` rewrites `outputs/verify_report.json`, so it changes the frozen md5 for that file.

67 files (submission.csv, every file in outputs/ and outputs/dashboard/):

| File | md5 |
|---|---|
| `submission.csv` | `dd0ebcaf61467caf096df90b4cc63906` |
| `outputs/ablation.parquet` | `02dbe444fdcfff1c502dfca12dd77062` |
| `outputs/aggregate_interval_ratios.parquet` | `4e618cbc9bc19aeb88943c885e8c7d9e` |
| `outputs/anomaly_register.parquet` | `2bd38e62b3a6022b8b6470629f37e56a` |
| `outputs/audit_log.parquet` | `0bcac0d56e3e69f2e058bc96d1fd989c` |
| `outputs/backtest_aggregate_scores.parquet` | `82815c81a864af07156e4b3a9e4c6e21` |
| `outputs/backtest_aggregates.parquet` | `573a0b0ff9dec946e41f73d0cdf95757` |
| `outputs/backtest_coldstart.parquet` | `ae2961e7d7192d675e4b9eb3f17d5abd` |
| `outputs/backtest_metrics.parquet` | `f0689d53571669f19cf785170b8d2abe` |
| `outputs/backtest_predictions.parquet` | `443d9877605d97deed2b041fed561f65` |
| `outputs/backtest_segments.parquet` | `48389992b73975f768f20870cfc789e3` |
| `outputs/customer_map.csv` | `57335c13ea1c3eb713d3f8420f133cb9` |
| `outputs/data_quality_report.json` | `6cf0231a069c5bca39373a759f4aed4b` |
| `outputs/dormant_series.parquet` | `e066a2e80762c7a5a5460f78b27a91e0` |
| `outputs/drivers_summary.json` | `1162bd2d4278bd46822ccb777ab565c4` |
| `outputs/ev_shift.parquet` | `d6e05c6b3c23fff5fd8e10ef6b8586a8` |
| `outputs/ev_switch.json` | `27c41ae2e1d0d36fc3ead2b2d9034fd1` |
| `outputs/ev_switch_family_test.parquet` | `655340ebc11f8a7ede949a9665f266fc` |
| `outputs/ev_switch_sensitivity.parquet` | `15849823afe87a17d5232d3a6fea269d` |
| `outputs/ev_switch_thresholds.parquet` | `474ec822b48e3891ac8bb4905cef909b` |
| `outputs/ev_switch_versions.parquet` | `09dfa4b81473df7662db01b8baf4b3f7` |
| `outputs/event_effects.parquet` | `aa0f0dd76f6cc331d4a11ea3167d2381` |
| `outputs/exception_headline.parquet` | `0d814d96ca08e6a085d112134e208dc3` |
| `outputs/exception_list.parquet` | `86272df33569359b3aa54f24e8ffc090` |
| `outputs/family_growth.parquet` | `4cff546febf7d98780c930160e5f1526` |
| `outputs/feature_importance.parquet` | `3f7fd3ed911270ef0b1407bae7bff35e` |
| `outputs/forecast_checks.json` | `63d08e4b78397fabaa7ca6cc5cd7ccda` |
| `outputs/forecast_full.parquet` | `e045a7f429f1e7238cc3db295211b2d6` |
| `outputs/forecast_hierarchy.parquet` | `93368d86bccb550f17a76c2fc3bfb763` |
| `outputs/forecast_sanity.json` | `4718f9035d3a970f9bd858d2a3a15523` |
| `outputs/insights.json` | `7a244e57bc94a69a4d7c9b67dd1e8205` |
| `outputs/interval_calibration.json` | `60c550ab488d799c426118c9fa9942ea` |
| `outputs/interval_top_decile.parquet` | `bc8d0cf157eb48f46fda15bed155a09f` |
| `outputs/launch_replacement_backtest.parquet` | `ce9be85259d04a25c22b1c75a41b19b2` |
| `outputs/leadlag_long.parquet` | `2a76202352aeee9a21252b33f7c8d966` |
| `outputs/leadlag_table.parquet` | `9b2244675fe0de800e5ee95c1abc582d` |
| `outputs/level_error_by_aggregate.parquet` | `ea1a3900fc20277211c9879295c280b8` |
| `outputs/level_model_origins.parquet` | `9206cbc79a752064ebf0c403163e568a` |
| `outputs/level_model_test.parquet` | `79ff77619c17e98ab035156155101cb0` |
| `outputs/lifecycle_params.json` | `4ea824676d7f47accc9a693aa6943810` |
| `outputs/number_audit.json` | `ee89436aa464ef34b1b21b725fe3feed` |
| `outputs/order_cycles.parquet` | `8e65d288aaef4e0fc38d97947c4debc9` |
| `outputs/order_timing.parquet` | `d3de7c74ca833dc2fcb038f0bd7c9fe5` |
| `outputs/price_effects.json` | `5868b49f1fd760532bca0d5162a7f812` |
| `outputs/price_effects_overall.parquet` | `36bb0cd8d35602a2614cdbc3b58e38d2` |
| `outputs/price_effects_segments.parquet` | `0109c30a5b49c84abea2f514db86bed6` |
| `outputs/price_pullforward.parquet` | `b4d175ff16042ba80b4a74f5c0050310` |
| `outputs/quantile_choice.parquet` | `8fe597adf4be83b3f3c441875913b242` |
| `outputs/scorecard.parquet` | `91ef5e2237a3e6c0f26b6e7c7bc2c2e2` |
| `outputs/unconstrained_validation.json` | `da1e62c0434c8bc3f0bd6af3a75bda5d` |
| `outputs/verify_report.json` | `b5f86790b81963d2753e79859ca862ca` |
| `outputs/dashboard/anomaly_summary.parquet` | `19bf5cd714bdca29725d1c9e03508104` |
| `outputs/dashboard/backtest_accuracy.parquet` | `6a568ab00b75b5192b16d6f3109e9ed7` |
| `outputs/dashboard/data_health.parquet` | `bc41e7e1546395f6ce81a44f371dc8d4` |
| `outputs/dashboard/macro_leadlag_heatmap.parquet` | `1fc9ef9f485aca90b9ae0cba5c88e784` |
| `outputs/dashboard/monthly_channel.parquet` | `4024a763a9a2e815231c1b1812183840` |
| `outputs/dashboard/monthly_customer.parquet` | `c9b7a728c22e57d3e22ec724d30a0280` |
| `outputs/dashboard/monthly_family.parquet` | `d2f504deebdc986778e336928a1ff06e` |
| `outputs/dashboard/monthly_family_region.parquet` | `af6dd04add20a3c96e9e8a603c32a0c6` |
| `outputs/dashboard/monthly_powertrain.parquet` | `535a60a6a230fc81bf97c5e950c5b371` |
| `outputs/dashboard/monthly_region.parquet` | `54902c02be6bf60b99e7032f99641491` |
| `outputs/dashboard/monthly_total.parquet` | `d25e3280b965007d74676bafd2463c28` |
| `outputs/dashboard/order_timing_family_region.parquet` | `cf55d5d23f298080db8c905ea38d27b6` |
| `outputs/dashboard/p90_demand_exposure.parquet` | `46d24183674c9c43b52d4048ecf315f6` |
| `outputs/dashboard/procurement_plan.parquet` | `b14cffff310fd42bb4cddb16cb271b99` |
| `outputs/dashboard/sku_profile.parquet` | `c572f26ad2737bbcacdc5c4278eea68b` |
| `outputs/dashboard/whatif_support.json` | `e356477101f085df82364b2a7c782df6` |
