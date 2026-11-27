# Celeris demand forecasting

We model how customers create demand (release cycles, plant shutdowns, stockouts) rather than treating 3,068 series as generic time series, and every forecast adjustment traces to a data fix, a business rule or a tested mechanism.

This is a demand forecasting pipeline for Celeris Automobili Industrial: it cleans the raw ERP extract, reconstructs unconstrained demand (what customers asked for, not what was shipped), analyses drivers and forecasts monthly demand per SKU and region for November 2026 to May 2028. On the backtest the final model's row WAPE (weighted absolute percentage error) is 0.2758 against 0.3641 for seasonal naive (repeating last year's month); both figures come from a retrospective backtest with no untouched holdout.

Read next:

- [docs/CASE_STUDY.md](docs/CASE_STUDY.md): one series followed from raw shipments to a planner action
- [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md): the ten-minute walkthrough, generated from stored outputs
- [docs/CRITIQUE_RESPONSE.md](docs/CRITIQUE_RESPONSE.md): how each review point was handled
- [docs/generated/DATA_EVIDENCE.md](docs/generated/DATA_EVIDENCE.md): data checks, target taxonomy, repairs and what was ruled out
- [docs/generated/VALIDATION.md](docs/generated/VALIDATION.md): validation evidence (selection against confirmation, segments, interval width, robustness)
- [docs/generated/PLANNING.md](docs/generated/PLANNING.md): scenarios, planner actions and value at risk

## Run

```bash
make setup      # pip install -r requirements.txt (Python 3.13)
make pipeline   # raw CSVs -> data/clean, outputs, submission.csv
make test       # unit, leakage, output and submission tests
make all        # pipeline + test
```

Steps can be run one at a time: `make clean-data`, `make anomalies`, `make features`,
`make backtest`, `make forecast`, `make report` (see `Makefile`).

## How to use this dashboard

A static web app in `web/` reads the frozen forecast outputs and shows them on one timeline, with the forecast marked at 2026-11. It needs Python 3.13 and Node 20.9 or newer.

```bash
make setup       # Python packages
make app         # export the data to web/public/data, npm ci, then the dev server on http://localhost:3000
make app-build   # the same export, then the production build in web/out
```

![Today page at 1440 px wide](docs/screenshots/today-1440.png)

The rail on the left has four sections:

- **Today**: what to plan next, how far to trust it, and the top actions.
- **History**: data health, demand explorer, anomalies, stockouts and lost sales, lifecycle.
- **Forecast**: forecast and accuracy, lifecycle, P90 demand exposure, what-if scenarios, macro lead and lag.
- **Act**: the exception list and the data downloads.

The five filters (family, SKU, region, channel, customer) are in the address bar, for example `/?family=PTC&region=Asia%20Pacific`. They stay when you move between pages. To share a view, copy the link from the address bar.

More: [docs/DASHBOARD.md](docs/DASHBOARD.md) (view map, data flow, tests, Lighthouse, known limits), [docs/DEPLOY.md](docs/DEPLOY.md) (Vercel settings) and [docs/WALKTHROUGH_DASHBOARD.md](docs/WALKTHROUGH_DASHBOARD.md) (a two-minute click path).

AI coding assistants were used to build this dashboard.

## Layout

- `data/raw/` the seven input files and the problem statement
- `data/clean/` cleaned tables (generated)
- `outputs/` data-quality report, anomaly register, driver tables, backtest results, forecast
- `src/celeris/` pipeline code
- `tests/` tests
- `docs/` decisions, progress, discovery, data quality, methods, insights (planner findings), output schemas
- `submission.csv` the forecast in the required format

## Where to start reading

1. `docs/SPRINT1_REPORT.md` what was built and the results
2. `docs/DISCOVERY.md` what the data turned out to be
3. `docs/METHODS.md` how the forecast is made and validated
   (`docs/INSIGHTS.md` for the planner findings)
4. `docs/generated/BACKTEST.md` every backtest table
5. `docs/DECISIONS.md` every decision with its evidence
6. `docs/SCHEMAS.md` columns of every output file
