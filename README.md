# db-recovery

**A Comparative Study of Backup and Recovery Techniques in MySQL and MongoDB.**
This is the experiment code for the SEG2102 DBMS group assessment.

The same real dataset (Kaggle **Olist** Brazilian e-commerce) is loaded into **MySQL 9.0** and **MongoDB 8.0**.
Both are backed up, damaged on purpose, and recovered. The experiment measures time, size, CPU, memory, data loss
and integrity.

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
  <img src="docs/methodology-flow.png" alt="Methodology flowchart: prepare the Olist data, load it into MySQL and MongoDB, fingerprint it, back it up with a least-privilege user, inject a failure, check the SHA-256 checksum in S4, restore, fingerprint again, compare, then repeat S1 to S3 five times after a warm-up and run each S4 case once" width="420">
</p>

1. Download the Olist dataset, clean it and build the dataset sizes. The final MySQL vs MongoDB
   comparison uses 10k / 25k / 50k / full. The 5× scale-up was only run on MongoDB (`results/final-mongodb/`).
2. Load the same data into MySQL (6 tables) and MongoDB (4 collections, with order items and payments embedded in
   each order).
3. Take a fingerprint of the data before anything goes wrong.
4. Back up with the least-privilege backup user (T1 to T4).
5. Inject one failure (S1 to S4). For S4, a SHA-256 checksum of the backup is saved first, then the backup is
   corrupted and the database is dropped.
6. In S4 only, check the backup against its checksum and record whether the corruption was detected. The restore is
   still attempted, to see what the restore tool does with a damaged backup.
7. Restore (full restore, point-in-time replay or partial restore) and take a second fingerprint.
8. Compare the two fingerprints for RTO, RPO, completeness and integrity. S1 to S3 have 1 warm-up run (left out) and
   5 measured runs per dataset size. Each S4 case (T1 or T2, truncated or bit-flipped) runs once per dataset size.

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
make experiment           # the full matrix: every size, S1-S3 x (1 warm-up + 5 runs), S4 once. Takes hours.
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
| S4 | backup truncated or one bit flipped (T1 and T2), database lost | SHA-256 check, then a restore attempted anyway | once per backup type and damage type |

### 8. Turn the results into tables and charts
```bash
make analyse              # results/final -> RESULTS.md, tables/*.csv, charts/*.png, and the Results section below
make analyse-smoke        # same for the smoke run (README untouched)
```
Each table is also a CSV in `results/<run>/tables/` (opens in Excel), and each chart is a 300 dpi PNG in
`results/<run>/charts/` sized for the IEEE template. Warm-up runs and failed attempts are left out
automatically; times are mean ± standard deviation over the measured runs (5 per S1–S3 case; T1 backup times
have n = 15 because S1, S2 and S3 each take a T1 backup). S4 cases have a single run.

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

## Evidence of execution

Screenshots of the code running on the test machine (Apple M2, macOS 15.3.1, MySQL 9.0.0, MongoDB 8.0.8),
taken on 21 Dec 2026 with `bash scripts/evidence.sh`, which runs each step below in turn. The numbers match
`results/final/` and the report.

| # | Step | Command |
|---|---|---|
| 1 | Environment check: tools, settings, both servers and the dataset are ready | `make doctor` |
| 2 | Unit tests: 129 passed | `make test-unit` |
| 3 | Live run of every failure scenario on MySQL and MongoDB (1k orders, 0 failed) | `make experiment-quick` |
| 4 | Last lines of the full runs used in the report (18 Dec 2026) | `tail results/final-*/run.log` |
| 5 | Results rebuilt from the raw data: PITR loses 0 records, a full restore loses 624 | `make analyse RUN=final` |

**1. Environment check**

![make doctor](docs/screenshots/01-environment-check.png)

**2. Unit tests**

![make test-unit](docs/screenshots/02-unit-tests.png)

**3. Live run on both databases**

![make experiment-quick](docs/screenshots/03-live-run-both-databases.png)

**4. Full experiment runs used in the report**

![run logs](docs/screenshots/04-full-run-logs.png)

**5. Results rebuilt from the raw data**

![make analyse](docs/screenshots/05-results-from-raw-data.png)

**Charts produced by the run** (`results/final/charts/`, 300 dpi):

| Backup time | Backup size |
|---|---|
| ![](results/final/charts/backup_time.png) | ![](results/final/charts/backup_size.png) |
| **Restore time** | **Records lost (full restore vs PITR)** |
| ![](results/final/charts/restore_time.png) | ![](results/final/charts/records_lost.png) |
| **CPU and memory** | |
| ![](results/final/charts/resources.png) | |

---

## Results
<!-- RESULTS:START -->
_Generated by `make analyse` from `results/final/raw.csv`. Do not edit by hand._

## Results: `final`

- Machine: Apple M2, 8.0 GB RAM, macOS 15.3.1
- Servers: MongoDB 8.0.8; MySQL 9.0.0; plan: {'engines': ['mongodb', 'mysql'], 'sizes': ['10k', '25k', '50k', 'full'], 'repetitions': 5, 'warmup': 1, 'corruption': True}
- Rows: 320 in raw.csv, **272 measured** used below (48 warm-up and 0 failed attempts left out)
- Times are mean ± standard deviation over the measured runs. Every table is also in `results/final/tables/*.csv`; charts are 300 dpi PNGs in `results/final/charts/`.
- To make your own charts: `results.xlsx` has every table on its own sheet, plus every measured repetition (`measured`) and every raw row (`raw`).

### 1. Dataset sizes

| Size | Orders | Rows in all tables |
|---|---|---|
| 10k | 10,000 | 50,220 |
| 25k | 25,000 | 120,039 |
| 50k | 50,000 | 232,982 |
| full | 99,441 | 451,464 |

### 2. Backup time and size (T1, T2, T4)

| Engine | Size | Technique | Backup time (s) | Backup size (MB) | Compression ratio | n |
|---|---|---|---|---|---|---|
| MySQL | 10k | T1 full dump | 0.15 ± 0.03 | 5.80 | – | 15 |
| MySQL | 10k | T2 gzip dump | 0.31 ± 0.07 | 2.39 | 2.43 | 5 |
| MySQL | 10k | T4 single table | 0.10 ± 0.03 | 0.52 | – | 5 |
| MongoDB | 10k | T1 full dump | 0.08 ± 0.01 | 9.22 | – | 15 |
| MongoDB | 10k | T2 gzip dump | 0.18 ± 0.00 | 2.24 | 4.11 | 5 |
| MongoDB | 10k | T4 single table | 0.04 ± 0.00 | 1.31 | – | 5 |
| MySQL | 25k | T1 full dump | 0.21 ± 0.07 | 14.10 | – | 15 |
| MySQL | 25k | T2 gzip dump | 0.48 ± 0.03 | 5.78 | 2.44 | 5 |
| MySQL | 25k | T4 single table | 0.07 ± 0.00 | 1.03 | – | 5 |
| MongoDB | 25k | T1 full dump | 0.14 ± 0.03 | 22.16 | – | 15 |
| MongoDB | 25k | T2 gzip dump | 0.34 ± 0.03 | 5.41 | 4.10 | 5 |
| MongoDB | 25k | T4 single table | 0.05 ± 0.02 | 2.63 | – | 5 |
| MySQL | 50k | T1 full dump | 0.30 ± 0.04 | 27.67 | – | 15 |
| MySQL | 50k | T2 gzip dump | 0.89 ± 0.07 | 11.30 | 2.45 | 5 |
| MySQL | 50k | T4 single table | 0.08 ± 0.00 | 1.66 | – | 5 |
| MongoDB | 50k | T1 full dump | 0.23 ± 0.03 | 43.08 | – | 15 |
| MongoDB | 50k | T2 gzip dump | 0.64 ± 0.04 | 10.55 | 4.08 | 5 |
| MongoDB | 50k | T4 single table | 0.18 ± 0.18 | 4.21 | – | 5 |
| MySQL | full | T1 full dump | 0.60 ± 0.13 | 54.14 | – | 15 |
| MySQL | full | T2 gzip dump | 1.93 ± 0.23 | 22.04 | 2.46 | 5 |
| MySQL | full | T4 single table | 0.08 ± 0.00 | 2.55 | – | 5 |
| MongoDB | full | T1 full dump | 0.50 ± 0.19 | 83.53 | – | 15 |
| MongoDB | full | T2 gzip dump | 1.56 ± 0.41 | 20.53 | 4.07 | 5 |
| MongoDB | full | T4 single table | 0.13 ± 0.00 | 6.47 | – | 5 |

![Backup time vs dataset size (mean ± SD)](results/final/charts/backup_time.png)

*Backup time vs dataset size (mean ± SD)*

![Backup size by technique at 99k orders](results/final/charts/backup_size.png)

*Backup size by technique at 99k orders*

### 3. Recovery after each failure (S1–S3)

| Engine | Size | Case | Restore time (s) | Records lost | Stale rows | Completeness (%) | Integrity OK |
|---|---|---|---|---|---|---|---|
| MySQL | 10k | S1-T1 | 0.63 ± 0.10 | 0 | 0 | 100.00 | 5/5 |
| MySQL | 10k | S1-T2 | 0.56 ± 0.08 | 0 | 0 | 100.00 | 5/5 |
| MySQL | 10k | S2-T4 | 0.17 ± 0.07 | 0 | 0 | 100.00 | 5/5 |
| MySQL | 10k | S2-T1 | 0.69 ± 0.29 | 0 | 0 | 100.00 | 5/5 |
| MySQL | 10k | S3-T1 | 0.55 ± 0.09 | 638 | 100 | 98.75 | 0/5 |
| MySQL | 10k | S3-T3 | 0.66 ± 0.12 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 10k | S1-T1 | 0.44 ± 0.04 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 10k | S1-T2 | 0.42 ± 0.04 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 10k | S2-T4 | 0.13 ± 0.00 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 10k | S2-T1 | 0.40 ± 0.03 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 10k | S3-T1 | 0.43 ± 0.02 | 638 | 100 | 98.75 | 0/5 |
| MongoDB | 10k | S3-T3 | 1.60 ± 0.05 | 0 | 0 | 100.00 | 5/5 |
| MySQL | 25k | S1-T1 | 1.00 ± 0.06 | 0 | 0 | 100.00 | 5/5 |
| MySQL | 25k | S1-T2 | 1.04 ± 0.08 | 0 | 0 | 100.00 | 5/5 |
| MySQL | 25k | S2-T4 | 0.13 ± 0.00 | 0 | 0 | 100.00 | 5/5 |
| MySQL | 25k | S2-T1 | 1.15 ± 0.11 | 0 | 0 | 100.00 | 5/5 |
| MySQL | 25k | S3-T1 | 1.02 ± 0.10 | 638 | 100 | 99.47 | 0/5 |
| MySQL | 25k | S3-T3 | 1.14 ± 0.08 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 25k | S1-T1 | 0.83 ± 0.28 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 25k | S1-T2 | 0.73 ± 0.07 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 25k | S2-T4 | 0.23 ± 0.00 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 25k | S2-T1 | 0.67 ± 0.03 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 25k | S3-T1 | 0.74 ± 0.12 | 638 | 100 | 99.47 | 0/5 |
| MongoDB | 25k | S3-T3 | 1.93 ± 0.18 | 0 | 0 | 100.00 | 5/5 |
| MySQL | 50k | S1-T1 | 1.95 ± 0.09 | 0 | 0 | 100.00 | 5/5 |
| MySQL | 50k | S1-T2 | 1.98 ± 0.28 | 0 | 0 | 100.00 | 5/5 |
| MySQL | 50k | S2-T4 | 0.18 ± 0.00 | 0 | 0 | 100.00 | 5/5 |
| MySQL | 50k | S2-T1 | 1.93 ± 0.07 | 0 | 0 | 100.00 | 5/5 |
| MySQL | 50k | S3-T1 | 1.99 ± 0.11 | 633 | 100 | 99.73 | 0/5 |
| MySQL | 50k | S3-T3 | 2.12 ± 0.11 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 50k | S1-T1 | 1.36 ± 0.25 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 50k | S1-T2 | 1.44 ± 0.35 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 50k | S2-T4 | 0.61 ± 0.49 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 50k | S2-T1 | 1.51 ± 0.45 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 50k | S3-T1 | 1.46 ± 0.45 | 633 | 100 | 99.73 | 0/5 |
| MongoDB | 50k | S3-T3 | 2.94 ± 0.78 | 0 | 0 | 100.00 | 5/5 |
| MySQL | full | S1-T1 | 4.54 ± 1.24 | 0 | 0 | 100.00 | 5/5 |
| MySQL | full | S1-T2 | 4.71 ± 1.04 | 0 | 0 | 100.00 | 5/5 |
| MySQL | full | S2-T4 | 0.25 ± 0.03 | 0 | 0 | 100.00 | 5/5 |
| MySQL | full | S2-T1 | 4.40 ± 0.87 | 0 | 0 | 100.00 | 5/5 |
| MySQL | full | S3-T1 | 4.32 ± 0.59 | 624 | 100 | 99.86 | 0/5 |
| MySQL | full | S3-T3 | 4.47 ± 0.59 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | full | S1-T1 | 5.14 ± 2.70 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | full | S1-T2 | 4.86 ± 1.67 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | full | S2-T4 | 0.53 ± 0.09 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | full | S2-T1 | 6.01 ± 4.80 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | full | S3-T1 | 3.51 ± 1.38 | 624 | 100 | 99.86 | 0/5 |
| MongoDB | full | S3-T3 | 4.92 ± 1.59 | 0 | 0 | 100.00 | 5/5 |

![Restore time vs dataset size for each failure and technique (mean ± SD)](results/final/charts/restore_time.png)

*Restore time vs dataset size for each failure and technique (mean ± SD)*

### 4. Point-in-time recovery vs full restore (S3)

| Engine | Size | Full restore (s) | PITR total (s) | of which replay (s) | Log backup (s) | Log backup (MB) | Lost: full | Lost: PITR | Stale: full | Stale: PITR | PITR exact |
|---|---|---|---|---|---|---|---|---|---|---|---|
| MySQL | 10k | 0.55 | 0.66 | 0.11 | 0.05 | 0.80 | 638 | 0 | 100 | 0 | 5/5 |
| MongoDB | 10k | 0.43 | 1.60 | 1.16 | 0.02 | 0.32 | 638 | 0 | 100 | 0 | 5/5 |
| MySQL | 25k | 1.02 | 1.14 | 0.13 | 0.04 | 2.60 | 638 | 0 | 100 | 0 | 5/5 |
| MongoDB | 25k | 0.74 | 1.93 | 1.20 | 0.02 | 0.52 | 638 | 0 | 100 | 0 | 5/5 |
| MySQL | 50k | 1.99 | 2.12 | 0.14 | 0.05 | 5.73 | 633 | 0 | 100 | 0 | 5/5 |
| MongoDB | 50k | 1.46 | 2.94 | 1.48 | 0.06 | 0.84 | 633 | 0 | 100 | 0 | 5/5 |
| MySQL | full | 4.32 | 4.47 | 0.15 | 0.12 | 11.39 | 624 | 0 | 100 | 0 | 5/5 |
| MongoDB | full | 3.51 | 4.92 | 1.41 | 0.06 | 1.49 | 624 | 0 | 100 | 0 | 5/5 |

![Records lost after the S3 accident at 99k orders](results/final/charts/records_lost.png)

*Records lost after the S3 accident at 99k orders*

### 5. Corrupted backups (S4)

| Engine | Size | Backup | Damage | Detected by SHA-256 | Restore tool reported success | Records lost | Silently changed rows | Completeness (%) | Data exact |
|---|---|---|---|---|---|---|---|---|---|
| MySQL | 10k | T1 full dump | bitflip | Yes | No | 28,869 | 0 | 42.51 | No |
| MySQL | 10k | T1 full dump | truncate | Yes | No | 28,869 | 0 | 42.51 | No |
| MySQL | 10k | T2 gzip dump | bitflip | Yes | No | 28,869 | 0 | 42.51 | No |
| MySQL | 10k | T2 gzip dump | truncate | Yes | No | 28,869 | 0 | 42.51 | No |
| MongoDB | 10k | T1 full dump | bitflip | Yes | Yes | 0 | 1 | 100.00 | No |
| MongoDB | 10k | T1 full dump | truncate | Yes | No | 20,622 | 0 | 58.94 | No |
| MongoDB | 10k | T2 gzip dump | bitflip | Yes | No | 3 | 0 | 99.99 | No |
| MongoDB | 10k | T2 gzip dump | truncate | Yes | No | 18,616 | 0 | 62.93 | No |
| MySQL | 25k | T1 full dump | bitflip | Yes | No | 66,687 | 0 | 44.45 | No |
| MySQL | 25k | T1 full dump | truncate | Yes | No | 66,687 | 0 | 44.45 | No |
| MySQL | 25k | T2 gzip dump | bitflip | Yes | No | 73,271 | 0 | 38.96 | No |
| MySQL | 25k | T2 gzip dump | truncate | Yes | No | 73,271 | 0 | 38.96 | No |
| MongoDB | 25k | T1 full dump | bitflip | Yes | No | 49,282 | 0 | 58.95 | No |
| MongoDB | 25k | T1 full dump | truncate | Yes | No | 46,705 | 0 | 61.09 | No |
| MongoDB | 25k | T2 gzip dump | bitflip | Yes | No | 0 | 1 | 100.00 | No |
| MongoDB | 25k | T2 gzip dump | truncate | Yes | No | 49,672 | 0 | 58.62 | No |
| MySQL | 50k | T1 full dump | bitflip | Yes | Yes | 1 | 0 | 100.00 | No |
| MySQL | 50k | T1 full dump | truncate | Yes | No | 126,353 | 0 | 45.77 | No |
| MySQL | 50k | T2 gzip dump | bitflip | Yes | No | 132,194 | 0 | 43.26 | No |
| MySQL | 50k | T2 gzip dump | truncate | Yes | No | 132,194 | 0 | 43.26 | No |
| MongoDB | 50k | T1 full dump | bitflip | Yes | Yes | 0 | 1 | 100.00 | No |
| MongoDB | 50k | T1 full dump | truncate | Yes | No | 100,407 | 0 | 56.90 | No |
| MongoDB | 50k | T2 gzip dump | bitflip | Yes | No | 87,527 | 0 | 62.43 | No |
| MongoDB | 50k | T2 gzip dump | truncate | Yes | No | 85,380 | 0 | 63.35 | No |
| MySQL | full | T1 full dump | bitflip | Yes | Yes | 0 | 1 | 100.00 | No |
| MySQL | full | T1 full dump | truncate | Yes | No | 233,986 | 0 | 48.17 | No |
| MySQL | full | T2 gzip dump | bitflip | Yes | No | 2 | 6 | 100.00 | No |
| MySQL | full | T2 gzip dump | truncate | Yes | No | 250,446 | 0 | 44.53 | No |
| MongoDB | full | T1 full dump | bitflip | Yes | Yes | 0 | 1 | 100.00 | No |
| MongoDB | full | T1 full dump | truncate | Yes | No | 192,397 | 0 | 57.38 | No |
| MongoDB | full | T2 gzip dump | bitflip | Yes | No | 3 | 0 | 100.00 | No |
| MongoDB | full | T2 gzip dump | truncate | Yes | No | 180,387 | 0 | 60.04 | No |

### 6. CPU and memory at 99k orders (all sizes in tables/resources.csv)

| Engine | Step | Client CPU (s) | Server CPU (s) | Client peak memory (MB) |
|---|---|---|---|---|
| MySQL | S1-T1 restore | 0.77 | 4.23 | 40.29 |
| MySQL | S1-T2 restore | 0.88 | 4.62 | 41.49 |
| MySQL | S2-T1 restore | 0.70 | 4.40 | 39.27 |
| MySQL | S2-T4 restore | 0.03 | 0.20 | 10.46 |
| MySQL | S3-T1 restore | 0.68 | 4.48 | 39.58 |
| MySQL | S3-T3 restore | 0.70 | 4.53 | 39.58 |
| MySQL | T1 backup | 0.48 | 0.31 | 6.50 |
| MySQL | T2 backup | 2.24 | 0.65 | 7.99 |
| MySQL | T4 backup | 0.04 | 0.04 | 5.12 |
| MongoDB | S1-T1 restore | 1.55 | 3.83 | 89.03 |
| MongoDB | S1-T2 restore | 1.17 | 3.22 | 92.99 |
| MongoDB | S2-T1 restore | 1.56 | 3.83 | 93.32 |
| MongoDB | S2-T4 restore | 0.17 | 0.17 | 34.87 |
| MongoDB | S3-T1 restore | 1.42 | 3.47 | 98.88 |
| MongoDB | S3-T3 restore | 1.51 | 3.68 | 98.88 |
| MongoDB | T1 backup | 0.44 | 0.16 | 108.89 |
| MongoDB | T2 backup | 2.19 | 0.18 | 107.23 |
| MongoDB | T4 backup | 0.05 | 0.02 | 17.13 |

![CPU time and peak memory at 99k orders](results/final/charts/resources.png)

*CPU time and peak memory at 99k orders*

### 7. Privileges each step needs

| Engine | Step | Account | Privileges |
|---|---|---|---|
| MySQL | Backup (mysqldump, binlog copy) | bench_backup | on the bench schemas: SELECT, SHOW VIEW, TRIGGER, LOCK TABLES, EVENT; server-wide: RELOAD, REPLICATION CLIENT, REPLICATION SLAVE |
| MySQL | Restore | bench_admin | ALL on the bench schemas only; server-wide: REPLICATION_APPLIER, SESSION_VARIABLES_ADMIN |
| MySQL | Point-in-time replay | bench_admin | same as restore (BINLOG events need REPLICATION_APPLIER, SESSION_VARIABLES_ADMIN) |
| MongoDB | Backup | bench_backup | built-in `backup` role |
| MongoDB | Restore | bench_restore | built-in `restore` role |
| MongoDB | Point-in-time replay | bench_pitr | custom role `benchOplogReplay`: anyAction on anyResource (superuser-equivalent) |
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
- Restore times are measured with a warm operating-system file cache.
- MongoDB oplog replay needs an account with unlimited rights (`anyAction`). This is a real least-privilege gap.
- S2 drops `products`. In MySQL, `order_items` references it, so the drop is only possible with foreign-key checks
  turned off (as an administrator forcing it would). With checks on, MySQL refuses the drop, which is itself a
  protection MongoDB doesn't have.
- Each S4 corruption case (T1 or T2, truncated or bit-flipped) runs once per size (they test detection, not speed).
- Log backups are not like-for-like: `mysqlbinlog` copies whole binary log files (all databases, including events
  after the accident), while the oplog dump is filtered to this database and time window. On an otherwise idle
  server the difference is small, but compare `log_backup_*` with care.
