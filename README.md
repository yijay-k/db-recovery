# db-recovery

**A Comparative Study of Backup and Recovery Techniques in MySQL and MongoDB.**
This is the experiment code for the SEG2102 DBMS group assessment.

The same real dataset (Kaggle **Olist** Brazilian e-commerce) is loaded into **MySQL 9.0** and **MongoDB 8.0**.
Both are backed up, damaged on purpose, and recovered. The experiment measures time, size, CPU, memory, data loss
and integrity.

| | Technique | MySQL | MongoDB |
|---|---|---|---|
| T1 | Full logical backup | `mysqldump --single-transaction` | `mongodump` |
| T2 | Compressed backup | `mysqldump \| gzip -6` | `mongodump --gzip` |
| T3 | Point-in-time recovery | dump + binary-log backup + filtered replay | dump + oplog backup + `--oplogReplay --oplogLimit` |
| T4 | Partial restore | one table | one collection |

The failure scenarios are:
- S1: drop the whole database.
- S2: drop one table or collection.
- S3: accidentally delete 10% of orders after new writes.
- S4: a corrupted backup (truncated or bit-flipped).

## Methodology flow

<p align="center">
  <img src="docs/methodology-flow.png" alt="Methodology flowchart: prepare the Olist data, load it into MySQL and MongoDB, fingerprint it, back it up with a least-privilege user, save SHA-256 checksums, inject a failure, check the checksum, restore, fingerprint again, compare and repeat five times" width="420">
</p>

1. Download the Olist dataset, clean it and build the dataset sizes (10k / 25k / 50k / full / 5×).
2. Load the same data into MySQL (6 tables) and MongoDB (4 collections, with order items and payments embedded in
   each order).
3. Take a fingerprint of the data before anything goes wrong.
4. Back up with the least-privilege backup user (T1 to T4) and save a SHA-256 checksum of every backup file.
5. Inject one failure (S1 to S4).
6. Check the backup's checksum. A corrupted backup is recorded as detected and is not restored.
7. Restore (full restore, point-in-time replay or partial restore) and take a second fingerprint.
8. Compare the two fingerprints for RTO, RPO, completeness and integrity, then repeat five times.

This is Fig. 1 in the report.

---

## How to run

You need macOS with MySQL 9.x at `/usr/local/mysql/bin`, `brew install mongodb-community mongodb-database-tools`,
and Python 3.11+.

### 1. Install
```bash
make install
```
Then create your settings file (random passwords for all the bench accounts; never overwrites anything):
```bash
make env
```
Open `.env` and type your real MySQL root password after `MYSQL_ROOT_PASSWORD=`. It's only used once, in step 3.

> Writing the report? [HANDOVER.md](HANDOVER.md) lists every result, table and chart.
>
> Using an AI coding agent? Point it at [AGENTS.md](AGENTS.md). That file has everything it needs to explain the
> project and walk you through setup.

### 2. Start MongoDB
```bash
make mongo-start
```
This starts a project-only replica set on port 27018 with login required, and creates its accounts. Data lives in
`.runtime/`, so any other MongoDB on your Mac is untouched. To look at the data in **Compass**, connect to
`mongodb://127.0.0.1:27018/?directConnection=true` with user `bench_admin`, the password from `.env`, and
authentication database `admin`.

### 3. Set up the MySQL accounts (once)
```bash
make mysql-setup
```
This creates `bench_admin` and `bench_backup`, which can only touch `shopdb_bench` and `shopdb_test`. It also
checks that binary logging is on and in ROW format.

### 4. Add the dataset
Download *Brazilian E-Commerce Public Dataset by Olist* from Kaggle
(https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) and unzip the `olist_*.csv` files into `data/raw/`.
```bash
make data
```
This prints the row counts for 10k / 25k / 50k / full / 5× sizes.

### 5. Check everything
```bash
make doctor
```
Every line should say `[OK ]`. A `[FAIL]` line tells you what to do.

### 6. Test
```bash
make test
```
Unit tests need no database. Integration tests use the separate `shopdb_test` database and skip if a server is
down.

Stop MongoDB with `make mongo-stop`. Run `make help` to list all commands.

### 7. Run the experiment
```bash
make run          # all sizes (10k, 25k, 50k, full, 5x), 1 warm-up + 5 repetitions, both databases
make run-fast     # same without the slow 5x size
make run-quick    # 2-minute smoke test on 1k orders, written to results/smoke/ (not committed)
```
Every measured step becomes one row in `results/raw_results.csv`. A repetition is written only once it has fully
finished, so you can stop with Ctrl-C at any time and run the same command again: it skips what's done and retries
anything in `results/failed_reps.csv`. Keep the laptop plugged in, awake and otherwise idle while it runs.

### 8. Tables and charts
```bash
make analyse
```
Writes `results/summary.csv` (n, mean, SD for every step), `results/tables.md` (report tables, mean ± SD) and
`charts/fig*.png`. Warm-up rows are left out.

### 9. Share with the group
```bash
make share        # commits results/ and charts/ and pushes them to main
```
`make experiment` does doctor + run + analyse in one go. See [HANDOVER.md](HANDOVER.md) for what each output is
for in the report.

---

## Layout
```
dbrecovery/
  config.py              settings from .env (frozen dataclasses, database-name allow-list)
  cli.py, __main__.py    python -m dbrecovery {doctor, mongo, mysql, data, run, analyse}
  data/                  schema (single source of truth), Olist loader, Tables, MongoDB document model
  engines/mysql/         client (load/snapshot), backup, restore (+ PITR), setup (accounts), schema.sql
  engines/mongo/         client, backup (+ oplog), restore (+ replay), server (start/stop/accounts), tools
  integrity/             fingerprint (completeness, RPO, integrity), manifest (SHA-256 + corruption)
  util/                  proc (measured tool runs), secrets (option files), safety (path/env guards)
  experiment/            runner (S1-S4 x sizes x reps), engine adapters, S3 workload, raw results CSV
  analysis/              mean/SD summary, report tables, charts
results/                 raw_results.csv, summary.csv, tables.md (see results/README.md)
charts/                  figures for the report
tests/unit, tests/integration, tests/fixtures/olist
report-notes/            notes for the human-written report
```
The code is organised by **database engine**, so each engine's backup, restore and data access sit together. Both
engines share one schema, one integrity checker and one measurement harness, so they're always compared the same
way.

## What the metrics mean
- **seconds**: wall-clock time, including `fsync` of the backup files. A backup only counts once it's on disk.
- **client_cpu_seconds**: CPU used by the tool processes (mysqldump, mongorestore, gzip...). This is exact, from
  the operating system's per-child accounting.
- **server_cpu_seconds**: CPU used by `mysqld` / `mongod` during the step, read from `ps` before and after.
  Report it next to client CPU: MongoDB's tools do work client-side that MySQL does inside the server.
- **client_peak_rss_mb**: peak memory of the tool processes, sampled every 50 ms. It is empty if the step was too
  short to sample.
- **completeness / records lost / stale rows / integrity_ok**: from comparing the state before the failure with the
  state after recovery.

## Known limitations (state these in the report)
- The tool defaults differ. mongodump/mongorestore handle 4 collections in parallel; the mysql client is
  single-threaded.
- `mysqldump --source-data` briefly takes a server-wide read lock, so experiments run on an idle server.
- `mongodump --db` isn't a point-in-time snapshot under concurrent writes. Base backups are taken while the
  database is quiet.
- The 5× scale-up repeats rows with new IDs, so its compression ratios are optimistic.
- Restore times are measured with a warm operating-system file cache.
- MongoDB oplog replay needs an account with unlimited rights (`anyAction`). This is a real least-privilege gap.
