PY ?= python3
export PYTHONPATH := src

.PHONY: experiments setup pipeline clean-data anomalies features backtest forecast test all clean report verify

setup:
	$(PY) -m pip install -r requirements.txt

clean-data:
	$(PY) -m celeris.run clean

anomalies:
	$(PY) -m celeris.run anomalies

features:
	$(PY) -m celeris.run drivers

backtest:
	$(PY) -m celeris.run backtest

forecast:
	$(PY) -m celeris.run forecast

pipeline:
	$(PY) -m celeris.run all

test:
	$(PY) -m pytest -q tests

all: pipeline test

clean:
	rm -rf data/clean/* outputs/*

report:
	$(PY) -m celeris.run report

verify:
	$(PY) -m celeris.verify

# slow (about 1.5 h): reruns every experiment quoted in the docs; not part of `all`
experiments:
	$(PY) -m experiments.run_all

# dashboard: export the frozen outputs to web/public/data, then run or build the static Next.js app
.PHONY: app app-build

app:
	PYTHONPATH=src $(PY) -m export_web && cd web && npm ci && npm run dev

app-build:
	PYTHONPATH=src $(PY) -m export_web && cd web && npm ci && npm run build
