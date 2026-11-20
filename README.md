# Celeris demand forecasting

Demand forecasting pipeline for Celeris Automobili Industrial: cleans the raw ERP extract,
reconstructs unconstrained demand, analyses drivers and forecasts monthly demand per SKU and
region for November 2026 to May 2028.

## Run

```bash
make setup      # pip install -r requirements.txt (Python 3.13)
make pipeline   # raw CSVs -> data/clean, outputs, submission.csv (about 35 minutes on 4 cores)
make test       # unit, leakage, output and submission tests
make all        # pipeline + test
```

Steps can be run one at a time: `make clean-data`, `make anomalies`, `make features`,
`make backtest`, `make forecast`, `make report` (see `Makefile`).

## Layout

- `data/raw/` the seven input files and the problem statement
- `data/clean/` cleaned tables (generated)
- `outputs/` data-quality report, anomaly register, driver tables, backtest results, forecast
- `src/celeris/` pipeline code
- `tests/` tests
- `docs/` decisions, progress, discovery, data quality, methods, insights, output schemas
- `submission.csv` the forecast in the required format

## Where to start reading

1. `docs/SPRINT1_REPORT.md` what was built and the results
2. `docs/DISCOVERY.md` what the data turned out to be
3. `docs/METHODS.md` how the forecast is made and validated
4. `docs/generated/BACKTEST.md` every backtest table
5. `docs/DECISIONS.md` every decision with its evidence
6. `docs/SCHEMAS.md` columns of every output file
