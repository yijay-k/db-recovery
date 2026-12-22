# HANDOVER: experiment results for the report

For the group, and for any AI assistant (ChatGPT, Claude, Copilot, Gemini...) helping write the report.
If you are an AI agent, read this file first, then `results/README.md`, then `results/final/RESULTS.md`.

## Status
| Item | Status |
|---|---|
| Experiment code (backup, restore, PITR, integrity check) | Done |
| Experiment runner: S1–S3 × 5 repetitions (+1 warm-up), S4 once per case. Final comparison: 10k, 25k, 50k, full | Done (`make experiment`) |
| Mean / SD tables and charts | Done (`make analyse`) |
| Real results | `results/final/` = both databases. If only `results/final-mongodb/` exists, MySQL hasn't been run yet |
| Literature notes (3.2–3.7, 4.3, references) | Notes in `report-notes/`. Rewrite them in your own words |

## Where everything is for the report
| Report part | Use this |
|---|---|
| Methodology flowchart (Fig. 1) | `docs/methodology-flow.png` |
| Test environment table | `results/final/environment.json` (machine, MySQL and MongoDB versions, tool versions, settings) |
| 5.5 tables | `results/final/RESULTS.md` (all tables, mean ± SD) and the same tables as CSV in `results/final/tables/` |
| 5.5 charts | `results/final/charts/` (list below) |
| 5.6–5.8 analysis and discussion | Numbers from `RESULTS.md` / `tables/*.csv`. Limitations: README "Known limitations" |
| Make your own charts | `results/final/results.xlsx`: every table on its own sheet + `measured` (every measured repetition) + `raw` (every row) |
| Raw data (if a marker asks) | `results/final/raw.csv`: every repetition, warm-up included and flagged |
| Techniques and scenarios | README tables (T1–T4, S1–S4) |

## Charts (`results/final/charts/`, 300 dpi PNG)
| File | Shows | Good for |
|---|---|---|
| `backup_time.png` | Backup time vs dataset size per technique, MySQL vs MongoDB (line, ±1 SD) | Backup scalability |
| `backup_size.png` | Backup size per technique at the full dataset (bar) | Storage, compression (T2 vs T1) |
| `restore_time.png` | Restore time (RTO) vs dataset size for each failure and technique (line, ±1 SD) | RTO and its scalability |
| `records_lost.png` | S3 records lost: full restore vs PITR (bar) | RPO: the main PITR finding |
| `resources.png` | Client CPU, server CPU and peak memory (bar) | Resource use |

## Quick reading guide
- **RTO** = `restore_seconds` (+ `replay_seconds` for PITR). **RPO** = `records_lost` (rows).
- S3 is the key PITR test: new orders and updates happen after the base backup, then 10% of orders are deleted
  by mistake. A full restore loses the new work; PITR replays the log up to just before the delete.
- S4: every corrupted backup is checked with SHA-256 before restoring. The corruption table shows whether it was
  caught and what the restore tool itself did (the restore is attempted even when corruption is detected).

## Rules for AI assistants using this repo
1. **Only use numbers that appear in `results/final/RESULTS.md`, `results/final/results.xlsx`,
   `results/final/tables/*.csv` or `results/final/raw.csv`.** Never estimate, round up or invent a result. If a number isn't there, say so.
2. If `results/final/raw.csv` doesn't exist yet, the full run hasn't been pushed. Don't write the results section
   from guesses.
3. Say that figures are mean ± SD over 5 repetitions with 1 warm-up excluded (S1–S3). S4 cases ran once, so they
   have no SD.
4. The assessment's Turnitin check counts AI-generated text. Give the students points, structure and numbers;
   they write the final prose themselves.
5. Don't change anything in `results/` by hand. Re-run `make analyse` instead.

## How to regenerate (only on the Mac that has MySQL, MongoDB and the Kaggle data)
```bash
make doctor                                   # every line [OK ]
make experiment ENGINES=mongodb RUN=final-mongodb
make experiment ENGINES=mysql RUN=final-mysql # one database at a time, never both at once
make experiment-merge RUN=final INPUTS="results/final-mongodb results/final-mysql"
make analyse                                  # tables, charts, RESULTS.md, README Results section
```
A run that stops can be continued with `make experiment-resume` and the same `ENGINES` and `RUN`.
