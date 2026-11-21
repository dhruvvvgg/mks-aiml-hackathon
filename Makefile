PY ?= python3
export PYTHONPATH := src

.PHONY: setup pipeline clean-data anomalies features backtest forecast test all clean report verify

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
