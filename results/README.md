# results/: what each file is

All files here are produced by code. Don't edit them by hand; re-run `make run` / `make analyse` instead.

| File | Made by | What it is |
|---|---|---|
| `raw_results.csv` | `make run` | **The raw data.** One row per measured step, every repetition (warm-up included, flagged). |
| `failed_reps.csv` | `make run` | Repetitions that crashed (retried automatically on the next `make run`). Empty or missing = none. |
| `runs.jsonl` | `make run` | One line per run: machine, Python, MySQL/MongoDB versions, settings. Use it for the report's test-environment table. |
| `summary.csv` | `make analyse` | Mean, SD (sample, n-1) and n for every metric and every step. Warm-up excluded. |
| `tables.md` | `make analyse` | Report-ready tables, mean ± SD. |

Charts are in `../charts/`.

## Columns of raw_results.csv
| Column | Meaning |
|---|---|
| `engine` | `mysql` or `mongodb` |
| `size`, `orders`, `total_rows` | Dataset size label (10k, 25k, 50k, full, scale5x), its order count and total rows |
| `rep`, `warmup` | Repetition number. Rep 0 is the warm-up and is left out of all statistics |
| `phase` | `backup` or `recovery` |
| `scenario` | S1 drop database, S2 drop `products`, S3 accidental delete of 10% of orders after new writes, S4 corrupted backup |
| `technique` | T1 full dump, T2 gzip dump, T4 one table/collection, T3 point-in-time recovery. Backup rows `T3-base` and `T3-log` are the two halves of a PITR backup |
| `corruption` | S4 only: `truncate` (file cut in half) or `bitflip` (one bit flipped) |
| `seconds` | Wall-clock time. For recovery rows this is the **RTO** |
| `client_cpu_seconds`, `client_cpu_pct` | CPU used by the tools (mysqldump, mongorestore, gzip ...) |
| `server_cpu_seconds` | CPU used by `mysqld` / `mongod` during the step |
| `client_peak_rss_mb` | Peak memory of the tools (empty if the step was too short to sample) |
| `backup_bytes` | Size of the backup on disk |
| `tool_ok` | The tool exited without an error |
| `detected_by_checksum` | The SHA-256 manifest check flagged the backup as damaged (only S4 should be True) |
| `expected_rows`, `recovered_rows` | Rows that should exist after recovery, and rows that do |
| `records_lost` | Rows missing after recovery = measured **RPO in rows** |
| `records_stale` | Rows present but with an old value |
| `completeness_pct` | recovered / expected × 100 |
| `integrity_ok` | Every table's fingerprint matches exactly what was there before the failure |
| `<table>_missing/_extra/_changed` | The same comparison per table |
| `error` | Only set if the data could not be read back after a damaged restore |

For S1, S2 and S4 "expected" is the data as loaded. For S3 it is the data just before the accidental delete
(including the 200 new orders and 50 status updates), which is why a plain full restore shows records lost and
PITR should show none.
