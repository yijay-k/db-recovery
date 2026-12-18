"""MySQL adapter for the experiment runner (wraps engines/mysql)."""
from __future__ import annotations

from contextlib import suppress
from pathlib import Path
from typing import Iterable, Sequence

import pymysql

from dbrecovery.config import DELETE_CHUNK, S2_TABLE, MySQLConfig
from dbrecovery.data.schema import ENTITY_BY_NAME, ORDER_ITEMS, ORDERS, PAYMENTS
from dbrecovery.data.tables import Tables
from dbrecovery.engines.mysql import backup, client, restore
from dbrecovery.experiments.base import Artifact, LogBackup
from dbrecovery.experiments.workload import Workload
from dbrecovery.integrity.fingerprint import Snapshot
from dbrecovery.util.proc import Measurement, path_size_bytes, tool_version

# technique -> (file name, gzip, single table)
LAYOUT = {
    "T1": ("full.sql", False, None),
    "T2": ("full.sql.gz", True, None),
    "T4": (f"{S2_TABLE}.sql", False, S2_TABLE),
}
SERVER_SETTINGS = ("version", "binlog_format", "innodb_buffer_pool_size",
                   "innodb_flush_log_at_trx_commit", "sync_binlog")


def _chunks(items: Sequence[str], size: int) -> Iterable[Sequence[str]]:
    for start in range(0, len(items), size):
        yield items[start:start + size]


class MySQLEngine:
    """The runner's Engine protocol (experiments/base.py) for MySQL."""

    name = "mysql"

    def __init__(self, cfg: MySQLConfig):
        self.cfg = cfg
        client.connect(cfg).close()            # fail fast if the bench accounts are missing
        self.pid = client.server_pid()

    def _execute(self, statements: Iterable[tuple[str, Sequence | None]], *, database: str | None,
                 many: bool = False) -> None:
        """Run statements in one transaction, binary-logged like real application traffic."""
        conn = client.connect(self.cfg, database=database)
        try:
            with conn.cursor() as cur:
                for sql, params in statements:
                    if many:
                        cur.executemany(sql, params)
                    else:
                        cur.execute(sql, params)
            conn.commit()
        except Exception:
            with suppress(pymysql.MySQLError):     # a dead connection must not hide the real error
                conn.rollback()
            raise
        finally:
            conn.close()

    def describe(self) -> dict:
        """Server settings and tool versions for environment.json."""
        conn = client.connect(self.cfg)
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT " + ", ".join(f"@@{s}" for s in SERVER_SETTINGS))
                values = cur.fetchone()
        finally:
            conn.close()
        tools = {t: tool_version(self.cfg.tool(t)) for t in ("mysqldump", "mysql", "mysqlbinlog")}
        return {"server": dict(zip(SERVER_SETTINGS, map(str, values), strict=True)), "tools": tools}

    def reset(self, tables: Tables) -> None:
        client.recreate_database(self.cfg)
        client.load_tables(self.cfg, tables)

    def snapshot(self) -> Snapshot:
        return client.snapshot(self.cfg)

    # ------------------------------------------------------------ backup / restore
    def backup(self, technique: str, work: Path) -> Artifact:
        name, gz, table = LAYOUT[technique]
        path = work / name
        m = backup.dump(self.cfg, path, gzip=gz, table=table, server_pid=self.pid)
        log_start = None if table else backup.source_position(path, gzip=gz)
        return Artifact(technique, path, gz, table, m, path_size_bytes(path), log_start)

    def restore(self, artifact: Artifact, *, check: bool = True) -> Measurement:
        return restore.restore(self.cfg, artifact.path, gzip=artifact.gzip, table=artifact.table,
                               server_pid=self.pid, check=check)

    # ------------------------------------------------------------ failures / workload
    def drop_database(self) -> None:
        self._execute([(f"DROP DATABASE IF EXISTS `{self.cfg.database}`", None)], database=None)

    def drop_table(self, name: str) -> None:
        if name not in ENTITY_BY_NAME:
            raise ValueError(f"Unknown table {name!r}")
        # products is referenced by order_items; an admin forcing the drop disables FK checks
        self._execute([("SET FOREIGN_KEY_CHECKS = 0", None), (f"DROP TABLE `{name}`", None)],
                      database=self.cfg.database)

    def apply_workload(self, workload: Workload) -> None:
        inserts = [(client.insert_sql(e), list(rows)) for e, rows in (
            (ORDERS, workload.new_orders), (ORDER_ITEMS, workload.new_items), (PAYMENTS, workload.new_payments),
        ) if rows]
        updates = [("UPDATE `orders` SET `status` = %s WHERE `order_id` = %s",
                    [(status, oid) for oid, status in workload.status_updates])]
        self._execute(inserts + (updates if workload.status_updates else []),
                      database=self.cfg.database, many=True)

    def incident_marker(self) -> tuple[str, int]:
        return client.binlog_position(self.cfg)

    def delete_orders(self, order_ids: Iterable[str]) -> None:
        ids = list(order_ids)
        statements = [
            (f"DELETE FROM `orders` WHERE `order_id` IN ({', '.join(['%s'] * len(chunk))})", list(chunk))
            for chunk in _chunks(ids, DELETE_CHUNK)
        ]
        self._execute(statements, database=self.cfg.database)   # one transaction; children cascade

    # ------------------------------------------------------------ PITR
    def backup_logs(self, artifact: Artifact, marker: tuple[str, int], work: Path) -> LogBackup:
        start_file, _ = artifact.log_start
        m, binlog_dir = backup.backup_binlogs(self.cfg, start_file, work / "binlogs", server_pid=self.pid)
        return LogBackup(m, ref=binlog_dir, size_bytes=path_size_bytes(binlog_dir))

    def replay(self, artifact: Artifact, logs: LogBackup, marker: tuple[str, int], work: Path) -> Measurement:
        start_file, start_pos = artifact.log_start
        stop_file, stop_pos = marker
        files = restore.binlog_range(client.binlog_files(self.cfg), start_file, stop_file)
        return restore.replay_binlog(self.cfg, logs.ref, files, start_pos, stop_pos, server_pid=self.pid)

    def corruption_target(self, artifact: Artifact) -> Path:
        return artifact.path
