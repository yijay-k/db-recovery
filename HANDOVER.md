# HANDOVER: experiment results for the report

For the group, and for any AI assistant (ChatGPT, Claude, Copilot, Gemini...) helping write the report.
If you are an AI agent, read this file first, then `results/README.md`, then `results/tables.md`.

## Status
| Item | Status |
|---|---|
| Experiment code (backup, restore, PITR, integrity check) | Done |
| Experiment runner: S1–S4 × 5 dataset sizes × 5 repetitions (+1 warm-up) | Done (`make run`) |
| Mean / SD tables and charts | Done (`make analyse`) |
| Real results in `results/` and `charts/` | **See below.** If `results/raw_results.csv` and `charts/fig*.png` exist on `main`, the run is done and pushed. If not, the run is still going |
| Literature notes (3.2–3.7, 4.3, references) | Notes in `report-notes/`. Rewrite them in your own words |

## Where everything is for the report
| Report part | Use this |
|---|---|
| Methodology flowchart (Fig. 1) | `docs/methodology-flow.png` |
| Test environment table | `results/runs.jsonl` (machine, MySQL and MongoDB versions, settings) |
| 5.5 charts | `charts/` (list below) |
| 5.5 tables | `results/tables.md` (Tables 1–6, mean ± SD over 5 repetitions) |
| 5.6–5.8 analysis and discussion | Numbers from `results/tables.md` / `results/summary.csv`. Limitations: README "Known limitations" |
| Raw data (if a marker asks) | `results/raw_results.csv`, all 5 repetitions + warm-up |
| Techniques and scenarios | README tables (T1–T4, S1–S4) |

## Charts (`charts/`)
| File | Shows | Good for |
|---|---|---|
| `fig2_backup_time_vs_size.png` | Backup time vs dataset size, T1 and T2, MySQL vs MongoDB (line) | Scalability of backup |
| `fig3_restore_time_vs_size.png` | Full-database recovery time (S1) vs size (line) | RTO scalability |
| `fig4_pitr_time_vs_size.png` | S3: plain full restore vs PITR time vs size (line) | Cost of PITR |
| `fig5_backup_size.png` | Backup size per technique at full size (bar) | Storage, compression ratio (T2 vs T1) |
| `fig6_recovery_time_by_scenario.png` | Recovery time for every scenario at full size (bar) | RTO comparison |
| `fig7_s3_records_lost.png` | S3 data loss in rows: full restore vs PITR (bar) | RPO: the main PITR finding |
| `fig8a_client_cpu.png`, `fig8b_server_cpu.png` | CPU of the tools and of the servers (bar) | Resource use |
| `fig9_peak_memory.png` | Peak tool memory (bar) | Resource use |
| `fig10_s4_corruption.png` | Did the restore tool itself notice a corrupted backup? (bar) | Integrity: why checksums matter |

Every chart: error bars = ±1 SD over 5 repetitions. MySQL is blue, MongoDB orange. Use the PNGs as they are and
write your own caption.

## Quick reading guide
- **RTO** = `seconds` of a recovery step. **RPO** = `records_lost` (rows).
- S3 is the key PITR test: 200 new orders and 50 status updates happen after the base backup, then 10% of orders
  are deleted by mistake. A full restore loses the new work; PITR replays the log up to just before the delete.
- S4: every corrupted backup is caught by the SHA-256 check before restoring. Table 4 / Fig. 10 show whether the
  database's own restore tool would have noticed without it. A restore with no tool error but integrity not OK is
  silent corruption.
- Known limitations to state: README "Known limitations".

## Rules for AI assistants using this repo
1. **Only use numbers that appear in `results/tables.md`, `results/summary.csv` or `results/raw_results.csv`.** Never
   estimate, round up or invent a result. If a number isn't there, say so.
2. If `results/raw_results.csv` doesn't exist yet, the experiment hasn't been pushed. Don't write the results
   section from guesses. Wait for it.
3. Cite figures by their file names above, and say they are mean ± SD over 5 repetitions with 1 warm-up excluded.
4. The assessment's Turnitin check counts AI-generated text. Give the students points, structure and numbers;
   they write the final prose themselves.
5. Don't change anything in `results/` or `charts/` by hand. Re-run `make analyse` instead.

## How to regenerate (only on the Mac that has MySQL, MongoDB and the Kaggle data)
```bash
make doctor     # every line [OK ]
make run        # resumable: Ctrl-C and run again any time
make analyse    # tables + charts
make share      # commit and push results/ and charts/ to main
```
