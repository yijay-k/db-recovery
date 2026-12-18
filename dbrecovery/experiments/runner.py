"""Run the experiment matrix and stream every result row to CSV.

For each dataset size and engine:
  1. load the dataset and check the loaded data equals it (fingerprints)
  2. repeat (warm-up + measured runs): S1-T1, S1-T2, S2-T4, S2-T1, S3 (T1 and T3)
  3. once: S4 corruption cases (T1/T2 x truncate/bitflip) - about detection, not speed
A case that leaves the database different from the baseline triggers a reload
before the next case, so every case starts from identical data.

A failing case is recorded as an error row and the run continues; safety
violations (replay touching another database, unsafe paths, bad config) stop
the run, and so do repeated failures in a row (usually a server that went down).
A failed reload (server briefly unavailable) is recorded as an error row and
retried before the next case.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

from dbrecovery.config import REPETITIONS, WARMUP_RUNS, ConfigError
from dbrecovery.data.tables import Tables
from dbrecovery.engines.mysql.restore import ReplayScopeError
from dbrecovery.experiments.base import CaseContext, Engine
from dbrecovery.experiments.cases import CORRUPTION_CASES, REPEATED_CASES, Case, CaseResult
from dbrecovery.experiments.results import ResultWriter, case_key, make_row
from dbrecovery.experiments.workload import Workload, make_workload
from dbrecovery.integrity.fingerprint import Snapshot, compare, snapshot_from_tables
from dbrecovery.util.safety import UnsafePathError, fresh_dir, remove_path

log = logging.getLogger(__name__)


class LoadMismatchError(RuntimeError):
    """Loaded data differs from the dataset: a loader bug, so every result would be wrong."""


SAFETY_ERRORS = (ReplayScopeError, UnsafePathError, ConfigError, LoadMismatchError)
MAX_CONSECUTIVE_ERRORS = 3


@dataclass(frozen=True)
class Plan:
    engines: tuple[str, ...]
    sizes: tuple[str, ...]
    repetitions: int = REPETITIONS
    warmup: int = WARMUP_RUNS
    corruption: bool = True

    def __post_init__(self) -> None:
        if not self.engines or not self.sizes:
            raise ValueError("Choose at least one engine and one dataset size")
        if self.repetitions < 1 or self.warmup < 0:
            raise ValueError("repetitions must be >= 1 and warmup >= 0")

    @property
    def runs(self) -> int:
        return self.warmup + self.repetitions

    def schedule(self) -> list[tuple[int, Case]]:
        cases = [(rep, case) for rep in range(self.runs) for case in REPEATED_CASES]
        if self.corruption:
            cases += [(self.warmup, case) for case in CORRUPTION_CASES]   # first measured run
        return cases


@dataclass(frozen=True)
class RunSummary:
    rows: int = 0
    errors: int = 0
    skipped: int = 0

    def __add__(self, other: "RunSummary") -> "RunSummary":
        return RunSummary(self.rows + other.rows, self.errors + other.errors, self.skipped + other.skipped)


class _Database:
    """Reloads the dataset lazily, only when the previous case changed it."""

    def __init__(self, engine: Engine, size: str, tables: Tables, baseline: Snapshot):
        self.engine, self.size, self.tables, self.baseline = engine, size, tables, baseline
        self.dirty = True

    def ensure_baseline(self) -> None:
        if not self.dirty:
            return
        started = time.perf_counter()
        self.engine.reset(self.tables)
        if not compare(self.baseline, self.engine.snapshot()).integrity_ok:
            raise LoadMismatchError(f"{self.engine.name}: data after loading {self.size} does not match the dataset")
        log.info("%s: loaded %s in %.1fs", self.engine.name, self.size, time.perf_counter() - started)
        self.dirty = False


def _error_result(ctx: CaseContext, case: Case, exc: Exception, what: str) -> tuple[CaseResult, bool]:
    """Log the failure and turn it into one error row per technique of the case."""
    log.exception("%s %s %s rep %s: %s", ctx.engine, case.scenario, case.technique, ctx.rep, what)
    message = f"{what}: {type(exc).__name__}: {exc}"[:500]
    rows = tuple(make_row(ctx, case.scenario, t, corruption=case.corruption, error=message)
                 for t in case.techniques)
    return CaseResult(rows, clean=False), True


def _run_case(engine: Engine, case: Case, ctx: CaseContext, db: _Database,
              workload: Workload, work_root: Path) -> tuple[CaseResult, bool]:
    """Run one case in a fresh work folder. Returns (result, failed)."""
    try:
        db.ensure_baseline()
    except SAFETY_ERRORS:
        raise
    except Exception as exc:  # e.g. server restarting: record it, retry the reload next case
        return _error_result(ctx, case, exc, "reload failed")
    suffix = f"-{case.corruption}" if case.corruption else ""
    work = fresh_dir(work_root / f"{ctx.engine}-{ctx.size}-r{ctx.rep}-{case.scenario}-{case.technique}{suffix}")
    try:
        return case.run(engine, ctx, db.baseline, workload, work), False
    except SAFETY_ERRORS:
        raise
    except Exception as exc:  # record and continue; the database is reloaded before the next case
        return _error_result(ctx, case, exc, "case failed")
    finally:
        remove_path(work)


def _run_engine(plan: Plan, engine: Engine, size: str, tables: Tables, baseline: Snapshot,
                workload: Workload, writer: ResultWriter, work_root: Path,
                done: set[tuple[str, ...]]) -> RunSummary:
    """Every case of the plan for one engine and size, skipping those already in `done`."""
    db = _Database(engine, size, tables, baseline)
    counts = tables.counts()
    summary, streak = RunSummary(), 0
    schedule = plan.schedule()
    for i, (rep, case) in enumerate(schedule, 1):
        ctx = CaseContext(engine.name, size, counts["orders"], tables.total_rows(), rep, rep < plan.warmup)
        key = case_key({"engine": ctx.engine, "size": size, "rep": rep, "scenario": case.scenario,
                        "technique": case.technique, "corruption": case.corruption})
        if key in done:
            summary += RunSummary(skipped=1)
            continue
        started = time.perf_counter()
        result, failed = _run_case(engine, case, ctx, db, workload, work_root)
        writer.write(result.rows)
        db.dirty = not result.clean
        summary += RunSummary(rows=len(result.rows), errors=int(failed))
        streak = streak + 1 if failed else 0
        log.info("%s %s case %d/%d (%s %s%s rep %d) %.1fs%s", engine.name, size, i, len(schedule),
                 case.scenario, case.technique, f" {case.corruption}" if case.corruption else "",
                 rep, time.perf_counter() - started, " FAILED" if failed else "")
        if streak >= MAX_CONSECUTIVE_ERRORS:
            raise RuntimeError(f"{engine.name}: {streak} cases failed in a row - stopping (see the error column)")
    return summary


def run_experiment(
    plan: Plan,
    *,
    datasets: Callable[[str], Tables],
    engines: Mapping[str, Callable[[], Engine]],
    writer: ResultWriter,
    work_root: Path,
) -> RunSummary:
    """Run the whole plan, size by size; every engine gets the same dataset and workload."""
    unknown = set(plan.engines) - set(engines)
    if unknown:
        raise ValueError(f"Unknown engine(s) {sorted(unknown)}; choose from {sorted(engines)}")
    done = writer.completed()
    total = RunSummary()
    for size in plan.sizes:
        tables = datasets(size)
        baseline = snapshot_from_tables(tables)
        workload = make_workload(tables)
        for name in plan.engines:
            total += _run_engine(plan, engines[name](), size, tables, baseline, workload,
                                 writer, work_root, done)
    return total
