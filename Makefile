# Shortcuts. Run `make help` for the list.
PY := .venv/bin/python
CLI := $(PY) -m dbrecovery

.PHONY: help install env doctor mongo-start mongo-stop mongo-status mysql-setup data run run-quick run-fast analyse experiment share lint test test-unit coverage clean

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

run:             ## run the full experiment (all sizes, 1 warm-up + 5 reps); re-run to resume
	$(CLI) run

run-fast:        ## same, without the slow 5x size (10k/25k/50k/full)
	$(CLI) run --sizes 10k 25k 50k full

run-quick:       ## 2-minute smoke test (1k orders, 1 rep) into results/smoke/
	$(CLI) run --sizes 1k --reps 1 --warmup 0 --out results/smoke
	$(CLI) analyse --results results/smoke --charts results/smoke/charts

analyse:         ## mean/SD tables + charts from results/raw_results.csv
	$(CLI) analyse

experiment:      ## everything: doctor, run, analyse
	$(CLI) doctor
	$(CLI) run
	$(CLI) analyse

share:           ## commit results/ and charts/ and push them to GitHub
	git add results/raw_results.csv results/summary.csv results/tables.md results/runs.jsonl charts
	-git add results/failed_reps.csv
	git commit -m "results: experiment run $$(date +%Y-%m-%d)" || echo "nothing new to commit"
	git pull --rebase origin main
	git push origin HEAD:main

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
