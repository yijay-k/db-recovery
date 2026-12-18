"""The four failure scenarios, written once against the Engine protocol.

  S1  whole database dropped          -> restore T1 (full) or T2 (gzip)
  S2  one table/collection dropped    -> restore T4 (that table only) or T1 (everything)
  S3  10% of orders deleted after new writes
                                      -> T1 full restore (loses post-backup writes)
                                         vs T3 PITR = same restore + log replay up to the delete
  S4  backup file corrupted (truncated / one bit flipped), database lost
                                      -> is the damage detected? what does a blind restore do?

Every case returns its result rows and whether the database was left equal to
the loaded baseline (if not, the runner reloads it before the next case).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from dbrecovery.config import S2_TABLE
from dbrecovery.experiments.base import CaseContext, Engine
from dbrecovery.experiments.results import make_row
from dbrecovery.experiments.workload import Workload
from dbrecovery.integrity.fingerprint import Snapshot, compare
from dbrecovery.integrity.manifest import bitflip, truncate, verify_manifest, write_manifest
from dbrecovery.util.proc import combine

CORRUPTIONS: dict[str, Callable[[Path], int]] = {"truncate": truncate, "bitflip": bitflip}


@dataclass(frozen=True)
class CaseResult:
    rows: tuple[dict, ...]
    clean: bool               # database equals the baseline afterwards


# (engine, labels, baseline snapshot, S3 workload, empty work folder) -> result rows
CaseRun = Callable[[Engine, CaseContext, Snapshot, Workload, Path], CaseResult]


@dataclass(frozen=True)
class Case:
    scenario: str
    technique: str            # technique of the first row; also the resume key
    corruption: str
    run: CaseRun
    extra_techniques: tuple[str, ...] = ()   # further rows the case writes (S3 also writes T3)

    @property
    def techniques(self) -> tuple[str, ...]:
        return (self.technique, *self.extra_techniques)


def full_loss(technique: str) -> CaseRun:
    """S1: back up, drop the whole database, restore."""
    def run(engine: Engine, ctx: CaseContext, baseline: Snapshot, _: Workload, work: Path) -> CaseResult:
        artifact = engine.backup(technique, work)
        engine.drop_database()
        restore = engine.restore(artifact)
        report = compare(baseline, engine.snapshot())
        row = make_row(ctx, "S1", technique, backup=artifact, restore=restore, report=report)
        return CaseResult((row,), clean=report.integrity_ok)
    return run


def table_loss(technique: str) -> CaseRun:
    """S2: back up, drop the S2_TABLE table/collection, restore."""
    def run(engine: Engine, ctx: CaseContext, baseline: Snapshot, _: Workload, work: Path) -> CaseResult:
        artifact = engine.backup(technique, work)
        engine.drop_table(S2_TABLE)
        restore = engine.restore(artifact)
        report = compare(baseline, engine.snapshot())
        row = make_row(ctx, "S2", technique, backup=artifact, restore=restore, report=report)
        return CaseResult((row,), clean=report.integrity_ok)
    return run


def bad_delete(engine: Engine, ctx: CaseContext, _: Snapshot, workload: Workload, work: Path) -> CaseResult:
    """S3: full backup, new writes, accidental delete; then full restore (T1) and PITR (T3)."""
    artifact = engine.backup("T1", work)
    engine.apply_workload(workload)
    expected = engine.snapshot()                 # the state the business wants back
    marker = engine.incident_marker()
    engine.delete_orders(workload.delete_ids)    # the accident
    logs = engine.backup_logs(artifact, marker, work)
    base = engine.restore(artifact)
    full_report = compare(expected, engine.snapshot())
    replay = engine.replay(artifact, logs, marker, work)
    pitr_report = compare(expected, engine.snapshot())
    rows = (
        make_row(ctx, "S3", "T1", backup=artifact, restore=base, report=full_report),
        make_row(ctx, "S3", "T3", backup=artifact, logs=logs, restore=combine(base, replay),
                 replay=replay, report=pitr_report),
    )
    return CaseResult(rows, clean=False)


def corrupted_backup(technique: str, mode: str) -> CaseRun:
    """S4: back up, damage the backup, check the manifest, drop the database, restore anyway."""
    def run(engine: Engine, ctx: CaseContext, baseline: Snapshot, _: Workload, work: Path) -> CaseResult:
        artifact = engine.backup(technique, work)
        write_manifest(artifact.path)
        CORRUPTIONS[mode](engine.corruption_target(artifact))
        detected = bool(verify_manifest(artifact.path))
        engine.drop_database()
        restore = engine.restore(artifact, check=False)     # what happens without verification
        report = compare(baseline, engine.snapshot())
        row = make_row(ctx, "S4", technique, corruption=mode, backup=artifact, restore=restore,
                       report=report, detected=detected)
        return CaseResult((row,), clean=False)
    return run


REPEATED_CASES: tuple[Case, ...] = (
    Case("S1", "T1", "", full_loss("T1")),
    Case("S1", "T2", "", full_loss("T2")),
    Case("S2", "T4", "", table_loss("T4")),
    Case("S2", "T1", "", table_loss("T1")),
    Case("S3", "T1", "", bad_delete, extra_techniques=("T3",)),
)

CORRUPTION_CASES: tuple[Case, ...] = tuple(
    Case("S4", technique, mode, corrupted_backup(technique, mode))
    for technique in ("T1", "T2") for mode in CORRUPTIONS
)
