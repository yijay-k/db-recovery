# results/: what each file is

All files here are produced by code. Don't edit them by hand; re-run `make experiment` / `make analyse` instead.
Each run has its own folder: `final/` (both databases, used in the report), `final-mongodb/` and
`final-mysql/` (one database each, joined into `final/` by `make experiment-merge`).

| File | Made by | What it is |
|---|---|---|
| `<run>/raw.csv` | `make experiment` | **The raw data.** One row per recovery attempt, every repetition (warm-up included, flagged in `warmup`) |
| `<run>/environment.json` | `make experiment` | Machine, Python, MySQL/MongoDB server and tool versions, settings, git commit. For the test-environment table |
| `<run>/run.log` | `make experiment` | Progress and error details |
| `<run>/RESULTS.md` | `make analyse` | All report tables (mean ± SD, warm-up and failed attempts left out) with the charts |
| `<run>/tables/*.csv` | `make analyse` | The same tables as CSV: datasets, backup, recovery, pitr, corruption, resources, privileges |
| `<run>/charts/*.png` | `make analyse` | 300 dpi charts |
| `<run>/results.xlsx` | `make analyse` | Every table on its own sheet, plus `measured` and `raw` rows, for making your own charts |

The columns of `raw.csv` are described in the main README, step 7 "Run the experiment". Each S4 case (T1 or T2, truncated or bit-flipped) runs once per size; every other case runs 1 warm-up + 5 measured repetitions.
