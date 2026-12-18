"""`python -m dbrecovery experiment run|merge`: wire config, data and engines to the runner.

  run    load the dataset, connect to the engines, record the environment, run the matrix
  merge  join per-engine run folders into one (see merge.py)
"""
from __future__ import annotations

import argparse
import json
import logging
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Callable

from dbrecovery.config import (
    BACKUP_DIR,
    DATA_RAW_DIR,
    DATASET_SIZES,
    PROJECT_ROOT,
    REPETITIONS,
    RESULTS_DIR,
    SIZE_ORDERS,
    WARMUP_RUNS,
    load_mongo_config,
    load_mysql_config,
)
from dbrecovery.data.tables import Tables
from dbrecovery.experiments import environment
from dbrecovery.experiments.base import Engine
from dbrecovery.experiments.results import ResultWriter
from dbrecovery.experiments.runner import Plan, run_experiment

log = logging.getLogger(__name__)
ENGINE_NAMES = ("mysql", "mongodb")
KNOWN_SIZES = tuple(SIZE_ORDERS) + tuple(s for s in DATASET_SIZES if s not in SIZE_ORDERS)   # + "1k" (smoke test)


# ------------------------------------------------------------------ arguments
def _csv_list(value: str, allowed: tuple[str, ...], what: str) -> tuple[str, ...]:
    """Parse "a,b" into ("a", "b"), refusing values outside `allowed`."""
    items = tuple(v.strip() for v in value.split(",") if v.strip())
    bad = [v for v in items if v not in allowed]
    if bad or not items:
        raise argparse.ArgumentTypeError(f"unknown {what} {bad or value!r}; choose from {', '.join(allowed)}")
    return items


def add_parser(sub) -> None:
    exp = sub.add_parser("experiment", help="run the backup/recovery experiment matrix")
    exp.add_argument("action", choices=("run", "merge"),
                     help="run: run the matrix; merge: join per-engine runs (--inputs) into --out")
    exp.add_argument("--engines", default=",".join(ENGINE_NAMES),
                     type=lambda v: _csv_list(v, ENGINE_NAMES, "engine"))
    exp.add_argument("--sizes", default=",".join(DATASET_SIZES),
                     type=lambda v: _csv_list(v, KNOWN_SIZES, "size"))
    exp.add_argument("--reps", type=int, default=REPETITIONS, help="measured repetitions per case")
    exp.add_argument("--warmup", type=int, default=WARMUP_RUNS, help="discarded warm-up runs")
    exp.add_argument("--no-corruption", action="store_true", help="skip the S4 corruption cases")
    exp.add_argument("--quick", action="store_true", help="smoke test: 1k orders, 1 run, no warm-up")
    exp.add_argument("--data-dir", type=Path, default=DATA_RAW_DIR)
    exp.add_argument("--out", type=Path, help="results folder (default results/run-<time>)")
    exp.add_argument("--resume", action="store_true", help="continue an interrupted run in --out")
    exp.add_argument("--inputs", type=Path, nargs="+", default=(), help="merge: the run folders to join")
    exp.set_defaults(fn=cmd_experiment)


def _plan(args: argparse.Namespace) -> Plan:
    if args.quick:
        return Plan(engines=args.engines, sizes=("1k",), repetitions=1, warmup=0,
                    corruption=not args.no_corruption)
    return Plan(engines=args.engines, sizes=args.sizes, repetitions=args.reps, warmup=args.warmup,
                corruption=not args.no_corruption)


def _absolute(path: Path) -> Path:
    return path if path.is_absolute() else PROJECT_ROOT / path


def _out_dir(args: argparse.Namespace) -> Path:
    if args.resume and not args.out:
        raise ValueError("--resume needs --out pointing at the run to continue")
    out = _absolute(args.out or RESULTS_DIR / f"run-{datetime.now():%Y%m%d-%H%M}")
    if (out / "raw.csv").exists() and not args.resume:
        raise ValueError(f"{out} already has results; add --resume to continue it or choose another --out")
    return out


def check_resume_plan(out: Path, plan: Plan) -> None:
    """Refuse to resume with different runs/warm-up/sizes: rep numbers would change meaning."""
    saved_file = out / "environment.json"
    if not saved_file.exists():
        return
    saved = json.loads(saved_file.read_text()).get("plan", {})
    current = json.loads(json.dumps(asdict(plan)))
    if saved != current:
        raise ValueError(f"{out} was started with a different plan {saved}; resume with the same options")


# ------------------------------------------------------------------ wiring
def _engines(names: tuple[str, ...]) -> dict[str, Engine]:
    """Connect to every selected server before starting, so a missing one fails immediately."""
    from dbrecovery.experiments.mongo_engine import MongoEngine
    from dbrecovery.experiments.mysql_engine import MySQLEngine

    factories: dict[str, Callable[[], Engine]] = {
        "mysql": lambda: MySQLEngine(load_mysql_config()),
        "mongodb": lambda: MongoEngine(load_mongo_config()),
    }
    return {name: factories[name]() for name in names}


def _always(engine: Engine) -> Callable[[], Engine]:
    return lambda: engine


def _datasets(data_dir: Path) -> Callable[[str], Tables]:
    """Read the Olist CSVs once; return a function that builds each size from them."""
    from dbrecovery.data.olist import build_dataset, load_olist

    full = load_olist(data_dir)
    return lambda size: build_dataset(full, size)


def _log_to_file(path: Path) -> None:
    handler = logging.FileHandler(path)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.getLogger("dbrecovery").addHandler(handler)


# ------------------------------------------------------------------ commands
def cmd_merge(args: argparse.Namespace) -> int:
    from dbrecovery.experiments.merge import merge_runs

    if not args.out:
        raise ValueError("merge needs --out for the combined run")
    rows = merge_runs([_absolute(p) for p in args.inputs], _absolute(args.out), tuple(args.sizes))
    print(f"Merged {rows} rows from {len(args.inputs)} runs into {_absolute(args.out) / 'raw.csv'}")
    return 0


def cmd_experiment(args: argparse.Namespace) -> int:
    if args.action == "merge":
        return cmd_merge(args)
    plan = _plan(args)
    out = _out_dir(args)
    if args.resume:
        check_resume_plan(out, plan)
    datasets = _datasets(args.data_dir)       # read the CSVs before touching any database
    engines = _engines(plan.engines)
    out.mkdir(parents=True, exist_ok=True)
    _log_to_file(out / "run.log")
    info = environment.collect(plan, {name: e.describe() for name, e in engines.items()})
    environment.write(out / ("environment.json" if not args.resume else "environment-resume.json"), info)
    log.info("Run %s: engines=%s sizes=%s runs=%d (warm-up %d) corruption=%s",
             out.name, ",".join(plan.engines), ",".join(plan.sizes), plan.runs, plan.warmup, plan.corruption)
    summary = run_experiment(
        plan, datasets=datasets, engines={n: _always(e) for n, e in engines.items()},
        writer=ResultWriter(out / "raw.csv"), work_root=BACKUP_DIR / "experiments",
    )
    print(f"Done: {summary.rows} rows written, {summary.errors} failed, {summary.skipped} already done.")
    print(f"Results: {out / 'raw.csv'}")
    return 1 if summary.errors else 0
