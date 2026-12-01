# Shortcuts. Run `make help` for the list.
PY := .venv/bin/python
CLI := $(PY) -m dbrecovery

.PHONY: help install env doctor mongo-start mongo-stop mongo-status mysql-setup data lint test test-unit coverage clean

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
