"""Raw results file: one CSV row per measured step, written one repetition at a time.

A repetition's rows are appended only after the whole repetition finished, so
the file never holds half a repetition. That makes re-running safe: the runner
skips (engine, size, rep) groups already in the file and only does what's left.
Failed repetitions go to a separate file and are retried on the next run.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from dbrecovery.data.schema import ENTITIES
from dbrecovery.util.proc import Measurement

RAW_FILE = "raw_results.csv"
FAILED_FILE = "failed_reps.csv"

INTEGRITY_FIELDS = ["expected_rows", "recovered_rows", "records_lost", "records_stale",
                    "completeness_pct", "integrity_ok"]
TABLE_FIELDS = [f"{e.name}_{k}" for e in ENTITIES for k in ("missing", "extra", "changed")]
FIELDS = [
    "run_id", "finished_at", "engine", "engine_version", "size", "orders", "total_rows",
    "rep", "warmup", "phase", "scenario", "technique", "corruption",
    "seconds", "client_cpu_seconds", "client_cpu_pct", "server_cpu_seconds", "client_peak_rss_mb",
    "backup_bytes", "tool_ok", "detected_by_checksum",
    *INTEGRITY_FIELDS, *TABLE_FIELDS, "error",
]


@dataclass
class Row:
    """Builder for one CSV row. Unknown keys are rejected so the header never drifts."""
    values: dict[str, Any] = field(default_factory=dict)

    def set(self, **kwargs: Any) -> "Row":
        unknown = set(kwargs) - set(FIELDS)
        if unknown:
            raise KeyError(f"Unknown result fields {sorted(unknown)}")
        self.values.update(kwargs)
        return self

    def measured(self, m: Measurement) -> "Row":
        return self.set(seconds=m.seconds, client_cpu_seconds=m.client_cpu_seconds,
                        client_cpu_pct=m.client_cpu_pct, server_cpu_seconds=m.server_cpu_seconds,
                        client_peak_rss_mb=m.client_peak_rss_mb, tool_ok=m.ok)

    def integrity(self, report_dict: dict[str, Any]) -> "Row":
        return self.set(**{k: v for k, v in report_dict.items() if k in FIELDS})

    def as_csv(self) -> dict[str, Any]:
        return {k: ("" if self.values.get(k) is None else self.values[k]) for k in FIELDS}


def append_rows(path: Path, rows: Iterable[Row]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not path.exists() or path.stat().st_size == 0
    rows = list(rows)
    with open(path, "a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        for row in rows:
            writer.writerow(row.as_csv())
        fh.flush()
    return len(rows)


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def completed_groups(path: Path) -> set[tuple[str, str, int]]:
    """(engine, size, rep) groups already fully recorded."""
    return {(r["engine"], r["size"], int(r["rep"])) for r in read_rows(path)}
