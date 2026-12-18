# Code audit: 2 Dec 2026

An independent reviewer audited the code with no knowledge of my design choices. I then checked its uncertain claims
myself and fixed every confirmed issue. Each fix is covered by a test unless the "Status" column says otherwise.

**Verdict: reliable for the MongoDB side, which was verified end to end against a live server. The MySQL side is
written and unit-tested, but its integration tests can only run after `make mysql-setup`.**
Tests: 82 passed, 5 skipped (MySQL). Coverage is 81% with MySQL skipped.

## High
| # | Problem | Fix | Status |
|---|---|---|---|
| H1 | MySQL point-in-time replay read binlogs from the server; `mysqlbinlog --database` is ignored in that mode ("local log only", confirmed in `--help`). Replay could have written **other databases'** changes into your MySQL. | Binlogs are first copied locally (`--raw`, a real "binlog backup"), then replayed with the filter. The decoded SQL is scanned, and replay **refuses** to run if any other database appears. | Code + unit test. Integration test covers multi-file binlogs + concurrent other-DB traffic (runs after mysql-setup). |
| H2 | CPU and memory were measured only for client tools, so "MongoDB uses more CPU" would have been an artefact. Also, psutil can't read `mysqld` (another OS user), which I confirmed. | Client CPU is now exact (OS child accounting). **Server CPU** is measured for both `mysqld` and `mongod` with the same `ps` method. Server memory isn't reported because it's dominated by preallocated caches. | Fixed, tested |
| H3 | Memory blow-up at about 2.6M rows: whole collections were built as dicts, whole tables were held in lists, and every canonical line was sorted. | Streaming loads and snapshots, plus an order-independent BLAKE2b multiset digest (no sorting). Measured: 44 MB vs 160 MB extra per 560k rows. | Fixed, measured |

## Medium
| # | Problem | Fix |
|---|---|---|
| M1 | Short runs reported 0 CPU / 0 MB (the sampler waited 100 ms before its first sample). | CPU comes from exact OS accounting. Memory is sampled immediately and every 50 ms, and is reported as *empty*, not 0, when not sampled. |
| M2 | The pipeline could deadlock on a chatty stage's stderr, leaked processes after errors or Ctrl-C, and a thread attribute shadowed `Thread._stop`. | stderr goes to temp files. Every stage is killed and reaped on any error or interrupt. The attribute is renamed. Tests cover a 2 MB stderr flood, timeout, and a missing binary. |
| M3 | The MongoDB `bench_backup` account was effectively superuser. | Split into `bench_backup` (backup role), `bench_restore` (restore role) and `bench_pitr` (oplog replay only). A test proves the backup account can't delete data. |
| M4 | MySQL grants were too broad: `SYSTEM_VARIABLES_ADMIN` allowed `SET GLOBAL`, and an unescaped `_` acted as a wildcard. | Now `SESSION_VARIABLES_ADMIN` only. `shopdb\_bench` is escaped. `PROCESS` is removed. Setup re-verifies by logging in as each account. |
| M5 | mysqldump takes a short server-wide read lock. | Documented. Experiments run on an idle server. |
| M6 | The start script ran `.env` as shell code (passwords with `$`, `;` or spaces broke it) and exported secrets to `mongod`. | The shell scripts are replaced by `python -m dbrecovery mongo ...`. Secrets are stripped from every child process's environment. |
| M7 | Timings weren't scoped: gzip came from PATH, and nothing was flushed to disk. | Pinned `/usr/bin/gzip`. Backups are `fsync`ed inside the timed section. Tool-default parallelism is documented. |
| M8 | The 5× scale-up repeats data. | Documented as a limitation. |
| M9 | There was no guard on destructive operations. | The database name must be `shopdb_bench` or `shopdb_test`. Deletes and corruption only happen inside `backups/` or the temp folder. Tests use the separate `shopdb_test` database. |

## Low (all fixed)
- Deterministic hashing (BLAKE2b) replaces Python's per-process `hash()`.
- Type-tagged canonical values: a value that drifts from int to string is detected, and NULL can't collide with
  the string `\N`.
- ROW binlog format is required.
- Per-batch commits replace one giant transaction per table.
- Partial backups are deleted on failure.
- Line breaks in passwords are rejected.
- The keyfile is created with mode 0400 atomically.
- Passwords are hidden from `repr()`.

## Bug found outside the audit
- `scripts/stop_mongo.sh` used `mongod --shutdown`, which doesn't exist on macOS (confirmed). It's replaced by the
  `shutdown` command over an authenticated connection.

## Still to verify
- All MySQL integration tests (blocked on `MYSQL_ROOT_PASSWORD`, then `make mysql-setup`). In particular, whether
  `SESSION_VARIABLES_ADMIN` is enough for `SET sql_log_bin` on 9.0. Setup checks this and names the missing
  privilege if not.
- The experiment runner now exists (`dbrecovery/experiments/`, `make experiment`). Its MongoDB path ran end to end
  (smoke, quick and the full matrix on 18 Dec 2026). Its MySQL path is unit-tested but waits on `make mysql-setup`.
  A second runner (`dbrecovery/experiment/`, `make run`) was written in parallel on 18 Dec and removed when the two
  were merged; it is still in git history (commit 8102f5b).
