"""Shared types: what the runner needs from a database engine adapter."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Protocol

from dbrecovery.data.tables import Tables
from dbrecovery.experiments.workload import Workload
from dbrecovery.integrity.fingerprint import Snapshot
from dbrecovery.util.proc import Measurement

TECHNIQUES = ("T1", "T2", "T3", "T4")


@dataclass(frozen=True)
class Artifact:
    """One finished backup."""

    technique: str            # T1 full, T2 compressed, T4 single table (T3 uses a T1 base)
    path: Path                # file (MySQL) or directory (MongoDB)
    gzip: bool
    table: str | None
    measurement: Measurement
    size_bytes: int
    log_start: Any            # where log replay starts: MySQL (file, pos), MongoDB oplog Timestamp


@dataclass(frozen=True)
class LogBackup:
    """Binary log / oplog copied after the accident, for point-in-time recovery."""

    measurement: Measurement
    ref: Any                  # engine-specific: what `replay` needs
    size_bytes: int


@dataclass(frozen=True)
class CaseContext:
    """Labels shared by every result row of one repetition."""

    engine: str
    size: str
    orders: int
    total_rows: int
    rep: int
    warmup: bool


class Engine(Protocol):
    name: str

    def describe(self) -> dict: ...
    def reset(self, tables: Tables) -> None: ...
    def snapshot(self) -> Snapshot: ...
    def backup(self, technique: str, work: Path) -> Artifact: ...
    def restore(self, artifact: Artifact, *, check: bool = True) -> Measurement: ...
    def drop_database(self) -> None: ...
    def drop_table(self, name: str) -> None: ...
    def apply_workload(self, workload: Workload) -> None: ...
    def incident_marker(self) -> Any: ...
    def delete_orders(self, order_ids: Iterable[str]) -> None: ...
    def backup_logs(self, artifact: Artifact, marker: Any, work: Path) -> LogBackup: ...
    def replay(self, artifact: Artifact, logs: LogBackup, marker: Any, work: Path) -> Measurement: ...
    def corruption_target(self, artifact: Artifact) -> Path: ...
