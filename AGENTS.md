# AGENTS.md: start here (for any AI coding agent)

You are helping someone use this repository. This file has everything you need. It explains what the project is,
how to set it up from zero, how to check each step, how to fix common problems, and the rules you must follow.

**How to use this file:** read all of it, then:
1. Explain the project to the user in plain language (use the [summary](#1-what-this-project-is)).
2. Run `make doctor` (or step 0 below if `.venv` doesn't exist). It shows what's already working.
3. Walk the user through only the [setup steps](#3-setup-step-by-step) that are still failing, one at a time.
   Run each step's **Check** before moving on.
4. Follow the [rules](#7-rules-for-agents) at all times, especially the ones about passwords.

> **Writing the report, not running the code?** You don't need any setup. The results are already in the repo:
> - `HANDOVER.md`: what to use for which part of the report, and the rules for using the numbers.
> - `results/final/RESULTS.md`: every results table (S1–S3: mean ± SD over 5 repetitions, 1 warm-up left out; S4: single runs) with the charts.
> - `results/final/charts/*.png`: the charts, 300 dpi, ready for the report.
> - `results/final/results.xlsx`: every table on its own sheet, plus every measured repetition (`measured`) and
>   every raw row (`raw`). Open it in Excel or Google Sheets to make your own charts.
> - `results/final/tables/*.csv` and `results/final/raw.csv`: the same data as plain CSV.
> - `results/final/environment.json`: machine, server and tool versions, for the test-environment table.
> - `docs/screenshots/*.png`: screenshots of the code running and its results, for the appendix (see "Evidence of execution" in README.md).
>
> Only use numbers that are in these files. If `results/final/` doesn't exist yet, the full run hasn't been pushed.

---

## 1. What this project is
University research code (SEG2102 Database Management Systems) for the report **"A Comparative Study of Backup and
Recovery Techniques in MySQL and MongoDB"**.

The same real dataset (the Kaggle **Olist** Brazilian e-commerce data: customers, sellers, products, orders,
order items, payments) is loaded into **MySQL 9** and **MongoDB 8**. Each database is backed up, damaged on purpose,
and recovered. We measure how long that takes, how big the backups are, how much CPU and memory is used, how much
data is lost, and whether the recovered data is exactly right.

| | Technique | MySQL | MongoDB |
|---|---|---|---|
| T1 | Full logical backup | `mysqldump --single-transaction` | `mongodump` |
| T2 | Compressed backup | `mysqldump \| gzip -6` | `mongodump --gzip` |
| T3 | Point-in-time recovery (PITR) | dump + binary-log backup + filtered replay | dump + oplog backup + `--oplogReplay --oplogLimit` |
| T4 | Partial restore | one table | one collection |

| | Failure scenario |
|---|---|
| S1 | Whole database dropped |
| S2 | One table / collection dropped |
| S3 | 10% of orders accidentally deleted *after* new orders were written (shows the data-loss gap between a full restore and PITR) |
| S4 | Backup file corrupted (truncated or one bit flipped) |

Dataset sizes: 10k, 25k, 50k orders, the full set (~99k orders) and a 5× scale-up (~500k orders, labelled as derived).

**Plain-language pitch for the user:** "This project runs the same disasters on MySQL and MongoDB with the same real
shop data, then measures which one recovers faster, with less data lost, and with the data still exactly right."

### Current status (update this when it changes)
| Part | Status |
|---|---|
| Data loading, both databases | Done, tested |
| Backups and restores T1/T2/T4 + PITR T3, MongoDB | Done, tested against a live server |
| Backups and restores T1–T4, MySQL | Done, unit-tested. Integration tests run only after `make mysql-setup` |
| Integrity checker (completeness, records lost, stale rows) | Done, tested |
| Code audit | Done, see `docs/AUDIT.md` |
| Experiment runner (S1–S4 × sizes × repetitions → CSV) | Done. Unit-tested; live-tested on MongoDB. MySQL part runs after `make mysql-setup` |
| **Full experiment run (`make experiment`)** | **Done.** Both engines, 10k/25k/50k/full, S1–S3 with 5 repetitions + 1 warm-up, S4 once per case, 0 errors: `results/final/` (merged). Per engine: `results/final-mongodb/` (also has scale5x), `results/final-mysql/` |
| Charts / results tables / Excel workbook (`make analyse`) | Done: `results/final/RESULTS.md`, `charts/`, `tables/`, `results.xlsx` |
| Literature notes for the report | In `report-notes/` (students write the final prose) |

---

## 2. What you need (prerequisites)
Tested on **macOS (Apple Silicon)**. Linux works if the tool paths in `.env` are changed.

| Need | How to get it | Check |
|---|---|---|
| Python 3.11+ | `brew install python` | `python3 --version` |
| MySQL 9.x server, running | Official installer from dev.mysql.com (puts tools in `/usr/local/mysql/bin` and asks for a root password during install), **or** `brew install mysql` then `brew services start mysql` (then set `MYSQL_BIN_DIR=/opt/homebrew/bin` in `.env`) | `pgrep -x mysqld` prints a number |
| MongoDB 8 server + database tools | `brew tap mongodb/brew`, then `brew install mongodb-community mongodb-database-tools`. Do **not** start the Homebrew service: this project starts its own server | `ls /opt/homebrew/bin/mongod /opt/homebrew/bin/mongodump` |
| A Kaggle account | kaggle.com (free), needed to download the dataset | — |
| make, gzip | Built into macOS | — |

MongoDB Compass (the GUI) is optional and is only a viewer. Opening Compass does **not** start a database.

---

## 3. Setup, step by step
Run every command from the repository root. Each step is safe to run again.

### Step 0: Install the Python environment
```bash
make install
```
Creates `.venv/` and installs the project with its test and analysis extras.
**Check:** `.venv/bin/python -m dbrecovery --help` prints the command list.

### Step 1: Create the settings file
```bash
make env
```
Creates `.env` from `.env.example` and fills every bench-account password with a random value. It never
overwrites existing values. If `.env` already exists, it only adds missing settings.

**The user must then do one thing themselves:** open `.env` and type their real MySQL root password after
`MYSQL_ROOT_PASSWORD=`. The agent must **never** ask for it in chat or write it anywhere. If the MySQL tools aren't
in `/usr/local/mysql/bin`, they should also set `MYSQL_BIN_DIR`.

**Check:** `make doctor` shows `[OK ] settings (.env)`.

### Step 2: Start MongoDB
```bash
make mongo-start
```
Starts a project-only MongoDB replica set on **port 27018**, with login required. It also creates the accounts
`bench_root`, `bench_admin`, `bench_backup`, `bench_restore` and `bench_pitr`. All data lives in `.runtime/`, so any
other MongoDB on the computer is untouched. It must be a replica set, because point-in-time recovery needs the oplog.

**Check:** `make mongo-status` shows `'running': True, 'primary': True`.
To stop it later, run `make mongo-stop`. Never kill it or move `.runtime/` while it runs.

### Step 3: Create the MySQL accounts (once)
```bash
make mysql-setup
```
Uses the root password from `.env` once. It creates `bench_admin` (owns only `shopdb_bench` and `shopdb_test`)
and `bench_backup` (read-only plus binary-log access), checks that binary logging is ON in ROW format, and logs in as
each account to prove it works.

**Check:** `make doctor` shows `[OK ] MySQL`.

### Step 4: Add the dataset (the user must do this)
The user downloads **"Brazilian E-Commerce Public Dataset by Olist"** from
https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce (it needs their Kaggle login, about 45 MB). They unzip it
so the `olist_*.csv` files sit **directly** in `data/raw/`, for example `data/raw/olist_orders_dataset.csv`.
```bash
make data
```
**Check:** this prints a table of sizes (10k … scale5x), each with `0` FK errors.

### Step 5: Check everything
```bash
make doctor
```
Every line should be `[OK ]`. Each `[FAIL]` line says what to do. Then run the tests:
```bash
make test
```
**Check:** all tests pass and nothing is skipped. Tests that need a database skip if it isn't ready, and the skip
reason says why.

---

## 4. Everyday commands
| Command | What it does |
|---|---|
| `make help` | List all commands |
| `make doctor` | Health check of tools, `.env`, both servers and the dataset |
| `make mongo-start` / `mongo-stop` / `mongo-status` | Manage the project's MongoDB |
| `make mysql-setup` | (Re)create the MySQL bench accounts |
| `make data` | Dataset row counts per size |
| `make experiment-smoke` | 1-minute run of every case on the tiny test dataset (no Kaggle data needed) |
| `make experiment-quick` | 1k orders, 1 run: real dry run |
| `make analyse` | Tables, charts and RESULTS.md for `results/$(RUN)`; refreshes README's Results section |
| `make experiment` / `experiment-resume` | Full matrix (hours) → `results/final/raw.csv`; resume skips finished cases. `ENGINES=mongodb` runs one DB |
| `make experiment-merge RUN=final INPUTS="a b"` | Join per-engine runs (e.g. `results/final-mongodb`, `results/final-mysql`) into one folder for `make analyse` |
| `make lint` | Lint (ruff) + type check (mypy) |
| `make test-unit` | Fast tests, no databases needed |
| `make test` | All tests (integration tests use the separate `shopdb_test` database) |
| `make coverage` | Tests with a coverage report (target ≥ 80%) |
| `make clean` | Delete caches and `backups/` (keeps `.env`, data and servers) |

Everything also works as `.venv/bin/python -m dbrecovery <command>`. Add `-v` for full error details.

**Viewing the data:** MongoDB Compass with
`mongodb://127.0.0.1:27018/?directConnection=true`, user `bench_admin`, the `MONGO_BENCH_PASSWORD` from `.env`,
and authentication database `admin`. For MySQL, use any client on `127.0.0.1:3306` as `bench_admin` with
`MYSQL_BENCH_PASSWORD`.

---

## 5. Troubleshooting
| Symptom | Cause | Fix |
|---|---|---|
| Compass: `ECONNREFUSED 127.0.0.1:27018` | The project's MongoDB isn't running | `make mongo-start` |
| `Missing setting X` | `.env` missing or incomplete | `make env` |
| `cannot log in as bench_admin` (MySQL) | Accounts not created yet, or `.env` passwords changed | Put the root password in `.env`, then `make mysql-setup` |
| `Access denied for user 'root'` during mysql-setup | Wrong `MYSQL_ROOT_PASSWORD` | The user fixes it in `.env` |
| `log_bin is OFF` / `binlog_format ... requires ROW` | Server config | The user enables `log-bin` / `binlog_format=ROW` in their MySQL config and restarts MySQL (defaults in MySQL 8+ are already fine) |
| `Port 27018 is used by another mongod` | Some other MongoDB is on that port | Stop it, or change `MONGO_PORT` in `.env` |
| `N Olist CSVs missing from data/raw` | Dataset not downloaded or unzipped into a subfolder | Move the `olist_*.csv` files directly into `data/raw/` |
| `Refusing to use database ...` | `MYSQL_DATABASE`/`MONGO_DATABASE` changed | Only `shopdb_bench` / `shopdb_test` are allowed (safety guard) |
| `Refusing to replay: events for other databases` | Safety check in MySQL PITR | Expected protection. Don't bypass it; report it to the user |
| `Expected one mysqld process` | MySQL not running, or two instances | Start MySQL (System Settings → MySQL, or `brew services start mysql`) |
| `N cases failed in a row - stopping` (experiment) | A server went down or the disk is full | Read `results/<run>/run.log` and the `error` column, fix the cause, then `make experiment-resume` |
| `results/<run> already has results` | Re-running into the same folder | `make experiment-resume` to continue it, or pick another `RUN=name` |
| MongoDB won't start after a crash | Unclean shutdown | Run `make mongo-start` again (the journal recovers it). Check `.runtime/mongo-logs/mongod.log` |

---

## 6. Code map
```
dbrecovery/
  config.py            settings from .env (frozen dataclasses); database-name allow-list
  envfile.py           creates/completes .env (make env)
  cli.py, __main__.py  python -m dbrecovery {env, doctor, mongo, mysql, data, experiment, analyse}
  data/schema.py       SINGLE SOURCE OF TRUTH: entities and columns shared by both databases
  data/olist.py        Olist CSV loader, deterministic subsets, 5x scale-up
  data/tables.py       immutable Tables, group_by_order, foreign-key checker
  data/document_model.py  rows <-> MongoDB documents (items + payments embedded in orders)
  engines/mysql/       client (load/snapshot/binlog position), backup (dump, binlog backup),
                       restore (dump replay, safe PITR), setup (accounts), schema.sql
  engines/mongo/       client, backup (dump, oplog), restore (restore, oplog replay),
                       server (start/stop/accounts), tools
  experiments/         command (CLI: run/merge), base (Engine protocol), runner (matrix, lazy reloads, resume,
                       error rows), cases (S1–S4), workload (S3 writes), mysql_engine/mongo_engine adapters,
                       results (CSV columns), environment (versions), merge (join per-engine runs)
  analysis/            summary (mean ± SD tables), charts (PNG, 300 dpi), report (RESULTS.md, README section),
                       workbook (results.xlsx)
  integrity/           fingerprint (completeness, records lost, stale rows, integrity),
                       manifest (SHA-256 manifests + deliberate corruption for S4)
  util/                proc (runs + measures tool pipelines), secrets (0600 option files),
                       safety (path/env guards)
tests/unit/            no database needed
tests/integration/     live databases; uses shopdb_test; skips if a server is down
tests/fixtures/olist/  tiny Olist-format CSVs for tests
docs/AUDIT.md          audit findings and fixes
report-notes/          notes for the students' report (they write the final text)
```
**Metrics, as measured by `util/proc.py`:**
- `seconds`: wall clock, including fsync of the backup output.
- `client_cpu_seconds`: exact, from OS child accounting.
- `server_cpu_seconds`: `mysqld`/`mongod` CPU, read with `ps` before and after.
- `client_peak_rss_mb`: sampled every 50 ms; empty if the run was too short to sample.

---

## 7. Rules for agents
**Secrets**
- Never ask the user to paste a password, and never print, log, commit or send `.env` or `.runtime/mongo-keyfile`.
  The user types `MYSQL_ROOT_PASSWORD` into `.env` themselves.
- Never pass passwords as command-line arguments. Use `dbrecovery/util/secrets.py` option files.

**Safety**
- Only touch the databases `shopdb_bench` / `shopdb_test` (enforced in `config.py`). Never touch the user's other
  databases, never purge MySQL binary logs, never change server-wide settings.
- MySQL PITR must replay **local** binlog copies (`mysqlbinlog --database` is ignored for remote reads), and the
  foreign-database check must stay.
- Never move or delete `.runtime/` while MongoDB is running (`make mongo-stop` first). Moving it once crashed the
  server.
- Deletes and deliberate corruption only happen inside `backups/` or the temp folder (`util/safety.py`).
- Don't push to GitHub or publish anything without the user's explicit OK.

**Code**
- Keep both databases symmetric: schema changes go in `data/schema.py` first.
- Immutable data: return new objects, never mutate inputs.
- Subprocesses: argument lists only, with timeouts, through `util/proc.run_pipeline`.
- Tests first (pytest), keep coverage ≥ 80%, keep files under 400 lines.
- Update the **Current status** table above when you finish a part.

**The report**
- The assessment's Turnitin check counts AI-generated text. Give the students notes, numbers, tables and charts,
  and let them write the final report prose themselves.
