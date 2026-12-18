"""MySQL backup techniques, run as the least-privilege `bench_backup` user.

  dump()          T1 full / T2 gzip / T4 single-table logical backup (mysqldump)
  backup_binlogs  incremental log backup for PITR: copies the server's binary
                  logs to local files (`mysqlbinlog --read-from-remote-server
                  --raw`), as a DBA's binlog-streaming backup would.

Locking note: `--single-transaction --source-data=2` briefly takes a
server-wide FLUSH TABLES WITH READ LOCK to read consistent binlog coordinates.
Experiments therefore run on an otherwise idle server.
"""
from __future__ import annotations

import gzip as gzip_mod
import re
from pathlib import Path

from dbrecovery.config import GZIP_BIN, TOOL_TIMEOUT_SECONDS, MySQLConfig
from dbrecovery.util.proc import Measurement, ToolError, run_pipeline
from dbrecovery.util.safety import ensure_inside_allowed, fresh_dir, remove_path
from dbrecovery.util.secrets import mysql_defaults_file

SOURCE_POS_RE = re.compile(
    r"CHANGE (?:REPLICATION SOURCE|MASTER) TO (?:SOURCE|MASTER)_LOG_FILE='(?P<file>[^']+)', "
    r"(?:SOURCE|MASTER)_LOG_POS=(?P<pos>\d+)"
)
HEADER_LINES_TO_SCAN = 200
GZIP_LEVEL = "-6"  # same default level as mongodump --gzip (Go compress/gzip default)


def dump_args(cfg: MySQLConfig, defaults: Path, *, table: str | None = None) -> list[str]:
    """mysqldump command for the whole database, or for one `table`."""
    args = [
        cfg.tool("mysqldump"),
        f"--defaults-extra-file={defaults}",   # must be the first option
        "--single-transaction",                 # consistent InnoDB snapshot, no table locks
        "--set-gtid-purged=OFF",
        "--no-tablespaces",
        "--triggers",
        "--hex-blob",
    ]
    if table:
        return args + [cfg.database, table]
    # --source-data=2 records the binlog coordinates (as a comment) for PITR
    return args + ["--source-data=2", "--databases", cfg.database]


def dump(
    cfg: MySQLConfig,
    out_file: Path,
    *,
    gzip: bool = False,
    table: str | None = None,
    server_pid: int | None = None,
) -> Measurement:
    """Logical backup to one file, fsynced before the clock stops."""
    out_file = ensure_inside_allowed(out_file)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        with mysql_defaults_file(cfg.backup, cfg.host, cfg.port) as defaults:
            commands = [dump_args(cfg, defaults, table=table)]
            if gzip:
                commands.append([GZIP_BIN, GZIP_LEVEL])
            return run_pipeline(commands, stdout_path=out_file, durable_path=out_file,
                                server_pid=server_pid, timeout=TOOL_TIMEOUT_SECONDS)
    except ToolError:
        remove_path(out_file)
        raise


def source_position(dump_file: Path, *, gzip: bool = False) -> tuple[str, int]:
    """Binlog file/position written into the dump header by --source-data=2."""
    opener = gzip_mod.open if gzip else open
    with opener(dump_file, "rt", encoding="utf-8", errors="replace") as fh:
        for _, line in zip(range(HEADER_LINES_TO_SCAN), fh, strict=False):
            match = SOURCE_POS_RE.search(line)
            if match:
                return match["file"], int(match["pos"])
    raise RuntimeError(f"No binlog coordinates in {dump_file.name} (was --source-data used?)")


def backup_binlogs(
    cfg: MySQLConfig,
    first_file: str,
    out_dir: Path,
    *,
    server_pid: int | None = None,
) -> tuple[Measurement, Path]:
    """Copy binary logs from `first_file` up to the newest one into `out_dir` (raw format)."""
    out_dir = fresh_dir(out_dir)
    try:
        with mysql_defaults_file(cfg.backup, cfg.host, cfg.port) as defaults:
            args = [
                cfg.tool("mysqlbinlog"),
                f"--defaults-extra-file={defaults}",
                "--read-from-remote-server",
                "--raw",
                "--to-last-log",
                f"--result-file={out_dir}/",
                first_file,
            ]
            measurement = run_pipeline([args], durable_path=out_dir, server_pid=server_pid,
                                       timeout=TOOL_TIMEOUT_SECONDS)
    except ToolError:
        remove_path(out_dir)
        raise
    return measurement, out_dir
