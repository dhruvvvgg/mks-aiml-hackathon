# Submission freeze (submission-v2)

Label: `submission-v2` (the dashboard export's freeze tag in `web/public/data/manifest.json`). The macro-conditional forecast
(D89). It supersedes `submission-final` (git tag at cde7677), the earlier non-macro snapshot (D86 to D88). Last verified pipeline commit: 1ad0318
(`make verify` on a fresh clone, all compared files byte-identical, `outputs/verify_report.json`).

From here on the dashboard reads these outputs and nothing else. It does not change them. Any backend change
(cleaning, models, scenarios, generated outputs) needs a new decision entry in `docs/DECISIONS.md`, a new
version of this file and a new tag. `tests/test_freeze.py` fails if any file below changes; files that a fresh
clone does not rebuild (`outputs/verify_report.json`, `outputs/number_audit.json`) are skipped when absent.
Rerunning `make verify` rewrites `outputs/verify_report.json`, so it changes the frozen md5 for that file.

70 files (submission.csv, every file in outputs/ and outputs/dashboard/):

| File | md5 |
|---|---|
| `submission.csv` | `4e9681a9f02911233b3dce3e0ad7440f` |
| `outputs/ablation.parquet` | `b1ef0f53b230b52437f2ce277cf323f0` |
| `outputs/aggregate_interval_ratios.parquet` | `90cfd102e8c793ff5752b869ab0dafdd` |
| `outputs/anomaly_register.parquet` | `2bd38e62b3a6022b8b6470629f37e56a` |
| `outputs/audit_log.parquet` | `0bcac0d56e3e69f2e058bc96d1fd989c` |
| `outputs/backtest_aggregate_scores.parquet` | `46c12d3189c3a4b012508d0839ca8f0f` |
| `outputs/backtest_aggregates.parquet` | `d7765d4c60bf11c00c504e5044df74a8` |
| `outputs/backtest_coldstart.parquet` | `ae2961e7d7192d675e4b9eb3f17d5abd` |
| `outputs/backtest_metrics.parquet` | `1973e2b49cee8e96cb2139c271d831a0` |
| `outputs/backtest_predictions.parquet` | `46a5397a3bfff64305458854b31f30c3` |
| `outputs/backtest_segments.parquet` | `acce98171f6e872cab32ce9a61ae5e99` |
| `outputs/customer_map.csv` | `57335c13ea1c3eb713d3f8420f133cb9` |
| `outputs/data_quality_report.json` | `6cf0231a069c5bca39373a759f4aed4b` |
| `outputs/dormant_series.parquet` | `e066a2e80762c7a5a5460f78b27a91e0` |
| `outputs/drivers_summary.json` | `1162bd2d4278bd46822ccb777ab565c4` |
| `outputs/ev_shift.parquet` | `d6e05c6b3c23fff5fd8e10ef6b8586a8` |
| `outputs/ev_switch.json` | `bfdeea6d8cc2d52867880f9f894ca2f9` |
| `outputs/ev_switch_family_test.parquet` | `94e5fd2c84f61fa7ebc8eda26f1545fe` |
| `outputs/ev_switch_sensitivity.parquet` | `4249b7510c56aac228222be55b3ed163` |
| `outputs/ev_switch_thresholds.parquet` | `474ec822b48e3891ac8bb4905cef909b` |
| `outputs/ev_switch_versions.parquet` | `9accd7f599295bf0712bcc97adcc002e` |
| `outputs/event_effects.parquet` | `aa0f0dd76f6cc331d4a11ea3167d2381` |
| `outputs/exception_headline.parquet` | `7d6499f43857eeb1a51c8a7e8e419c2b` |
| `outputs/exception_list.parquet` | `e53b68642e50a556eff3e6dff1d1f3a0` |
| `outputs/family_growth.parquet` | `4cff546febf7d98780c930160e5f1526` |
| `outputs/feature_importance.parquet` | `3f7fd3ed911270ef0b1407bae7bff35e` |
| `outputs/forecast_checks.json` | `da172c7eb93ccb89a68a92d2e9d5540f` |
| `outputs/forecast_full.parquet` | `533f808a9cdf04651b00e1c2a2d9bbda` |
| `outputs/forecast_hierarchy.parquet` | `05fd4c6ef4df992d0d194d696226f93d` |
| `outputs/forecast_sanity.json` | `223dfb2746700ea91d23a99339516779` |
| `outputs/insights.json` | `9508f254bb92a4040d7844e8e119b25f` |
| `outputs/interval_calibration.json` | `e8dc990c7cec30a1130f015fee0a2160` |
| `outputs/interval_top_decile.parquet` | `1130ecbe02fe4ad3feb9a3983a308299` |
| `outputs/launch_replacement_backtest.parquet` | `ce9be85259d04a25c22b1c75a41b19b2` |
| `outputs/leadlag_long.parquet` | `2a76202352aeee9a21252b33f7c8d966` |
| `outputs/leadlag_table.parquet` | `9b2244675fe0de800e5ee95c1abc582d` |
| `outputs/level_error_by_aggregate.parquet` | `c31e8334472df2825ddae4a05e67c609` |
| `outputs/level_model_origins.parquet` | `9206cbc79a752064ebf0c403163e568a` |
| `outputs/level_model_test.parquet` | `79ff77619c17e98ab035156155101cb0` |
| `outputs/lifecycle_params.json` | `4ea824676d7f47accc9a693aa6943810` |
| `outputs/macro_level.json` | `d73b27c80bc4c106b9e2f171d521ca32` |
| `outputs/macro_level_multipliers.parquet` | `7482c7a41e2b92b4559621eecb9d4c16` |
| `outputs/macro_level_multipliers_backtest.parquet` | `d59fdda3595405aa4ac53546322ea84d` |
| `outputs/number_audit.json` | `610cc9279648573d0c83932d4a0a18b1` |
| `outputs/order_cycles.parquet` | `8e65d288aaef4e0fc38d97947c4debc9` |
| `outputs/order_timing.parquet` | `6d81c080dcf52823afb30a55b7dab35c` |
| `outputs/price_effects.json` | `5868b49f1fd760532bca0d5162a7f812` |
| `outputs/price_effects_overall.parquet` | `36bb0cd8d35602a2614cdbc3b58e38d2` |
| `outputs/price_effects_segments.parquet` | `0109c30a5b49c84abea2f514db86bed6` |
| `outputs/price_pullforward.parquet` | `b4d175ff16042ba80b4a74f5c0050310` |
| `outputs/quantile_choice.parquet` | `16bcfd2ff0473d90dfe95d6e14455cb1` |
| `outputs/scorecard.parquet` | `3ecf398f5e3d31e92eb672241046d0af` |
| `outputs/unconstrained_validation.json` | `da1e62c0434c8bc3f0bd6af3a75bda5d` |
| `outputs/verify_report.json` | `5b9dbcd0c77d769835cd794d79b04d3d` |
| `outputs/dashboard/anomaly_summary.parquet` | `19bf5cd714bdca29725d1c9e03508104` |
| `outputs/dashboard/backtest_accuracy.parquet` | `a875c831ef04dd37445e07b3c15a0619` |
| `outputs/dashboard/data_health.parquet` | `bc41e7e1546395f6ce81a44f371dc8d4` |
| `outputs/dashboard/macro_leadlag_heatmap.parquet` | `1fc9ef9f485aca90b9ae0cba5c88e784` |
| `outputs/dashboard/monthly_channel.parquet` | `b626b347d5d5d84b382b962f139d1e36` |
| `outputs/dashboard/monthly_customer.parquet` | `9e0d697c434d62883f3c67af0d846074` |
| `outputs/dashboard/monthly_family.parquet` | `c977f2d026bb35d6c6cd467122314a6d` |
| `outputs/dashboard/monthly_family_region.parquet` | `d704c456b9696e809e897d8f6a00f878` |
| `outputs/dashboard/monthly_powertrain.parquet` | `19400ae1101cc58097f2139f7c30af8f` |
| `outputs/dashboard/monthly_region.parquet` | `b244eb202fb17868e9dbfbc74cd88bda` |
| `outputs/dashboard/monthly_total.parquet` | `2f9db08269dd686dc63655ca3d6f80c8` |
| `outputs/dashboard/order_timing_family_region.parquet` | `cf55d5d23f298080db8c905ea38d27b6` |
| `outputs/dashboard/p90_demand_exposure.parquet` | `e77bdf64ab8d6bf06594e250ce85d896` |
| `outputs/dashboard/procurement_plan.parquet` | `dd7c20824c8581250b131005e5de6aae` |
| `outputs/dashboard/sku_profile.parquet` | `c572f26ad2737bbcacdc5c4278eea68b` |
| `outputs/dashboard/whatif_support.json` | `e356477101f085df82364b2a7c782df6` |
