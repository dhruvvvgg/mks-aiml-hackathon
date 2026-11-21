# Progress

| Milestone | Status | Notes |
|-----------|--------|-------|
| 1. Setup | done | branch `build/main`, repo-local identity, layout, Makefile, pinned requirements |
| 2. Discovery | done | `docs/DISCOVERY.md` |
| 3. Cleaning pipeline, DQ report, tests | done | `clean.py`, rules T01-T19 and file rules, `outputs/data_quality_report.json`, `outputs/audit_log.parquet`, `docs/DATA_QUALITY.md` (generated) |
| 4. Anomalies and unconstrained demand | done | `anomalies.py`, `cycles.py`; register, order cycles, dormant accounts, event effects; stockout correction validated on hidden months |
| 5. Features and drivers | done | `features.py`, `drivers.py`; lead-lag table with sub-period stability, EV shift, price pull-forward |
| 6. Baselines and backtest harness | done | `backtest.py`, `models.py`, `metrics.py`; 5 rolling origins x 19 months |
| 7. Models and ensemble | done | cycle model, Croston/SBA/TSB, LightGBM L1 + tweedie, family-anchored hybrid; level-model test (`level_test.py`) |
| 8. Intervals, hierarchy, lifecycle, submission | done | calibrated P10/P90, decomposed aggregate intervals, bottom-up hierarchy, launches / EOL / Orion shutdown, `submission.csv`, sanity checks |
| Sprint 1 report | done | `docs/SPRINT1_REPORT.md` |
| Sprint 2: hardening | done | causal reconstruction, clean-subset scoring, `make verify`, ablation, dormant / EV / level / launch / price / Orion work, per-group interval calibration, first-pass tests; `docs/SPRINT2_REPORT.md` |
| Sprint 3: best model | done | scorecard, generative model, equal-weight ensemble, EV plateau switch, ranked exception headline; `docs/SPRINT3_REPORT.md`. Final checks: `make verify` passed on a fresh clone at 012dc89 (make all and every test green, outputs byte-identical); sanity 18/18; submission valid (58,219 rows, keys equal to test.csv, non-negative integers); number audit run and its mismatches fixed; history shows one author, no trailers |
| Sprint 4: close the gaps | done | EV switch sensitivity and switch-off series, order probability and expected-order flag, quantile-source comparison, experiment tables and EXPERIMENTS.md, single price-effect source, dashboard-ready aggregates and per-view insights; `docs/SPRINT4_REPORT.md`. Final checks: `make verify` passed on a fresh clone at 41aa78b (last code commit; later commits change docs only), outputs byte-identical; all tests pass; sanity 18/18; submission valid (58,219 rows, keys equal to test.csv, non-negative integers, no blanks); number audits of every doc run and every flagged figure restated from stored outputs or removed; history shows one author, no trailers |
| Sprint 4b: fix run before review | done | EV switch now lowers EV parts only and the family total falls (D57; the earlier design moved the EV units onto ICE and Universal parts); both switch versions in forecast_full, insights.json and every dashboard monthly table; full number audit of every jury-facing doc ended at zero mismatches and zero unsourced figures (`outputs/number_audit.json`). Checks: `make verify` passed on a fresh clone at 5520860 with byte-identical outputs; 200 tests pass; sanity 18/18; submission valid (58,219 rows, keys equal to test.csv, non-negative integers, no blanks, zero after EOL and before launch); history shows only dhruvvvgg, no trailers |
| 9. Dashboard | not started (next sprint) | inputs and schemas ready: `docs/SCHEMAS.md` |
| 10. Walkthrough, architecture, screenshots | not started (next sprint) | |
| 11. Final verification | partly done | `make verify` (fresh clone, byte compare), number audit of docs and git history check done for sprint 2 |
| 12. Final report | not started | |
