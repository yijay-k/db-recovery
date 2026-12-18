# Results: `final-mongodb`

- Machine: Apple M2, 8.0 GB RAM, macOS 15.3.1
- Servers: MongoDB 8.0.8; plan: {'engines': ['mongodb'], 'sizes': ['10k', '25k', '50k', 'full', 'scale5x'], 'repetitions': 5, 'warmup': 1, 'corruption': True}
- Rows: 200 in raw.csv, **170 measured** used below (30 warm-up and 0 failed attempts left out)
- Times are mean ± standard deviation over the measured runs. Every table is also in `tables/*.csv`; charts are 300 dpi PNGs in `charts/`.
- To make your own charts: `results.xlsx` has every table on its own sheet, plus every measured repetition (`measured`) and every raw row (`raw`).

## 1. Dataset sizes

| Size | Orders | Rows in all tables |
|---|---|---|
| 10k | 10,000 | 50,220 |
| 25k | 25,000 | 120,039 |
| 50k | 50,000 | 232,982 |
| full | 99,441 | 451,464 |
| scale5x | 497,205 | 2,113,136 |

## 2. Backup time and size (T1, T2, T4)

| Engine | Size | Technique | Backup time (s) | Backup size (MB) | Compression ratio | n |
|---|---|---|---|---|---|---|
| MongoDB | 10k | T1 full dump | 0.08 ± 0.01 | 9.22 | – | 15 |
| MongoDB | 10k | T2 gzip dump | 0.18 ± 0.00 | 2.24 | 4.11 | 5 |
| MongoDB | 10k | T4 single table | 0.04 ± 0.00 | 1.31 | – | 5 |
| MongoDB | 25k | T1 full dump | 0.14 ± 0.03 | 22.16 | – | 15 |
| MongoDB | 25k | T2 gzip dump | 0.34 ± 0.03 | 5.41 | 4.10 | 5 |
| MongoDB | 25k | T4 single table | 0.05 ± 0.02 | 2.63 | – | 5 |
| MongoDB | 50k | T1 full dump | 0.23 ± 0.03 | 43.08 | – | 15 |
| MongoDB | 50k | T2 gzip dump | 0.64 ± 0.04 | 10.55 | 4.08 | 5 |
| MongoDB | 50k | T4 single table | 0.18 ± 0.18 | 4.21 | – | 5 |
| MongoDB | full | T1 full dump | 0.50 ± 0.19 | 83.53 | – | 15 |
| MongoDB | full | T2 gzip dump | 1.56 ± 0.41 | 20.53 | 4.07 | 5 |
| MongoDB | full | T4 single table | 0.13 ± 0.00 | 6.47 | – | 5 |
| MongoDB | scale5x | T1 full dump | 2.10 ± 0.62 | 395.20 | – | 15 |
| MongoDB | scale5x | T2 gzip dump | 8.50 ± 5.03 | 97.13 | 4.07 | 5 |
| MongoDB | scale5x | T4 single table | 0.25 ± 0.11 | 6.47 | – | 5 |

![Backup time vs dataset size (mean ± SD)](charts/backup_time.png)

*Backup time vs dataset size (mean ± SD)*

![Backup size by technique at 497k orders](charts/backup_size.png)

*Backup size by technique at 497k orders*

## 3. Recovery after each failure (S1–S3)

| Engine | Size | Case | Restore time (s) | Records lost | Stale rows | Completeness (%) | Integrity OK |
|---|---|---|---|---|---|---|---|
| MongoDB | 10k | S1-T1 | 0.44 ± 0.04 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 10k | S1-T2 | 0.42 ± 0.04 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 10k | S2-T4 | 0.13 ± 0.00 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 10k | S2-T1 | 0.40 ± 0.03 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 10k | S3-T1 | 0.43 ± 0.02 | 638 | 100 | 98.75 | 0/5 |
| MongoDB | 10k | S3-T3 | 1.60 ± 0.05 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 25k | S1-T1 | 0.83 ± 0.28 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 25k | S1-T2 | 0.73 ± 0.07 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 25k | S2-T4 | 0.23 ± 0.00 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 25k | S2-T1 | 0.67 ± 0.03 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 25k | S3-T1 | 0.74 ± 0.12 | 638 | 100 | 99.47 | 0/5 |
| MongoDB | 25k | S3-T3 | 1.93 ± 0.18 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 50k | S1-T1 | 1.36 ± 0.25 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 50k | S1-T2 | 1.44 ± 0.35 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 50k | S2-T4 | 0.61 ± 0.49 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 50k | S2-T1 | 1.51 ± 0.45 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | 50k | S3-T1 | 1.46 ± 0.45 | 633 | 100 | 99.73 | 0/5 |
| MongoDB | 50k | S3-T3 | 2.94 ± 0.78 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | full | S1-T1 | 5.14 ± 2.70 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | full | S1-T2 | 4.86 ± 1.67 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | full | S2-T4 | 0.53 ± 0.09 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | full | S2-T1 | 6.01 ± 4.80 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | full | S3-T1 | 3.51 ± 1.38 | 624 | 100 | 99.86 | 0/5 |
| MongoDB | full | S3-T3 | 4.92 ± 1.59 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | scale5x | S1-T1 | 21.91 ± 14.87 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | scale5x | S1-T2 | 21.47 ± 13.68 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | scale5x | S2-T4 | 1.11 ± 0.57 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | scale5x | S2-T1 | 24.72 ± 13.19 | 0 | 0 | 100.00 | 5/5 |
| MongoDB | scale5x | S3-T1 | 17.33 ± 5.54 | 615 | 100 | 99.97 | 0/5 |
| MongoDB | scale5x | S3-T3 | 19.36 ± 6.77 | 0 | 0 | 100.00 | 5/5 |

![Restore time vs dataset size for each failure and technique (mean ± SD)](charts/restore_time.png)

*Restore time vs dataset size for each failure and technique (mean ± SD)*

## 4. Point-in-time recovery vs full restore (S3)

| Engine | Size | Full restore (s) | PITR total (s) | of which replay (s) | Log backup (s) | Log backup (MB) | Lost: full | Lost: PITR | Stale: full | Stale: PITR | PITR exact |
|---|---|---|---|---|---|---|---|---|---|---|---|
| MongoDB | 10k | 0.43 | 1.60 | 1.16 | 0.02 | 0.32 | 638 | 0 | 100 | 0 | 5/5 |
| MongoDB | 25k | 0.74 | 1.93 | 1.20 | 0.02 | 0.52 | 638 | 0 | 100 | 0 | 5/5 |
| MongoDB | 50k | 1.46 | 2.94 | 1.48 | 0.06 | 0.84 | 633 | 0 | 100 | 0 | 5/5 |
| MongoDB | full | 3.51 | 4.92 | 1.41 | 0.06 | 1.49 | 624 | 0 | 100 | 0 | 5/5 |
| MongoDB | scale5x | 17.33 | 19.36 | 2.02 | 0.18 | 6.85 | 615 | 0 | 100 | 0 | 5/5 |

![Records lost after the S3 accident at 497k orders](charts/records_lost.png)

*Records lost after the S3 accident at 497k orders*

## 5. Corrupted backups (S4)

| Engine | Size | Backup | Damage | Detected by SHA-256 | Restore tool reported success | Records lost | Silently changed rows | Completeness (%) | Data exact |
|---|---|---|---|---|---|---|---|---|---|
| MongoDB | 10k | T1 full dump | bitflip | Yes | Yes | 0 | 1 | 100.00 | No |
| MongoDB | 10k | T1 full dump | truncate | Yes | No | 20,622 | 0 | 58.94 | No |
| MongoDB | 10k | T2 gzip dump | bitflip | Yes | No | 3 | 0 | 99.99 | No |
| MongoDB | 10k | T2 gzip dump | truncate | Yes | No | 18,616 | 0 | 62.93 | No |
| MongoDB | 25k | T1 full dump | bitflip | Yes | No | 49,282 | 0 | 58.95 | No |
| MongoDB | 25k | T1 full dump | truncate | Yes | No | 46,705 | 0 | 61.09 | No |
| MongoDB | 25k | T2 gzip dump | bitflip | Yes | No | 0 | 1 | 100.00 | No |
| MongoDB | 25k | T2 gzip dump | truncate | Yes | No | 49,672 | 0 | 58.62 | No |
| MongoDB | 50k | T1 full dump | bitflip | Yes | Yes | 0 | 1 | 100.00 | No |
| MongoDB | 50k | T1 full dump | truncate | Yes | No | 100,407 | 0 | 56.90 | No |
| MongoDB | 50k | T2 gzip dump | bitflip | Yes | No | 87,527 | 0 | 62.43 | No |
| MongoDB | 50k | T2 gzip dump | truncate | Yes | No | 85,380 | 0 | 63.35 | No |
| MongoDB | full | T1 full dump | bitflip | Yes | Yes | 0 | 1 | 100.00 | No |
| MongoDB | full | T1 full dump | truncate | Yes | No | 192,397 | 0 | 57.38 | No |
| MongoDB | full | T2 gzip dump | bitflip | Yes | No | 3 | 0 | 100.00 | No |
| MongoDB | full | T2 gzip dump | truncate | Yes | No | 180,387 | 0 | 60.04 | No |
| MongoDB | scale5x | T1 full dump | bitflip | Yes | Yes | 1 | 0 | 100.00 | No |
| MongoDB | scale5x | T1 full dump | truncate | Yes | No | 950,565 | 0 | 55.02 | No |
| MongoDB | scale5x | T2 gzip dump | bitflip | Yes | No | 3 | 1 | 100.00 | No |
| MongoDB | scale5x | T2 gzip dump | truncate | Yes | No | 889,058 | 0 | 57.93 | No |

## 6. CPU and memory at 497k orders (all sizes in tables/resources.csv)

| Engine | Step | Client CPU (s) | Server CPU (s) | Client peak memory (MB) |
|---|---|---|---|---|
| MongoDB | S1-T1 restore | 6.81 | 18.94 | 101.29 |
| MongoDB | S1-T2 restore | 5.72 | 17.20 | 103.89 |
| MongoDB | S2-T1 restore | 6.94 | 19.68 | 103.06 |
| MongoDB | S2-T4 restore | 0.24 | 0.31 | 34.43 |
| MongoDB | S3-T1 restore | 6.70 | 18.29 | 102.13 |
| MongoDB | S3-T3 restore | 6.81 | 18.59 | 102.13 |
| MongoDB | T1 backup | 1.80 | 0.68 | 138.07 |
| MongoDB | T2 backup | 11.18 | 0.84 | 130.93 |
| MongoDB | T4 backup | 0.07 | 0.04 | 22.66 |

![CPU time and peak memory at 497k orders](charts/resources.png)

*CPU time and peak memory at 497k orders*

## 7. Privileges each step needs

| Engine | Step | Account | Privileges |
|---|---|---|---|
| MySQL | Backup (mysqldump, binlog copy) | bench_backup | on the bench schemas: SELECT, SHOW VIEW, TRIGGER, LOCK TABLES, EVENT; server-wide: RELOAD, REPLICATION CLIENT, REPLICATION SLAVE |
| MySQL | Restore | bench_admin | ALL on the bench schemas only; server-wide: REPLICATION_APPLIER, SESSION_VARIABLES_ADMIN |
| MySQL | Point-in-time replay | bench_admin | same as restore (BINLOG events need REPLICATION_APPLIER, SESSION_VARIABLES_ADMIN) |
| MongoDB | Backup | bench_backup | built-in `backup` role |
| MongoDB | Restore | bench_restore | built-in `restore` role |
| MongoDB | Point-in-time replay | bench_pitr | custom role `benchOplogReplay`: anyAction on anyResource (superuser-equivalent) |
