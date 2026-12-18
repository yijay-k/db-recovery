"""Command-line entry point: `python -m dbrecovery <command>`.

  env                  create/complete .env (random bench passwords; never overwrites)
  doctor               check tools, settings, servers and dataset; say what to fix
  mongo start|stop|status
  mysql setup          create least-privilege accounts (needs MYSQL_ROOT_PASSWORD once)
  data summary         load Olist and print row counts for every experiment size
  experiment run       run the backup/recovery matrix and write results/<run>/raw.csv
  experiment merge     join per-engine runs into one run folder
  analyse              tables, charts and RESULTS.md for a run (--readme: update README)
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
    PROJECT_ROOT,
    ConfigError,
    load_mongo_config,
    load_mysql_config,
)

log = logging.getLogger("dbrecovery")

# The database engine modules are imported inside the commands that use them.


# ------------------------------------------------------------------ doctor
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
    """Every external tool the experiment runs is installed."""
    mysql, mongo = load_mysql_config(), load_mongo_config()
    needed = [mysql.tool(t) for t in ("mysql", "mysqldump", "mysqlbinlog")]
    needed += [mongo.tool(t) for t in ("mongod", "mongodump", "mongorestore")] + [GZIP_BIN]
    missing = [t for t in needed if not (Path(t).exists() or shutil.which(t))]
    if missing:
        raise FileNotFoundError(", ".join(missing))
    return f"{len(needed)} tools found"


def _mongo() -> str:
    """The project's MongoDB is up and primary."""
    from dbrecovery.engines.mongo import client, server

    cfg = load_mongo_config()
    state = server.status(cfg)
    if not state["running"]:
        raise RuntimeError("not running - run: make mongo-start")
    if not state["primary"]:
        raise RuntimeError("running but not primary yet")
    return f"port {cfg.port}, replica set {state['replica_set']}, mongod pid {client.server_pid(cfg)}"


def _mysql() -> str:
    """The bench accounts can log in and binary logging works."""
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
    """The Olist CSVs are in data/raw."""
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


# ------------------------------------------------------------------ other commands
def cmd_env(_: argparse.Namespace) -> int:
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


# ------------------------------------------------------------------ entry point
def build_parser() -> argparse.ArgumentParser:
    from dbrecovery.analysis.report import add_parser as add_analyse_parser
    from dbrecovery.experiments.command import add_parser as add_experiment_parser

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
    add_experiment_parser(sub)
    add_analyse_parser(sub)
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
