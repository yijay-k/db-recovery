"""MongoDB backup techniques (mongodump) and oplog helpers for PITR.

All dumps run as `bench_backup` (built-in `backup` role only).

Consistency note: `mongodump --db` (unlike `mysqldump --single-transaction`)
is NOT a point-in-time snapshot if writes happen during the dump; `--oplog`
fixes that but only works for whole-instance dumps. The experiment therefore
takes base backups while the database is quiescent, captures the oplog
timestamp *before* the dump, and states this in the method.
"""
from __future__ import annotations

import json
from pathlib import Path

from bson.timestamp import Timestamp
from pymongo import DESCENDING, MongoClient

from dbrecovery.config import TOOL_TIMEOUT_SECONDS, MongoConfig
from dbrecovery.engines.mongo.tools import tool_args
from dbrecovery.util.proc import Measurement, ToolError, run_pipeline
from dbrecovery.util.safety import fresh_dir, remove_path
from dbrecovery.util.secrets import mongo_tool_config


def dump(
    cfg: MongoConfig,
    out_dir: Path,
    *,
    gzip: bool = False,
    collection: str | None = None,
    server_pid: int | None = None,
) -> Measurement:
    """T1 (plain), T2 (gzip=True) or T4 (collection=...) logical backup."""
    fresh_dir(out_dir)
    try:
        with mongo_tool_config(cfg.backup.password) as conf:
            args = tool_args(cfg, "mongodump", cfg.backup, conf) + [f"--db={cfg.database}", f"--out={out_dir}"]
            if collection:
                args.append(f"--collection={collection}")
            if gzip:
                args.append("--gzip")
            return run_pipeline([args], durable_path=out_dir, server_pid=server_pid,
                                timeout=TOOL_TIMEOUT_SECONDS)
    except ToolError:
        remove_path(out_dir)
        raise


# ------------------------------------------------------------------ oplog / PITR
def _backup_client(cfg: MongoConfig) -> MongoClient:
    return MongoClient(cfg.uri(cfg.backup), serverSelectionTimeoutMS=10_000)


def latest_oplog_ts(cfg: MongoConfig) -> Timestamp:
    """Timestamp of the newest oplog entry (any database)."""
    with _backup_client(cfg) as client:
        entry = client.local["oplog.rs"].find_one({}, sort=[("$natural", DESCENDING)])
        if entry is None:
            raise RuntimeError("Oplog is empty - is the replica set initiated?")
        return entry["ts"]


def touches_db(database: str) -> dict:
    """Oplog filter: plain ops on the DB, or batched applyOps that contain them."""
    prefix = f"^{database}\\."
    return {"$or": [{"ns": {"$regex": prefix}}, {"o.applyOps.ns": {"$regex": prefix}}]}


def first_op_after(cfg: MongoConfig, ts: Timestamp) -> Timestamp:
    """Locate the first oplog entry touching the bench DB after `ts` (the bad operation)."""
    query = {"ts": {"$gt": ts}, **touches_db(cfg.database)}
    with _backup_client(cfg) as client:
        entry = client.local["oplog.rs"].find_one(query, sort=[("ts", 1)])
        if entry is None:
            raise RuntimeError("No operation found after the given oplog timestamp")
        return entry["ts"]


def dump_oplog_since(
    cfg: MongoConfig, since: Timestamp, out_dir: Path, *, server_pid: int | None = None,
) -> tuple[Measurement, Path]:
    """Incremental log backup: oplog entries for the bench DB newer than `since`."""
    fresh_dir(out_dir)
    query = {"ts": {"$gt": {"$timestamp": {"t": since.time, "i": since.inc}}}, **touches_db(cfg.database)}
    query_file = out_dir / "query.json"
    query_file.write_text(json.dumps(query))
    try:
        with mongo_tool_config(cfg.backup.password) as conf:
            args = tool_args(cfg, "mongodump", cfg.backup, conf) + [
                "--db=local", "--collection=oplog.rs", f"--queryFile={query_file}", f"--out={out_dir}",
            ]
            measurement = run_pipeline([args], durable_path=out_dir, server_pid=server_pid,
                                       timeout=TOOL_TIMEOUT_SECONDS)
    except ToolError:
        remove_path(out_dir)
        raise
    finally:
        query_file.unlink(missing_ok=True)
    return measurement, out_dir / "local" / "oplog.rs.bson"
