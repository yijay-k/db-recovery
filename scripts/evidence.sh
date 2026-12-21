#!/usr/bin/env bash
# Runs the evidence steps one at a time, so each one can be screenshotted for the report appendix.
# Usage (from the repository root, MySQL running):  bash scripts/evidence.sh
set -uo pipefail
cd "$(dirname "$0")/.."

step() {
  clear
  printf '\n=== Step %s: %s ===\n$ %s\n\n' "$1" "$2" "$3"
  bash -c "$3"
  printf '\n--- %s. Take the screenshot now, then press Enter for the next step ---' "$(date '+%Y-%m-%d %H:%M:%S')"
  read -r _
}

make mongo-start >/dev/null 2>&1 || true

step 1 "Environment check (tools, settings, both servers, dataset)" "make doctor"
step 2 "Unit tests" "make test-unit"
step 3 "Live run: backup, failure and recovery on MySQL and MongoDB (1k orders)" "make experiment-quick"
step 4 "End of the full experiment runs used in the report" \
  "tail -n 3 results/final-mysql/run.log results/final-mongodb/run.log | cut -c1-140"
step 5 "Results from the raw data: point-in-time recovery vs full restore" \
  "make analyse RUN=final && sed -n '/^## 4\\./,/^## 5\\./p' results/final/RESULTS.md | grep -v '^## 5'"
step 6 "Charts generated from the results" "ls -l results/final/charts && open results/final/charts/*.png"

printf '\nAll steps done.\n'
