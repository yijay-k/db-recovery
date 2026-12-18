"""MySQL recovery techniques: replay a dump; PITR from locally backed-up binlogs.

Restores and replays run as `bench_admin` (owns only the benchmark schemas) and
are not re-logged (sql_log_bin = 0).

PITR safety: binary logs are server-wide. `mysqlbinlog --database` filters
ONLY local log files (it is ignored for --read-from-remote-server), so replay
always works on the local copies from `backup.backup_binlogs`, and the decoded
SQL is checked to touch no other database before it is applied (fail closed).
"""
from __future__ import annotations

import re
from pathlib import Path

from dbrecovery.config import GZIP_BIN, TOOL_TIMEOUT_SECONDS, MySQLConfig
from dbrecovery.util.proc import Measurement, combine, run_pipeline
from dbrecovery.util.safety import ensure_inside_allowed
from dbrecovery.util.secrets import mysql_defaults_file

NO_RELOG = "--init-command=SET SESSION sql_log_bin = 0"
TABLE_MAP_RE = re.compile(r"Table_map: `([^`]+)`\.`")
USE_RE = re.compile(r"^use `([^`]+)`", re.IGNORECASE | re.MULTILINE)


class ReplayScopeError(RuntimeError):
    """Raised when decoded binlog events reference a database other than ours."""


def _mysql_client(cfg: MySQLConfig, defaults: Path, database: str | None = None) -> list[str]:
    args = [cfg.tool("mysql"), f"--defaults-extra-file={defaults}", NO_RELOG, "--batch"]
    return args + ([database] if database else [])


def restore(
    cfg: MySQLConfig,
    dump_file: Path,
    *,
    gzip: bool = False,
    table: str | None = None,
    server_pid: int | None = None,
    check: bool = True,
) -> Measurement:
    """Replay a mysqldump file. Single-table dumps need the target database named."""
    database = cfg.database if table else None
    with mysql_defaults_file(cfg.admin, cfg.host, cfg.port) as defaults:
        client = _mysql_client(cfg, defaults, database)
        if gzip:
            return run_pipeline([[GZIP_BIN, "-dc", str(dump_file)], client],
                                server_pid=server_pid, timeout=TOOL_TIMEOUT_SECONDS, check=check)
        return run_pipeline([client], stdin_path=dump_file, server_pid=server_pid,
                            timeout=TOOL_TIMEOUT_SECONDS, check=check)


def binlog_range(all_files: list[str], start_file: str, stop_file: str) -> list[str]:
    """The binlog files from `start_file` to `stop_file`, inclusive, in server order."""
    try:
        first, last = all_files.index(start_file), all_files.index(stop_file)
    except ValueError as exc:
        raise RuntimeError(f"Binlog file not available (purged or not backed up?): {exc}") from exc
    if last < first:
        raise RuntimeError("Stop position is before start position")
    return all_files[first:last + 1]


def foreign_databases(sql_text: str, database: str) -> set[str]:
    """Databases other than `database` that decoded binlog SQL refers to."""
    names = set(TABLE_MAP_RE.findall(sql_text)) | set(USE_RE.findall(sql_text))
    return names - {database}


def replay_binlog(
    cfg: MySQLConfig,
    binlog_dir: Path,
    files: list[str],
    start_pos: int,
    stop_pos: int,
    *,
    server_pid: int | None = None,
) -> Measurement:
    """Decode (filtered) local binlogs, verify scope, then apply. Timed as one step."""
    binlog_dir = ensure_inside_allowed(binlog_dir)
    decoded = binlog_dir / "replay.sql"
    decode = run_pipeline([[
        cfg.tool("mysqlbinlog"),
        "--no-defaults",
        "--skip-gtids",                      # re-apply although the GTIDs were executed before
        f"--database={cfg.database}",        # effective: these are local files
        f"--start-position={start_pos}",
        f"--stop-position={stop_pos}",
        *(str(binlog_dir / f) for f in files),
    ]], stdout_path=decoded, server_pid=server_pid, timeout=TOOL_TIMEOUT_SECONDS)
    foreign = foreign_databases(decoded.read_text(encoding="utf-8", errors="replace"), cfg.database)
    if foreign:
        raise ReplayScopeError(f"Refusing to replay: events for other databases {sorted(foreign)}")
    with mysql_defaults_file(cfg.admin, cfg.host, cfg.port) as defaults:
        apply = run_pipeline([_mysql_client(cfg, defaults)], stdin_path=decoded,
                             server_pid=server_pid, timeout=TOOL_TIMEOUT_SECONDS)
    return combine(decode, apply)
