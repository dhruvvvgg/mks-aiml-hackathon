# Backend freeze v1

Tag: `backend-freeze-v1`. Last verified pipeline commit: 7d88b97 (`make verify` on a fresh clone, all compared files
byte-identical, `outputs/verify_report.json`).

From here on the dashboard reads these outputs and nothing else. It does not change them. Any backend change
(cleaning, models, scenarios, generated outputs) needs a new decision entry in `docs/DECISIONS.md`, a new
version of this file and a new tag. `tests/test_freeze.py` fails if any file below changes; files that a fresh
clone does not rebuild (`outputs/verify_report.json`, `outputs/number_audit.json`) are skipped when absent.
Rerunning `make verify` rewrites `outputs/verify_report.json`, so it changes the frozen md5 for that file.

67 files (submission.csv, every file in outputs/ and outputs/dashboard/):

| File | md5 |
|---|---|
| `submission.csv` | `870807f6af2af9cae95ec643d6c45bb9` |
| `outputs/ablation.parquet` | `7a2a54eb44af6157b948374897827834` |
| `outputs/aggregate_interval_ratios.parquet` | `bea22a246c27c3a3db479f89438952cb` |
| `outputs/anomaly_register.parquet` | `2bd38e62b3a6022b8b6470629f37e56a` |
| `outputs/audit_log.parquet` | `0bcac0d56e3e69f2e058bc96d1fd989c` |
| `outputs/backtest_aggregate_scores.parquet` | `99630c9f8be3f108756f3b55278a5c7d` |
| `outputs/backtest_aggregates.parquet` | `55fcf1b5a25f2fc97906045870d0a51f` |
| `outputs/backtest_coldstart.parquet` | `ae2961e7d7192d675e4b9eb3f17d5abd` |
| `outputs/backtest_metrics.parquet` | `2bf42151e3a6399d189d5eb45e9895f7` |
| `outputs/backtest_predictions.parquet` | `1dd3cce4ee1641e300f0c5a31108b42e` |
| `outputs/backtest_segments.parquet` | `a2c554406cac4e4584145f9d56174506` |
| `outputs/customer_map.csv` | `57335c13ea1c3eb713d3f8420f133cb9` |
| `outputs/data_quality_report.json` | `6cf0231a069c5bca39373a759f4aed4b` |
| `outputs/dormant_series.parquet` | `e066a2e80762c7a5a5460f78b27a91e0` |
| `outputs/drivers_summary.json` | `1162bd2d4278bd46822ccb777ab565c4` |
| `outputs/ev_shift.parquet` | `d6e05c6b3c23fff5fd8e10ef6b8586a8` |
| `outputs/ev_switch.json` | `0c10eb9ff5555dae127f45d1079e63cb` |
| `outputs/ev_switch_family_test.parquet` | `0af625e333c74fdffacb65a3cfae05db` |
| `outputs/ev_switch_sensitivity.parquet` | `737feba3c825e0fc81197c4715cd26e8` |
| `outputs/ev_switch_thresholds.parquet` | `474ec822b48e3891ac8bb4905cef909b` |
| `outputs/ev_switch_versions.parquet` | `b8e26df6a4335452289294fe2dbdfeff` |
| `outputs/event_effects.parquet` | `aa0f0dd76f6cc331d4a11ea3167d2381` |
| `outputs/exception_headline.parquet` | `53de9b639380f3b305882669f2f87e3f` |
| `outputs/exception_list.parquet` | `1b9438048783967e61d550f5c97d7ad5` |
| `outputs/family_growth.parquet` | `4cff546febf7d98780c930160e5f1526` |
| `outputs/feature_importance.parquet` | `98a7074eed550e162a914a3d420d3300` |
| `outputs/forecast_checks.json` | `95cc7175f0afc812a79ccd6a5aacd908` |
| `outputs/forecast_full.parquet` | `69160876930ebccd71a9bfaba5b6ba19` |
| `outputs/forecast_hierarchy.parquet` | `69ba8871991904963c37fc6d346a664f` |
| `outputs/forecast_sanity.json` | `214d8118bc00ae4e64eb5f04c1b3f28c` |
| `outputs/insights.json` | `ac5b1545443a4218f314fb235aabebf5` |
| `outputs/interval_calibration.json` | `f2c348edb9201aa12e1204b13fd485b8` |
| `outputs/interval_top_decile.parquet` | `08430b231d0a0bfe3fd86bad1e0e2a0b` |
| `outputs/launch_replacement_backtest.parquet` | `ce9be85259d04a25c22b1c75a41b19b2` |
| `outputs/leadlag_long.parquet` | `2a76202352aeee9a21252b33f7c8d966` |
| `outputs/leadlag_table.parquet` | `9b2244675fe0de800e5ee95c1abc582d` |
| `outputs/level_error_by_aggregate.parquet` | `ea1a3900fc20277211c9879295c280b8` |
| `outputs/level_model_origins.parquet` | `9206cbc79a752064ebf0c403163e568a` |
| `outputs/level_model_test.parquet` | `79ff77619c17e98ab035156155101cb0` |
| `outputs/lifecycle_params.json` | `4ea824676d7f47accc9a693aa6943810` |
| `outputs/number_audit.json` | `04416de1fb20292c609560e974171694` |
| `outputs/order_cycles.parquet` | `8e65d288aaef4e0fc38d97947c4debc9` |
| `outputs/order_timing.parquet` | `d7f01516b66a063d912f9cd7e2ab45b9` |
| `outputs/price_effects.json` | `5868b49f1fd760532bca0d5162a7f812` |
| `outputs/price_effects_overall.parquet` | `36bb0cd8d35602a2614cdbc3b58e38d2` |
| `outputs/price_effects_segments.parquet` | `0109c30a5b49c84abea2f514db86bed6` |
| `outputs/price_pullforward.parquet` | `b4d175ff16042ba80b4a74f5c0050310` |
| `outputs/quantile_choice.parquet` | `dad70bf970022d1589a23b4f56f7a544` |
| `outputs/scorecard.parquet` | `fd9f64eedcfc36eb2a80343f1cc2d8d4` |
| `outputs/unconstrained_validation.json` | `da1e62c0434c8bc3f0bd6af3a75bda5d` |
| `outputs/verify_report.json` | `78b17e6e66063e0d5ce1a07d263219eb` |
| `outputs/dashboard/anomaly_summary.parquet` | `19bf5cd714bdca29725d1c9e03508104` |
| `outputs/dashboard/backtest_accuracy.parquet` | `2be1ec4304077c53203e5e7a4787d7fa` |
| `outputs/dashboard/data_health.parquet` | `bc41e7e1546395f6ce81a44f371dc8d4` |
| `outputs/dashboard/macro_leadlag_heatmap.parquet` | `1fc9ef9f485aca90b9ae0cba5c88e784` |
| `outputs/dashboard/monthly_channel.parquet` | `e3a1fc3be622c87240d3442d10db27ea` |
| `outputs/dashboard/monthly_customer.parquet` | `01b4eb2e07a9f45186af85253abed2e6` |
| `outputs/dashboard/monthly_family.parquet` | `19dbceb0b4bd245f9273a9ded28745bd` |
| `outputs/dashboard/monthly_family_region.parquet` | `ee1ef1b054e8e5134a1c629d968abe2a` |
| `outputs/dashboard/monthly_powertrain.parquet` | `55386dabfcf4f2a6ae6a9f1f4784d09e` |
| `outputs/dashboard/monthly_region.parquet` | `d7b4be6c61ff44f593a24eec3c1637b6` |
| `outputs/dashboard/monthly_total.parquet` | `ee668dab7ca0fce0e94d0d768bc5faca` |
| `outputs/dashboard/order_timing_family_region.parquet` | `cf55d5d23f298080db8c905ea38d27b6` |
| `outputs/dashboard/p90_demand_exposure.parquet` | `1927e5bebc4a39974cb6bb756a62962c` |
| `outputs/dashboard/procurement_plan.parquet` | `a48fb93f69a55fd674162984fde0e347` |
| `outputs/dashboard/sku_profile.parquet` | `c572f26ad2737bbcacdc5c4278eea68b` |
| `outputs/dashboard/whatif_support.json` | `e356477101f085df82364b2a7c782df6` |
