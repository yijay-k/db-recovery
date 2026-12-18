# db-recovery

**A Comparative Study of Backup and Recovery Techniques in MySQL and MongoDB.**
This is the experiment code for the SEG2102 DBMS group assessment.

The same real dataset (Kaggle **Olist** Brazilian e-commerce) is loaded into **MySQL 9.0** and **MongoDB 8.0**.
Both are backed up, damaged on purpose, and recovered. The experiment measures time, size, CPU, memory, data loss
and integrity.

> **Writing the report, not running the code?** You don't need any setup. The results are already in the repo:
> - `HANDOVER.md`: what to use for which part of the report, and the rules for using the numbers.
> - `results/final/RESULTS.md`: every results table (mean ± SD over 5 repetitions, 1 warm-up left out) with the charts.
> - `results/final/charts/*.png`: the charts, 300 dpi, ready for the report.
> - `results/final/results.xlsx`: every table on its own sheet, plus every measured repetition (`measured`) and
>   every raw row (`raw`). Open it in Excel or Google Sheets to make your own charts.
> - `results/final/tables/*.csv` and `results/final/raw.csv`: the same data as plain CSV.
> - `results/final/environment.json`: machine, server and tool versions, for the test-environment table.
>
> Only use numbers that are in these files. If `results/final/` doesn't exist yet, the full run hasn't been pushed.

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
make experiment-smoke     # about 1 minute, tiny test dataset, no Kaggle data needed
make experiment-quick     # 1k orders, 1 repetition: a real dry run (needs data/raw)
make experiment           # the full matrix: every size x (1 warm-up + 5 runs). Takes hours.
make experiment-resume    # continue the full run after an interruption (already-finished cases are skipped)
```
Add `ENGINES=mongodb` (or `ENGINES=mysql`) to run one database only. To run the two databases at different
times, give each its own folder and join them afterwards (never run both at once: they would slow each other
down and spoil the timings):
```bash
make experiment ENGINES=mongodb RUN=final-mongodb
make experiment ENGINES=mysql RUN=final-mysql
make experiment-merge RUN=final INPUTS="results/final-mongodb results/final-mysql"
make analyse              # tables, charts, results/final/RESULTS.md and the Results section below
```
To resume one of these, repeat the same `ENGINES` and `RUN` with `make experiment-resume`.
The full run writes to `results/final/`:
- `raw.csv`: one row per recovery attempt (columns below)
- `environment.json`: machine, OS, server and tool versions, settings, git commit
- `run.log`: progress and any error details

Leave the laptop plugged in and awake (for example `caffeinate -i make experiment`) and close other heavy apps,
because other load changes the timings.

What each case does:

| Case | Failure | Recovery | Runs |
|---|---|---|---|
| S1-T1 / S1-T2 | whole database dropped | full dump / gzip dump restored | warm-up + 5 |
| S2-T4 / S2-T1 | `products` table/collection dropped | that table only / everything restored | warm-up + 5 |
| S3-T1 and S3-T3 | 200 new orders + 100 status changes after the backup, then 10% of orders deleted | full restore vs full restore + log replay up to the delete (PITR) | warm-up + 5 |
| S4 | backup truncated or one bit flipped (T1 and T2), database lost | SHA-256 check, then a restore attempted anyway | once |

### 8. Turn the results into tables and charts
```bash
make analyse              # results/final -> RESULTS.md, tables/*.csv, charts/*.png, and the Results section below
make analyse-smoke        # same for the smoke run (README untouched)
```
Each table is also a CSV in `results/<run>/tables/` (opens in Excel), and each chart is a 300 dpi PNG in
`results/<run>/charts/` sized for the IEEE template. Warm-up runs and failed attempts are left out
automatically; times are mean ± standard deviation over the 5 measured runs.

| File | Use it for |
|---|---|
| `tables/datasets.csv` | dataset sizes (Data Collection) |
| `tables/backup.csv`, `charts/backup_time.png`, `charts/backup_size.png` | backup time, size, compression ratio |
| `tables/recovery.csv`, `charts/restore_time.png` | restore time (RTO), records lost, completeness, integrity per failure |
| `tables/pitr.csv`, `charts/records_lost.png` | full restore vs point-in-time recovery after the bad delete |
| `tables/corruption.csv` | corrupted-backup detection |
| `tables/resources.csv`, `charts/resources.png` | CPU and memory |
| `tables/privileges.csv` | least-privilege accounts each step needs (access control) |

---

## Results
<!-- RESULTS:START -->
_No results yet._ The full experiment hasn't been run. After `make experiment` finishes, `make analyse` replaces
this section with every table and chart from `results/final/`.
<!-- RESULTS:END -->

---

## Layout
```
dbrecovery/
  config.py              settings from .env (frozen dataclasses, database-name allow-list)
  cli.py, __main__.py    python -m dbrecovery {doctor, mongo, mysql, data, experiment, analyse}
  experiments/           runner (matrix, reloads, resume), cases (S1-S4), workload (S3 writes),
                         mysql_engine / mongo_engine adapters, results (CSV), environment (versions)
  analysis/              summary (mean ± SD tables), charts (PNG), report (RESULTS.md + README section)
  data/                  schema (single source of truth), Olist loader, Tables, MongoDB document model
  engines/mysql/         client (load/snapshot), backup, restore (+ PITR), setup (accounts), schema.sql
  engines/mongo/         client, backup (+ oplog), restore (+ replay), server (start/stop/accounts), tools
  integrity/             fingerprint (completeness, RPO, integrity), manifest (SHA-256 + corruption)
  util/                  proc (measured tool runs), secrets (option files), safety (path/env guards)
tests/unit, tests/integration, tests/fixtures/olist
report-notes/            notes for the human-written report
```
The code is organised by **database engine**, so each engine's backup, restore and data access sit together. Both
engines share one schema, one integrity checker and one measurement harness, so they're always compared the same
way.

## What the metrics mean
Columns in `raw.csv`: `backup_*` for the backup step, `log_backup_*` for copying the binlog/oplog (T3 only),
`restore_*` for the recovery (for T3 this is base restore + replay; `replay_seconds` is the replay part alone),
`restore_ok` (the tool exited cleanly), `corruption_detected` (S4: the SHA-256 manifest caught the damage), and
the outcome columns below. `warmup=True` rows are the discarded warm-up run.
Rows with a non-empty `error` are failed attempts. A resumed run retries them and appends a new row, so analysis
must drop error rows (and warm-up rows) before averaging. Error text can contain local file paths: check it before
publishing `raw.csv`.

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
- S2 drops `products`. In MySQL, `order_items` references it, so the drop is only possible with foreign-key checks
  turned off (as an administrator forcing it would). With checks on, MySQL refuses the drop, which is itself a
  protection MongoDB doesn't have.
- The S4 corruption cases run once per size (they test detection, not speed).
- Log backups are not like-for-like: `mysqlbinlog` copies whole binary log files (all databases, including events
  after the accident), while the oplog dump is filtered to this database and time window. On an otherwise idle
  server the difference is small, but compare `log_backup_*` with care.
