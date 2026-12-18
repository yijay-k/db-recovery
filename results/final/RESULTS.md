# Results: `final`

- Machine: Apple M2, 8.0 GB RAM, macOS 15.3.1
- Servers: MongoDB 8.0.8; MySQL 9.0.0; plan: {'engines': ['mongodb', 'mysql'], 'sizes': ['10k', '25k', '50k', 'full'], 'repetitions': 5, 'warmup': 1, 'corruption': True}
- Rows: 320 in raw.csv, **272 measured** used below (48 warm-up and 0 failed attempts left out)
- Times are mean ± standard deviation over the measured runs. Every table is also in `tables/*.csv`; charts are 300 dpi PNGs in `charts/`.
- To make your own charts: `results.xlsx` has every table on its own sheet, plus every measured repetition (`measured`) and every raw row (`raw`).

## 1. Dataset sizes

| Size | Orders | Rows in all tables |
|---|---|---|
| 10k | 10,000 | 50,220 |
| 25k | 25,000 | 120,039 |
| 50k | 50,000 | 232,982 |
| full | 99,441 | 451,464 |

## 2. Backup time and size (T1, T2, T4)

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

![Backup time vs dataset size (mean ± SD)](charts/backup_time.png)

*Backup time vs dataset size (mean ± SD)*

![Backup size by technique at 99k orders](charts/backup_size.png)

*Backup size by technique at 99k orders*

## 3. Recovery after each failure (S1–S3)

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

![Restore time vs dataset size for each failure and technique (mean ± SD)](charts/restore_time.png)

*Restore time vs dataset size for each failure and technique (mean ± SD)*

## 4. Point-in-time recovery vs full restore (S3)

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

![Records lost after the S3 accident at 99k orders](charts/records_lost.png)

*Records lost after the S3 accident at 99k orders*

## 5. Corrupted backups (S4)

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

## 6. CPU and memory at 99k orders (all sizes in tables/resources.csv)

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

![CPU time and peak memory at 99k orders](charts/resources.png)

*CPU time and peak memory at 99k orders*

## 7. Privileges each step needs

| Engine | Step | Account | Privileges |
|---|---|---|---|
| MySQL | Backup (mysqldump, binlog copy) | bench_backup | on the bench schemas: SELECT, SHOW VIEW, TRIGGER, LOCK TABLES, EVENT; server-wide: RELOAD, REPLICATION CLIENT, REPLICATION SLAVE |
| MySQL | Restore | bench_admin | ALL on the bench schemas only; server-wide: REPLICATION_APPLIER, SESSION_VARIABLES_ADMIN |
| MySQL | Point-in-time replay | bench_admin | same as restore (BINLOG events need REPLICATION_APPLIER, SESSION_VARIABLES_ADMIN) |
| MongoDB | Backup | bench_backup | built-in `backup` role |
| MongoDB | Restore | bench_restore | built-in `restore` role |
| MongoDB | Point-in-time replay | bench_pitr | custom role `benchOplogReplay`: anyAction on anyResource (superuser-equivalent) |
