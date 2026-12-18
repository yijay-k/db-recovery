"""MySQL data access: recreate the benchmark schema, bulk-load, snapshot.

Bulk loading and restores run with session binary logging OFF
(`SET sql_log_bin = 0`) so base data is not re-logged; the simulated workload
(post-backup writes, accidental delete) runs with it ON so it can be replayed
for point-in-time recovery.
"""
from __future__ import annotations

import logging
from pathlib import Path

import psutil
import pymysql
from pymysql.cursors import SSCursor

from dbrecovery.config import LOAD_BATCH_SIZE, Credentials, MySQLConfig
from dbrecovery.data.schema import ENTITIES, Entity
from dbrecovery.data.tables import Tables
from dbrecovery.integrity.fingerprint import Fingerprinter, TableFingerprint

log = logging.getLogger(__name__)
SCHEMA_FILE = Path(__file__).with_name("schema.sql")


def connect(cfg: MySQLConfig, creds: Credentials | None = None, database: str | None = None,
            log_bin: bool = True) -> pymysql.connections.Connection:
    """Open a connection (bench_admin by default). `log_bin=False` keeps its writes out of the binlog."""
    conn = pymysql.connect(
        host=cfg.host, port=cfg.port,
        user=(creds or cfg.admin).user, password=(creds or cfg.admin).password,
        database=database, charset="utf8mb4", autocommit=False, connect_timeout=10,
    )
    if not log_bin:
        with conn.cursor() as cur:
            cur.execute("SET SESSION sql_log_bin = 0")
    return conn


def schema_statements() -> list[str]:
    """The CREATE TABLE statements in schema.sql, without comments."""
    text = "\n".join(
        line for line in SCHEMA_FILE.read_text().splitlines() if not line.strip().startswith("--")
    )
    return [s.strip() for s in text.split(";") if s.strip()]


def recreate_database(cfg: MySQLConfig) -> None:
    """Drop the benchmark database and create it again with empty tables."""
    conn = connect(cfg, log_bin=False)
    try:
        with conn.cursor() as cur:
            cur.execute(f"DROP DATABASE IF EXISTS `{cfg.database}`")
            cur.execute(f"CREATE DATABASE `{cfg.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_bin")
            cur.execute(f"USE `{cfg.database}`")
            for stmt in schema_statements():
                cur.execute(stmt)
        conn.commit()
    finally:
        conn.close()


def insert_sql(entity: Entity) -> str:
    """Parameterised INSERT for all of an entity's columns."""
    cols = ", ".join(f"`{c}`" for c in entity.columns)
    marks = ", ".join(["%s"] * len(entity.columns))
    return f"INSERT INTO `{entity.name}` ({cols}) VALUES ({marks})"


def load_tables(cfg: MySQLConfig, tables: Tables, batch_size: int = LOAD_BATCH_SIZE) -> dict[str, int]:
    """Batched multi-row INSERTs, committed per batch (bounded undo log)."""
    conn = connect(cfg, database=cfg.database, log_bin=False)
    counts = {}
    try:
        with conn.cursor() as cur:
            for entity in ENTITIES:
                rows = tables.rows[entity.name]
                sql = insert_sql(entity)
                for start in range(0, len(rows), batch_size):
                    cur.executemany(sql, rows[start:start + batch_size])
                    conn.commit()
                counts[entity.name] = len(rows)
    except pymysql.MySQLError:
        conn.rollback()
        raise
    finally:
        conn.close()
    log.info("MySQL loaded %s", counts)
    return counts


def existing_tables(cfg: MySQLConfig) -> set[str]:
    """Names of the tables that currently exist in the benchmark database."""
    conn = connect(cfg)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = %s",
                        (cfg.database,))
            return {r[0] for r in cur.fetchall()}
    finally:
        conn.close()


def snapshot(cfg: MySQLConfig) -> dict[str, TableFingerprint]:
    """Stream every table through an unbuffered cursor in one consistent read view."""
    present = existing_tables(cfg)
    result = {e.name: Fingerprinter(e).result() for e in ENTITIES if e.name not in present}
    if not present:
        return result
    conn = connect(cfg, database=cfg.database)
    try:
        with conn.cursor() as cur:
            cur.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        for entity in ENTITIES:
            if entity.name not in present:
                continue
            fp = Fingerprinter(entity)
            cols = ", ".join(f"`{c}`" for c in entity.columns)
            with conn.cursor(SSCursor) as cur:
                cur.execute(f"SELECT {cols} FROM `{entity.name}`")
                fp.add_all(cur)
            result[entity.name] = fp.result()
        conn.commit()
    finally:
        conn.close()
    return result


def table_counts(cfg: MySQLConfig) -> dict[str, int]:
    """Row count per table (0 for a missing one)."""
    present = existing_tables(cfg)
    out = {e.name: 0 for e in ENTITIES}
    if not present:
        return out
    conn = connect(cfg, database=cfg.database)
    try:
        with conn.cursor() as cur:
            for e in ENTITIES:
                if e.name in present:
                    cur.execute(f"SELECT COUNT(*) FROM `{e.name}`")
                    out[e.name] = cur.fetchone()[0]
        return out
    finally:
        conn.close()


def checksum_tables(cfg: MySQLConfig) -> dict[str, int | None]:
    """MySQL's native CHECKSUM TABLE values."""
    conn = connect(cfg, database=cfg.database)
    try:
        with conn.cursor() as cur:
            cur.execute("CHECKSUM TABLE " + ", ".join(f"`{e.name}`" for e in ENTITIES))
            return {row[0].split(".", 1)[1]: row[1] for row in cur.fetchall()}
    finally:
        conn.close()


def _backup_query(cfg: MySQLConfig, sql: str) -> list[tuple]:
    conn = connect(cfg, creds=cfg.backup)
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            return list(cur.fetchall())
    finally:
        conn.close()


def binlog_position(cfg: MySQLConfig) -> tuple[str, int]:
    """Current binary log file and position (MySQL 8.4+/9.x syntax)."""
    rows = _backup_query(cfg, "SHOW BINARY LOG STATUS")
    if not rows:
        raise RuntimeError("Binary logging is disabled (log_bin=OFF)")
    return rows[0][0], int(rows[0][1])


def binlog_files(cfg: MySQLConfig) -> list[str]:
    """Binary log file names the server still has, oldest first."""
    return [r[0] for r in _backup_query(cfg, "SHOW BINARY LOGS")]


def server_pid() -> int:
    """mysqld's pid. Found by name: its pid file is not readable by normal users."""
    pids = [p.pid for p in psutil.process_iter(["name"]) if p.info["name"] == "mysqld"]
    if len(pids) != 1:
        raise RuntimeError(f"Expected one mysqld process, found {len(pids)}")
    return pids[0]
