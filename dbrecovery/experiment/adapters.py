"""One uniform interface over the MySQL and MongoDB engine modules.

The runner only talks to `EngineAdapter`, so both databases go through exactly
the same steps in the same order. Each method is a thin call into
`dbrecovery.engines.<db>`; nothing here re-implements backup or restore logic.

Backup techniques: T1 full, T2 gzip, T4 one table/collection (PARTIAL_TARGET).
PITR (T3) is split into the steps the S3 scenario needs: base backup with a log
marker, the workload, the log backup, and the base restore + log replay.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Protocol

from dbrecovery.config import MongoConfig, MySQLConfig
from dbrecovery.data.document_model import order_document
from dbrecovery.data.schema import ORDER_ITEMS, ORDERS, PAYMENTS
from dbrecovery.data.tables import Tables
from dbrecovery.experiment.workload import UPDATED_STATUS, Workload, chunks
from dbrecovery.integrity.fingerprint import TableFingerprint
from dbrecovery.integrity.manifest import largest_file
from dbrecovery.util.proc import Measurement, combine

PARTIAL_TARGET = "products"      # T4/S2: same logical entity in both databases


@dataclass(frozen=True)
class PitrBase:
    """A base backup plus the log position it starts from."""
    path: Path
    start: Any                   # MySQL: (binlog file, pos); MongoDB: oplog Timestamp


class EngineAdapter(Protocol):
    name: str

    def version(self) -> str: ...
    def server_pid(self) -> int | None: ...
    def reset(self, tables: Tables) -> None: ...
    def snapshot(self) -> dict[str, TableFingerprint]: ...
    def drop_database(self) -> None: ...
    def drop_partial(self) -> None: ...
    def backup_path(self, root: Path, technique: str) -> Path: ...
    def backup(self, technique: str, out: Path, pid: int | None) -> Measurement: ...
    def restore(self, technique: str, path: Path, pid: int | None, *, check: bool = True) -> Measurement: ...
    def corruption_target(self, technique: str, path: Path) -> Path: ...
    def pitr_base(self, out: Path, pid: int | None) -> tuple[Measurement, PitrBase]: ...
    def apply_writes(self, workload: Workload) -> None: ...
    def log_marker(self) -> Any: ...
    def accidental_delete(self, workload: Workload) -> None: ...
    def stop_point(self, before_delete: Any) -> Any: ...
    def backup_logs(self, base: PitrBase, out: Path, pid: int | None) -> tuple[Measurement, Path]: ...
    def pitr_restore(self, base: PitrBase, logs: Path, stop: Any, work: Path,
                     pid: int | None) -> Measurement: ...


# ======================================================================= MySQL
class MySQLAdapter:
    name = "mysql"

    def __init__(self, cfg: MySQLConfig):
        from dbrecovery.engines.mysql import backup, client, restore
        self.cfg, self._b, self._c, self._r = cfg, backup, client, restore

    def _exec(self, *statements: tuple[str, tuple] | str, log_bin: bool = True) -> None:
        conn = self._c.connect(self.cfg, database=self.cfg.database, log_bin=log_bin)
        try:
            with conn.cursor() as cur:
                for stmt in statements:
                    if isinstance(stmt, tuple):
                        cur.execute(*stmt)
                    else:
                        cur.execute(stmt)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def version(self) -> str:
        conn = self._c.connect(self.cfg)
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT VERSION()")
                return str(cur.fetchone()[0])
        finally:
            conn.close()

    def server_pid(self) -> int | None:
        return self._c.server_pid()

    def reset(self, tables: Tables) -> None:
        self._c.recreate_database(self.cfg)
        self._c.load_tables(self.cfg, tables)

    def snapshot(self) -> dict[str, TableFingerprint]:
        return self._c.snapshot(self.cfg)

    def drop_database(self) -> None:
        conn = self._c.connect(self.cfg, log_bin=False)
        try:
            with conn.cursor() as cur:
                cur.execute(f"DROP DATABASE IF EXISTS `{self.cfg.database}`")
        finally:
            conn.close()

    def drop_partial(self) -> None:
        # Someone disables FK checks and drops a referenced table (as in the integration test).
        self._exec("SET FOREIGN_KEY_CHECKS = 0", f"DROP TABLE `{PARTIAL_TARGET}`", log_bin=False)

    def backup_path(self, root: Path, technique: str) -> Path:
        return root / {"T1": "full.sql", "T2": "full.sql.gz", "T4": f"{PARTIAL_TARGET}.sql",
                       "T3": "pitr-base.sql"}[technique]

    def backup(self, technique: str, out: Path, pid: int | None) -> Measurement:
        return self._b.dump(self.cfg, out, gzip=technique == "T2",
                            table=PARTIAL_TARGET if technique == "T4" else None, server_pid=pid)

    def restore(self, technique: str, path: Path, pid: int | None, *, check: bool = True) -> Measurement:
        return self._r.restore(self.cfg, path, gzip=technique == "T2",
                               table=PARTIAL_TARGET if technique == "T4" else None,
                               server_pid=pid, check=check)

    def corruption_target(self, technique: str, path: Path) -> Path:
        return path

    def pitr_base(self, out: Path, pid: int | None) -> tuple[Measurement, PitrBase]:
        m = self._b.dump(self.cfg, out, server_pid=pid)
        return m, PitrBase(out, self._b.source_position(out))

    def apply_writes(self, workload: Workload) -> None:
        conn = self._c.connect(self.cfg, database=self.cfg.database)   # binlog ON: replayable
        try:
            with conn.cursor() as cur:
                for entity, rows in ((ORDERS, workload.new_orders), (ORDER_ITEMS, workload.new_items),
                                     (PAYMENTS, workload.new_payments)):
                    cur.executemany(self._c.insert_sql(entity), rows)
                for ids in chunks(workload.updated_ids):
                    marks = ", ".join(["%s"] * len(ids))
                    cur.execute(f"UPDATE orders SET status = %s WHERE order_id IN ({marks})",
                                (UPDATED_STATUS, *ids))
            conn.commit()
        finally:
            conn.close()

    def log_marker(self) -> Any:
        return self._c.binlog_position(self.cfg)

    def accidental_delete(self, workload: Workload) -> None:
        stmts = []
        for ids in chunks(workload.deleted_ids):
            marks = ", ".join(["%s"] * len(ids))
            stmts.append((f"DELETE FROM orders WHERE order_id IN ({marks})", tuple(ids)))
        self._exec(*stmts)                                               # one transaction

    def stop_point(self, before_delete: Any) -> Any:
        return before_delete                                             # binlog position before the delete

    def backup_logs(self, base: PitrBase, out: Path, pid: int | None) -> tuple[Measurement, Path]:
        return self._b.backup_binlogs(self.cfg, base.start[0], out, server_pid=pid)

    def pitr_restore(self, base: PitrBase, logs: Path, stop: Any, work: Path,
                     pid: int | None) -> Measurement:
        start_file, start_pos = base.start
        stop_file, stop_pos = stop
        base_m = self._r.restore(self.cfg, base.path, server_pid=pid)
        files = self._r.binlog_range(self._c.binlog_files(self.cfg), start_file, stop_file)
        replay_m = self._r.replay_binlog(self.cfg, logs, files, start_pos, stop_pos, server_pid=pid)
        return combine(base_m, replay_m)


# ===================================================================== MongoDB
class MongoAdapter:
    name = "mongodb"

    def __init__(self, cfg: MongoConfig):
        from dbrecovery.engines.mongo import backup, client, restore
        self.cfg, self._b, self._c, self._r = cfg, backup, client, restore

    def _db(self, client):
        return client[self.cfg.database]

    def version(self) -> str:
        with self._c.connect(self.cfg) as client:
            return str(client.server_info()["version"])

    def server_pid(self) -> int | None:
        return self._c.server_pid(self.cfg)

    def reset(self, tables: Tables) -> None:
        self._c.recreate_database(self.cfg)
        self._c.load_tables(self.cfg, tables)

    def snapshot(self) -> dict[str, TableFingerprint]:
        return self._c.snapshot(self.cfg)

    def drop_database(self) -> None:
        with self._c.connect(self.cfg) as client:
            client.drop_database(self.cfg.database)

    def drop_partial(self) -> None:
        with self._c.connect(self.cfg) as client:
            self._db(client).drop_collection(PARTIAL_TARGET)

    def backup_path(self, root: Path, technique: str) -> Path:
        return root / {"T1": "full", "T2": "full-gz", "T4": PARTIAL_TARGET, "T3": "pitr-base"}[technique]

    def backup(self, technique: str, out: Path, pid: int | None) -> Measurement:
        return self._b.dump(self.cfg, out, gzip=technique == "T2",
                            collection=PARTIAL_TARGET if technique == "T4" else None, server_pid=pid)

    def restore(self, technique: str, path: Path, pid: int | None, *, check: bool = True) -> Measurement:
        return self._r.restore(self.cfg, path, gzip=technique == "T2",
                               collection=PARTIAL_TARGET if technique == "T4" else None,
                               server_pid=pid, check=check)

    def corruption_target(self, technique: str, path: Path) -> Path:
        return largest_file(path, ".bson.gz" if technique == "T2" else ".bson")

    def pitr_base(self, out: Path, pid: int | None) -> tuple[Measurement, PitrBase]:
        start = self._b.latest_oplog_ts(self.cfg)                        # captured BEFORE the dump
        m = self._b.dump(self.cfg, out, server_pid=pid)
        return m, PitrBase(out, start)

    def apply_writes(self, workload: Workload) -> None:
        items = {i[0]: [i] for i in workload.new_items}
        pays = {p[0]: [p] for p in workload.new_payments}
        docs = [order_document(o, items.get(o[0], ()), pays.get(o[0], ())) for o in workload.new_orders]
        with self._c.connect(self.cfg) as client:
            db = self._db(client)
            if docs:
                db.orders.insert_many(docs, ordered=True)
            for ids in chunks(workload.updated_ids):
                db.orders.update_many({"_id": {"$in": list(ids)}}, {"$set": {"status": UPDATED_STATUS}})

    def log_marker(self) -> Any:
        return self._b.latest_oplog_ts(self.cfg)

    def accidental_delete(self, workload: Workload) -> None:
        with self._c.connect(self.cfg) as client:
            db = self._db(client)
            for ids in chunks(workload.deleted_ids):
                db.orders.delete_many({"_id": {"$in": list(ids)}})

    def stop_point(self, before_delete: Any) -> Any:
        return self._b.first_op_after(self.cfg, before_delete)          # the first bad operation

    def backup_logs(self, base: PitrBase, out: Path, pid: int | None) -> tuple[Measurement, Path]:
        return self._b.dump_oplog_since(self.cfg, base.start, out, server_pid=pid)

    def pitr_restore(self, base: PitrBase, logs: Path, stop: Any, work: Path,
                     pid: int | None) -> Measurement:
        base_m = self._r.restore(self.cfg, base.path, server_pid=pid)
        replay_m = self._r.replay_oplog(self.cfg, logs, stop, work, server_pid=pid)
        return combine(base_m, replay_m)


def make_adapters(names: list[str]) -> list[EngineAdapter]:
    from dbrecovery.config import load_mongo_config, load_mysql_config
    factories: dict[str, Callable[[], EngineAdapter]] = {"mysql": lambda: MySQLAdapter(load_mysql_config()),
                 "mongodb": lambda: MongoAdapter(load_mongo_config())}
    unknown = [n for n in names if n not in factories]
    if unknown:
        raise ValueError(f"Unknown engine(s) {unknown}; choose from {sorted(factories)}")
    return [factories[n]() for n in names]
