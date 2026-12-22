# Shortcuts. Run `make help` for the list.
PY := .venv/bin/python
CLI := $(PY) -m dbrecovery

.PHONY: help install env doctor mongo-start mongo-stop mongo-status mysql-setup data experiment-smoke experiment-quick experiment experiment-resume experiment-merge analyse analyse-smoke lint test test-unit coverage clean

help:            ## show this help
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-14s %s\n", $$1, $$2}'

install:         ## create .venv and install the project + dev/analysis extras
	python3 -m venv .venv
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -e ".[analysis,dev]"

env:             ## create .env with random bench passwords (never overwrites)
	$(CLI) env

doctor:          ## check tools, .env, servers and dataset
	$(CLI) doctor

mongo-start:     ## start the project-local MongoDB replica set (port 27018)
	$(CLI) mongo start

mongo-stop:      ## stop it cleanly
	$(CLI) mongo stop

mongo-status:    ## is it running / primary?
	$(CLI) mongo status

mysql-setup:     ## create bench MySQL accounts (needs MYSQL_ROOT_PASSWORD in .env once)
	$(CLI) mysql setup

data:            ## row counts for every dataset size (needs data/raw/olist_*.csv)
	$(CLI) data summary

ENGINES ?= mysql,mongodb
SIZES ?= 10k,25k,50k,full,scale5x
RUN ?= final

experiment-smoke: ## 1-minute check on the tiny test dataset (no Kaggle data needed)
	rm -rf results/smoke
	$(CLI) experiment run --data-dir tests/fixtures/olist --sizes full --reps 1 --warmup 0 --engines $(ENGINES) --out results/smoke

experiment-quick: ## short real run: 1k orders, 1 repetition (needs data/raw)
	rm -rf results/quick
	$(CLI) experiment run --quick --engines $(ENGINES) --out results/quick

experiment:      ## FULL matrix, all sizes, S1-S3 x 5 runs + warm-up, S4 once (hours) -> results/$(RUN)/raw.csv
	$(CLI) experiment run --engines $(ENGINES) --sizes $(SIZES) --out results/$(RUN)

experiment-resume: ## continue an interrupted full run
	$(CLI) experiment run --engines $(ENGINES) --sizes $(SIZES) --out results/$(RUN) --resume

experiment-merge: ## join per-engine runs: make experiment-merge RUN=final INPUTS="results/final-mongodb results/final-mysql"
	$(CLI) experiment merge --out results/$(RUN) --inputs $(INPUTS) --sizes $(SIZES)

analyse:         ## tables + charts + RESULTS.md for results/$(RUN), and refresh README's Results section
	$(CLI) analyse --run results/$(RUN) --readme

analyse-smoke:   ## same for the smoke run (README untouched)
	$(CLI) analyse --run results/smoke

lint:            ## ruff lint + mypy type check
	.venv/bin/ruff check dbrecovery tests
	.venv/bin/mypy dbrecovery

test-unit:       ## fast tests, no databases needed
	$(PY) -m pytest tests/unit -q

test:            ## all tests (integration tests skip if a DB is down)
	$(PY) -m pytest -q

coverage:        ## all tests with coverage report
	$(PY) -m pytest -q --cov=dbrecovery --cov-report=term-missing

clean:           ## remove caches and backup files (keeps data, .env and DB servers)
	rm -rf .pytest_cache .coverage htmlcov backups
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
