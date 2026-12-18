"""Command-line entry point: `python -m dbrecovery <command>`.

  env                  create/complete .env (random bench passwords; never overwrites)
  doctor               check tools, settings, servers and dataset; say what to fix
  mongo start|stop|status
  mysql setup          create least-privilege accounts (needs MYSQL_ROOT_PASSWORD once)
  data summary         load Olist and print row counts for every experiment size
  run                  run the experiment (S1-S4 x sizes x repetitions) -> results/raw_results.csv
  analyse              mean/SD tables + charts -> results/summary.csv, results/tables.md, charts/
"""
from __future__ import annotations

import argparse
import logging
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from dbrecovery.config import (
    DATA_RAW_DIR,
    DATASET_SIZES,
    GZIP_BIN,
    ConfigError,
    load_mongo_config,
    load_mysql_config,
)

log = logging.getLogger("dbrecovery")


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


def _try(name: str, fn: Callable[[], str]) -> Check:
    try:
        return Check(name, True, fn())
    except Exception as exc:  # doctor must report every failure, never crash
        return Check(name, False, f"{type(exc).__name__}: {exc}")


def _tools() -> str:
    mysql, mongo = load_mysql_config(), load_mongo_config()
    needed = [mysql.tool(t) for t in ("mysql", "mysqldump", "mysqlbinlog")]
    needed += [mongo.tool(t) for t in ("mongod", "mongodump", "mongorestore")] + [GZIP_BIN]
    missing = [t for t in needed if not (Path(t).exists() or shutil.which(t))]
    if missing:
        raise FileNotFoundError(", ".join(missing))
    return f"{len(needed)} tools found"


def _mongo() -> str:
    from dbrecovery.engines.mongo import client, server

    cfg = load_mongo_config()
    state = server.status(cfg)
    if not state["running"]:
        raise RuntimeError("not running - run: make mongo-start")
    if not state["primary"]:
        raise RuntimeError("running but not primary yet")
    return f"port {cfg.port}, replica set {state['replica_set']}, mongod pid {client.server_pid(cfg)}"


def _mysql() -> str:
    from dbrecovery.engines.mysql import client

    cfg = load_mysql_config()
    try:
        client.connect(cfg).close()
    except Exception as exc:
        hint = "set MYSQL_ROOT_PASSWORD in .env, then run: make mysql-setup"
        raise RuntimeError(f"cannot log in as {cfg.admin.user} ({hint})") from exc
    file, pos = client.binlog_position(cfg)
    return f"{cfg.admin.user}/{cfg.backup.user} OK, binlog at {file}:{pos}, mysqld pid {client.server_pid()}"


def _dataset() -> str:
    from dbrecovery.data.olist import OLIST_SOURCES

    missing = [f for f in OLIST_SOURCES if not (DATA_RAW_DIR / f).exists()]
    if missing:
        raise FileNotFoundError(f"{len(missing)} Olist CSVs missing from {DATA_RAW_DIR}")
    return f"all {len(OLIST_SOURCES)} Olist CSVs present"


def cmd_doctor(_: argparse.Namespace) -> int:
    checks = [
        _try("settings (.env)", lambda: (load_mysql_config(), load_mongo_config()) and "loaded"),
        _try("command-line tools", _tools),
        _try("MongoDB", _mongo),
        _try("MySQL", _mysql),
        _try("Olist dataset", _dataset),
    ]
    for c in checks:
        print(f"[{'OK ' if c.ok else 'FAIL'}] {c.name:20} {c.detail}")
    return 0 if all(c.ok for c in checks) else 1


def cmd_env(_: argparse.Namespace) -> int:
    from dbrecovery.config import PROJECT_ROOT
    from dbrecovery.envfile import ensure_env

    changed = ensure_env(PROJECT_ROOT / ".env.example", PROJECT_ROOT / ".env")
    print(f".env ready ({len(changed)} setting(s) added/filled)." if changed else ".env already complete.")
    print("Next: open .env and type your MySQL root password after MYSQL_ROOT_PASSWORD= (only you can do this).")
    return 0


def cmd_mongo(args: argparse.Namespace) -> int:
    from dbrecovery.engines.mongo import server

    cfg = load_mongo_config()
    if args.action == "start":
        server.start(cfg)
        print(f"MongoDB ready on {cfg.host}:{cfg.port} (replica set {cfg.replset})")
    elif args.action == "stop":
        print("MongoDB stopped" if server.stop(cfg) else "MongoDB was not running")
    else:
        print(server.status(cfg))
    return 0


def cmd_mysql(_: argparse.Namespace) -> int:
    from dbrecovery.engines.mysql.setup import run_setup

    settings = run_setup(load_mysql_config())
    print(f"MySQL accounts ready. Server: {settings}")
    return 0


def cmd_data(_: argparse.Namespace) -> int:
    from dbrecovery.data.olist import build_dataset, load_olist
    from dbrecovery.data.tables import referential_errors

    full = load_olist(DATA_RAW_DIR)
    print(f"{'size':8} {'orders':>9} {'total rows':>11}  FK errors")
    for size in DATASET_SIZES:
        tables = build_dataset(full, size)
        print(f"{size:8} {tables.counts()['orders']:>9} {tables.total_rows():>11}  "
              f"{len(referential_errors(tables))}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    from dbrecovery.config import DATASET_SIZES, REPETITIONS, RESULTS_DIR, SIZE_ORDERS, WARMUP_RUNS
    from dbrecovery.data.olist import load_olist
    from dbrecovery.experiment.adapters import make_adapters
    from dbrecovery.experiment.runner import Plan, run_experiment

    allowed = set(DATASET_SIZES) | set(SIZE_ORDERS)
    bad = [z for z in args.sizes if z not in allowed]
    if bad:
        raise ValueError(f"Unknown size(s) {bad}; choose from {sorted(allowed)}")
    out_dir = Path(args.out) if args.out else RESULTS_DIR
    plan = Plan(engines=tuple(args.engines), sizes=tuple(args.sizes),
                reps=REPETITIONS if args.reps is None else args.reps,
                warmup=WARMUP_RUNS if args.warmup is None else args.warmup, out_dir=out_dir)
    data_dir = Path(args.data) if args.data else DATA_RAW_DIR
    summary = run_experiment(plan, make_adapters(list(args.engines)), lambda: load_olist(data_dir))
    print(f"Finished: {summary['ran']} repetition(s) run, {summary['failed']} failed, "
          f"{summary['skipped']} already done. Raw results: {out_dir / 'raw_results.csv'}")
    if summary["failed"]:
        print("Some repetitions failed (see failed_reps.csv). Run the same command again to retry them.")
    return 1 if summary["failed"] else 0


def cmd_analyse(args: argparse.Namespace) -> int:
    from dbrecovery.analysis.charts import make_charts
    from dbrecovery.analysis.summary import write_summary
    from dbrecovery.config import CHARTS_DIR, RESULTS_DIR

    results = Path(args.results) if args.results else RESULTS_DIR
    charts_dir = Path(args.charts) if args.charts else CHARTS_DIR
    _, summary = write_summary(results / "raw_results.csv", results)
    charts = make_charts(summary, charts_dir)
    print(f"Wrote {results / 'summary.csv'}, {results / 'tables.md'} and {len(charts)} chart(s) in {charts_dir}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dbrecovery", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("env", help="create/complete .env").set_defaults(fn=cmd_env)
    sub.add_parser("doctor", help="check the environment").set_defaults(fn=cmd_doctor)
    mongo = sub.add_parser("mongo", help="manage the local MongoDB replica set")
    mongo.add_argument("action", choices=("start", "stop", "status"))
    mongo.set_defaults(fn=cmd_mongo)
    mysql = sub.add_parser("mysql", help="MySQL account setup")
    mysql.add_argument("action", choices=("setup",))
    mysql.set_defaults(fn=cmd_mysql)
    data = sub.add_parser("data", help="dataset utilities")
    data.add_argument("action", choices=("summary",))
    data.set_defaults(fn=cmd_data)
    run = sub.add_parser("run", help="run the experiment; safe to re-run (skips finished repetitions)")
    run.add_argument("--engines", nargs="+", default=["mysql", "mongodb"], choices=["mysql", "mongodb"])
    run.add_argument("--sizes", nargs="+", default=list(DATASET_SIZES))
    run.add_argument("--reps", type=int, default=None, help="measured repetitions (default 5)")
    run.add_argument("--warmup", type=int, default=None, help="warm-up repetitions (default 1)")
    run.add_argument("--out", default=None, help="results folder (default results/)")
    run.add_argument("--data", default=None, help="folder with the olist_*.csv files (default data/raw/)")
    run.set_defaults(fn=cmd_run)
    analyse = sub.add_parser("analyse", help="mean/SD tables and charts from raw_results.csv")
    analyse.add_argument("--results", default=None, help="results folder (default results/)")
    analyse.add_argument("--charts", default=None, help="charts folder (default charts/)")
    analyse.set_defaults(fn=cmd_analyse)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s %(name)s: %(message)s")
    try:
        return args.fn(args)
    except ConfigError as exc:
        log.error("Configuration problem: %s", exc)
    except Exception as exc:  # top-level: one readable line, full trace with -v
        log.error("%s: %s", type(exc).__name__, exc, exc_info=args.verbose)
    return 1


if __name__ == "__main__":
    sys.exit(main())
