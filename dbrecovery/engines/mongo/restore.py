"""MongoDB recovery techniques (mongorestore, oplog replay).

Full/partial restores run as `bench_restore` (built-in `restore` role).
Oplog replay runs as `bench_pitr`, because MongoDB documents that
`mongorestore --oplogReplay` requires anyAction on anyResource - effectively a
superuser. That privilege gap is one of the access-control findings.
"""
from __future__ import annotations

from pathlib import Path

from bson.timestamp import Timestamp

from dbrecovery.config import TOOL_TIMEOUT_SECONDS, MongoConfig
from dbrecovery.engines.mongo.tools import tool_args
from dbrecovery.util.proc import Measurement, run_pipeline
from dbrecovery.util.safety import fresh_dir
from dbrecovery.util.secrets import mongo_tool_config


def restore(
    cfg: MongoConfig,
    dump_dir: Path,
    *,
    gzip: bool = False,
    collection: str | None = None,
    server_pid: int | None = None,
    check: bool = True,
) -> Measurement:
    """Restore a mongodump directory into cfg.database, dropping target collections first."""
    ns = f"{cfg.database}.{collection}" if collection else f"{cfg.database}.*"
    with mongo_tool_config(cfg.restore.password) as conf:
        args = tool_args(cfg, "mongorestore", cfg.restore, conf) + [f"--nsInclude={ns}", "--drop"]
        if gzip:
            args.append("--gzip")
        args.append(str(dump_dir))
        return run_pipeline([args], server_pid=server_pid, timeout=TOOL_TIMEOUT_SECONDS, check=check)


def replay_oplog(
    cfg: MongoConfig,
    oplog_file: Path,
    limit: Timestamp,
    work_dir: Path,
    *,
    server_pid: int | None = None,
) -> Measurement:
    """Replay oplog entries strictly before `limit` (the bad operation)."""
    empty = fresh_dir(work_dir / "empty-dump")
    with mongo_tool_config(cfg.pitr.password) as conf:
        args = tool_args(cfg, "mongorestore", cfg.pitr, conf) + [
            "--oplogReplay",
            f"--oplogFile={oplog_file}",
            f"--oplogLimit={limit.time}:{limit.inc}",
            str(empty),
        ]
        return run_pipeline([args], server_pid=server_pid, timeout=TOOL_TIMEOUT_SECONDS)
