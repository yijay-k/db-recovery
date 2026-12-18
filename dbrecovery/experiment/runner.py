"""Run the whole experiment and write every measurement to results/raw_results.csv.

For each dataset size, each repetition and each engine (engines alternate inside
a repetition, so slow drift on the laptop affects both equally):

  0. fresh load of the dataset, checked against the expected fingerprint
  1. backups      T1 full, T2 gzip, T4 one table/collection (+ SHA-256 manifest each)
  2. S1           drop the database      -> restore T1, then T2
  3. S2           drop `products`        -> partial restore T4
  4. S4           corrupt a copy of T1/T2 (truncate, bit flip) -> checksum check,
                  then restore it anyway to see whether the tool itself notices
  5. S3           base backup + new writes + accidental delete of 10% of orders
                  -> plain full restore (T1) vs point-in-time recovery (T3)

Repetition 0 is a warm-up (flagged `warmup=True`, left out of the statistics).
"""
from __future__ import annotations

import json
import logging
import platform
import shutil
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from dbrecovery import config
from dbrecovery.data.tables import Tables
from dbrecovery.experiment.adapters import EngineAdapter
from dbrecovery.experiment.results import FAILED_FILE, RAW_FILE, Row, append_rows, completed_groups
from dbrecovery.experiment.workload import build_workload
from dbrecovery.integrity.fingerprint import Snapshot, compare, snapshot_from_tables
from dbrecovery.integrity.manifest import bitflip, manifest_path, truncate, verify_manifest, write_manifest
from dbrecovery.util.proc import path_size_bytes
from dbrecovery.util.safety import fresh_dir, remove_path

log = logging.getLogger(__name__)
CORRUPTIONS = ("truncate", "bitflip")


class RunError(RuntimeError):
    """A repetition could not be completed (recorded in failed_reps.csv, retried next run)."""


@dataclass(frozen=True)
class Plan:
    engines: tuple[str, ...]
    sizes: tuple[str, ...]
    reps: int = config.REPETITIONS
    warmup: int = config.WARMUP_RUNS
    out_dir: Path = config.RESULTS_DIR
    backup_root: Path = config.BACKUP_DIR / "experiment"

    @property
    def rep_numbers(self) -> range:
        return range(self.warmup + self.reps)


# ------------------------------------------------------------------ one rep
class RepRunner:
    """Runs one repetition for one engine and returns its rows (nothing is written here)."""

    def __init__(self, adapter: EngineAdapter, tables: Tables, baseline: Snapshot, *,
                 size: str, rep: int, warmup: bool, run_id: str, version: str, root: Path):
        self.a, self.tables, self.baseline, self.root = adapter, tables, baseline, root
        self.rows: list[Row] = []
        self.backups: dict[str, Path] = {}
        self.pid: int | None = None
        self.base = dict(run_id=run_id, engine=adapter.name, engine_version=version, size=size,
                         orders=tables.counts()["orders"], total_rows=tables.total_rows(),
                         rep=rep, warmup=warmup)
        self.rep = rep

    def _row(self, **kw) -> Row:
        row = Row().set(**self.base, finished_at=datetime.now().isoformat(timespec="seconds"), **kw)
        self.rows.append(row)
        return row

    def _check(self, expected: Snapshot) -> dict:
        try:
            return compare(expected, self.a.snapshot()).as_dict()
        except Exception as exc:   # e.g. a corrupted restore left data the reader can't parse
            return {"integrity_ok": False, "error": f"snapshot failed: {type(exc).__name__}: {exc}"}

    def _back_to_baseline(self) -> None:
        self.a.drop_database()
        self.a.restore("T1", self.backups["T1"], self.pid)

    def run(self) -> list[Row]:
        self.root = fresh_dir(self.root)
        self.pid = self.a.server_pid()
        self.a.reset(self.tables)
        loaded = compare(self.baseline, self.a.snapshot())
        if not loaded.integrity_ok:
            raise RunError(f"{self.a.name}: loaded data does not match the dataset ({loaded.as_dict()})")
        self.take_backups()
        self.scenario_s1()
        self.scenario_s2()
        self.scenario_s4()
        self.scenario_s3()
        remove_path(self.root)                       # backups can be GBs at 5x; keep the disk clear
        return self.rows

    def take_backups(self) -> None:
        for tech in ("T1", "T2", "T4"):
            path = self.a.backup_path(self.root, tech)
            m = self.a.backup(tech, path, self.pid)
            size = path_size_bytes(path)
            write_manifest(path)
            self.backups[tech] = path
            self._row(phase="backup", technique=tech).measured(m).set(backup_bytes=size)

    def _recover(self, scenario: str, tech: str, path: Path, damage: Callable[[], None]) -> dict:
        detected = bool(verify_manifest(path))
        damage()
        m = self.a.restore(tech, path, self.pid)
        report = self._check(self.baseline)
        self._row(phase="recovery", scenario=scenario, technique=tech,
                  detected_by_checksum=detected).measured(m).integrity(report)
        return report

    def scenario_s1(self) -> None:
        for tech in ("T1", "T2"):
            if not self._recover("S1", tech, self.backups[tech], self.a.drop_database).get("integrity_ok"):
                self._back_to_baseline()

    def scenario_s2(self) -> None:
        if not self._recover("S2", "T4", self.backups["T4"], self.a.drop_partial).get("integrity_ok"):
            self._back_to_baseline()

    def _corrupt_copy(self, tech: str, mode: str) -> Path:
        src = self.backups[tech]
        dest_dir = fresh_dir(self.root / "corrupt" / f"{tech}-{mode}")
        if src.is_dir():
            copy = dest_dir / src.name
            shutil.copytree(src, copy)
        else:
            copy = dest_dir / src.name
            shutil.copy2(src, copy)
            shutil.copy2(manifest_path(src), manifest_path(copy))
        target = self.a.corruption_target(tech, copy)
        (truncate if mode == "truncate" else bitflip)(target)
        return copy

    def scenario_s4(self) -> None:
        for tech in ("T1", "T2"):
            for mode in CORRUPTIONS:
                copy = self._corrupt_copy(tech, mode)
                detected = bool(verify_manifest(copy))
                self.a.drop_database()
                m = self.a.restore(tech, copy, self.pid, check=False)   # does the TOOL notice?
                report = self._check(self.baseline)
                self._row(phase="recovery", scenario="S4", technique=tech, corruption=mode,
                          detected_by_checksum=detected).measured(m).integrity(report)
                self._back_to_baseline()
                remove_path(copy.parent)

    def scenario_s3(self) -> None:
        m, base = self.a.pitr_base(self.a.backup_path(self.root, "T3"), self.pid)
        self._row(phase="backup", technique="T3-base").measured(m).set(backup_bytes=path_size_bytes(base.path))
        workload = build_workload(self.tables, self.rep)
        self.a.apply_writes(workload)
        expected = self.a.snapshot()                  # the state just before the accident
        before_delete = self.a.log_marker()
        self.a.accidental_delete(workload)
        stop = self.a.stop_point(before_delete)
        logs_dir = self.root / "logs"
        m, logs = self.a.backup_logs(base, logs_dir, self.pid)
        self._row(phase="backup", technique="T3-log").measured(m).set(backup_bytes=path_size_bytes(logs_dir))

        m = self.a.restore("T1", base.path, self.pid)                 # plain full restore
        self._row(phase="recovery", scenario="S3", technique="T1").measured(m).integrity(self._check(expected))
        m = self.a.pitr_restore(base, logs, stop, self.root / "pitr-work", self.pid)
        self._row(phase="recovery", scenario="S3", technique="T3").measured(m).integrity(self._check(expected))


# ------------------------------------------------------------------ the loop
def write_run_meta(out_dir: Path, run_id: str, plan: Plan, versions: dict[str, str]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        "run_id": run_id, "started_at": datetime.now().isoformat(timespec="seconds"),
        "machine": platform.platform(), "cpu": platform.processor() or platform.machine(),
        "python": sys.version.split()[0], "engine_versions": versions,
        "plan": {k: (str(v) if isinstance(v, Path) else v) for k, v in asdict(plan).items()},
        "constants": {"delete_fraction": config.DELETE_FRACTION,
                      "post_backup_writes": config.POST_BACKUP_WRITES,
                      "sample_seed": config.SAMPLE_SEED, "gzip": config.GZIP_BIN},
    }
    with open(out_dir / "runs.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(meta) + "\n")


def run_experiment(plan: Plan, adapters: list[EngineAdapter], full_tables: Callable[[], Tables],
                   say: Callable[[str], None] = print) -> dict[str, int]:
    from dbrecovery.data.olist import build_dataset

    raw, failed = plan.out_dir / RAW_FILE, plan.out_dir / FAILED_FILE
    done = completed_groups(raw)
    todo = [(s, r, a) for s in plan.sizes for r in plan.rep_numbers for a in adapters
            if (a.name, s, r) not in done]
    say(f"{len(done)} repetition(s) already in {raw.name}; {len(todo)} to run.")
    if not todo:
        return {"ran": 0, "failed": 0, "skipped": len(done)}
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    versions = {a.name: a.version() for a in adapters}
    write_run_meta(plan.out_dir, run_id, plan, versions)
    full = full_tables()
    ran = fails = 0
    current_size, tables, baseline = None, None, None
    for size, rep, adapter in todo:
        if size != current_size:
            tables = build_dataset(full, size)
            baseline = snapshot_from_tables(tables)
            current_size = size
        assert tables is not None and baseline is not None
        label = f"[{adapter.name} {size} rep {rep}{' warm-up' if rep < plan.warmup else ''}]"
        say(f"{label} running...")
        started = time.perf_counter()
        runner = RepRunner(adapter, tables, baseline, size=size, rep=rep, warmup=rep < plan.warmup,
                           run_id=run_id, version=versions[adapter.name],
                           root=plan.backup_root / adapter.name / size / f"rep{rep}")
        try:
            rows = runner.run()
        except KeyboardInterrupt:
            say(f"{label} interrupted - nothing written for this repetition. Re-run to continue.")
            raise
        except Exception as exc:
            fails += 1
            log.debug("repetition failed", exc_info=True)
            append_rows(failed, [Row().set(**runner.base, phase="failed",
                                           error=f"{type(exc).__name__}: {exc}"[:500])])
            say(f"{label} FAILED: {type(exc).__name__}: {exc}")
            continue
        append_rows(raw, rows)
        ran += 1
        say(f"{label} done in {time.perf_counter() - started:.0f}s ({len(rows)} rows)")
    return {"ran": ran, "failed": fails, "skipped": len(done)}
