"""Result rows and the append-only CSV they are written to.

One row = one recovery attempt. Rows are flushed as soon as a case finishes,
so an interrupted run keeps everything measured so far and can be resumed.
"""
from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Mapping

from dbrecovery.data.schema import ENTITIES
from dbrecovery.experiments.base import Artifact, CaseContext, LogBackup
from dbrecovery.integrity.fingerprint import IntegrityReport
from dbrecovery.util.proc import Measurement

KEY_FIELDS = ("engine", "size", "rep", "scenario", "technique", "corruption")
LABEL_FIELDS = ("finished_at", "engine", "size", "orders", "total_rows", "rep", "warmup",
                "scenario", "technique", "corruption")
BACKUP_FIELDS = ("backup_seconds", "backup_bytes", "backup_client_cpu_s", "backup_server_cpu_s",
                 "backup_peak_rss_mb", "log_backup_seconds", "log_backup_bytes")
RESTORE_FIELDS = ("restore_seconds", "replay_seconds", "restore_client_cpu_s", "restore_server_cpu_s",
                  "restore_peak_rss_mb", "restore_ok", "corruption_detected")
OUTCOME_FIELDS = ("expected_rows", "recovered_rows", "records_lost", "records_stale", "records_extra",
                  "completeness_pct", "integrity_ok")
TABLE_FIELDS = tuple(f"{e.name}_{kind}" for e in ENTITIES for kind in ("missing", "extra", "changed"))
COLUMNS = LABEL_FIELDS + BACKUP_FIELDS + RESTORE_FIELDS + OUTCOME_FIELDS + TABLE_FIELDS + ("error",)


def _opt(value):
    return "" if value is None else value


def _backup_part(backup: Artifact | None, logs: LogBackup | None) -> dict:
    m = backup.measurement if backup else None
    return {
        "backup_seconds": _opt(m and m.seconds),
        "backup_bytes": _opt(backup and backup.size_bytes),
        "backup_client_cpu_s": _opt(m and m.client_cpu_seconds),
        "backup_server_cpu_s": _opt(m.server_cpu_seconds if m else None),
        "backup_peak_rss_mb": _opt(m.client_peak_rss_mb if m else None),
        "log_backup_seconds": _opt(logs and logs.measurement.seconds),
        "log_backup_bytes": _opt(logs and logs.size_bytes),
    }


def _restore_part(restore: Measurement | None, replay: Measurement | None, detected: bool | None) -> dict:
    return {
        "restore_seconds": _opt(restore and restore.seconds),
        "replay_seconds": _opt(replay and replay.seconds),
        "restore_client_cpu_s": _opt(restore and restore.client_cpu_seconds),
        "restore_server_cpu_s": _opt(restore.server_cpu_seconds if restore else None),
        "restore_peak_rss_mb": _opt(restore.client_peak_rss_mb if restore else None),
        "restore_ok": _opt(restore.ok if restore else None),
        "corruption_detected": _opt(detected),
    }


def _outcome_part(report: IntegrityReport | None) -> dict:
    if report is None:
        return dict.fromkeys(OUTCOME_FIELDS + TABLE_FIELDS, "")
    flat = report.as_dict()
    return {
        **{k: flat[k] for k in OUTCOME_FIELDS if k in flat},
        "records_extra": sum(d.extra for d in report.tables.values()),
        **{k: flat[k] for k in TABLE_FIELDS},
    }


def make_row(
    ctx: CaseContext,
    scenario: str,
    technique: str,
    *,
    corruption: str = "",
    backup: Artifact | None = None,
    logs: LogBackup | None = None,
    restore: Measurement | None = None,
    replay: Measurement | None = None,
    report: IntegrityReport | None = None,
    detected: bool | None = None,
    error: str = "",
) -> dict:
    labels = {
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "engine": ctx.engine, "size": ctx.size, "orders": ctx.orders, "total_rows": ctx.total_rows,
        "rep": ctx.rep, "warmup": ctx.warmup,
        "scenario": scenario, "technique": technique, "corruption": corruption,
    }
    return {
        **labels,
        **_backup_part(backup, logs),
        **_restore_part(restore, replay, detected),
        **_outcome_part(report),
        "error": error,
    }


def case_key(row: Mapping) -> tuple[str, ...]:
    return tuple(str(row[k]) for k in KEY_FIELDS)


class ResultWriter:
    """Append rows to a CSV with a fixed header; knows which cases already succeeded."""

    def __init__(self, path: Path):
        self.path = Path(path)

    def _check_header(self) -> None:
        with open(self.path, newline="") as fh:
            header = next(csv.reader(fh), None)
        if header is not None and tuple(header) != COLUMNS:
            raise ValueError(f"{self.path} has different columns; use a new output folder")

    def completed(self) -> set[tuple[str, ...]]:
        if not self.path.exists():
            return set()
        self._check_header()
        with open(self.path, newline="") as fh:
            return {case_key(r) for r in csv.DictReader(fh) if not r["error"]}

    def write(self, rows: Iterable[Mapping]) -> None:
        rows = list(rows)
        for row in rows:
            unknown = set(row) - set(COLUMNS)
            if unknown:
                raise ValueError(f"Unknown result columns {sorted(unknown)}")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new_file = not self.path.exists() or self.path.stat().st_size == 0
        if not new_file:
            self._check_header()
        with open(self.path, "a", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=COLUMNS, restval="")
            if new_file:
                writer.writeheader()
            writer.writerows(rows)
            fh.flush()
