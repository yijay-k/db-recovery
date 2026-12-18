"""MongoDB adapter for the experiment runner (wraps engines/mongo)."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from bson.timestamp import Timestamp
from pymongo import UpdateOne

from dbrecovery.config import DELETE_CHUNK, LOAD_BATCH_SIZE, S2_TABLE, MongoConfig
from dbrecovery.data.document_model import order_document
from dbrecovery.data.schema import MONGO_COLLECTIONS
from dbrecovery.data.tables import Tables, group_by_order
from dbrecovery.engines.mongo import backup, client, restore
from dbrecovery.experiments.base import Artifact, LogBackup
from dbrecovery.experiments.workload import Workload
from dbrecovery.integrity.fingerprint import Snapshot
from dbrecovery.integrity.manifest import largest_file
from dbrecovery.util.proc import Measurement, path_size_bytes, tool_version

# technique -> (directory name, gzip, single collection)
LAYOUT = {
    "T1": ("dump", False, None),
    "T2": ("dump-gz", True, None),
    "T4": (f"dump-{S2_TABLE}", False, S2_TABLE),
}


class MongoEngine:
    """The runner's Engine protocol (experiments/base.py) for MongoDB."""

    name = "mongodb"

    def __init__(self, cfg: MongoConfig):
        self.cfg = cfg
        self.pid = client.server_pid(cfg)       # fails fast if the server is down

    def _db(self, conn):
        return conn[self.cfg.database]

    def describe(self) -> dict:
        """Server version, storage engine and tool versions for environment.json."""
        with client.connect(self.cfg) as conn:
            info = conn.admin.command("buildInfo")
            status = conn.admin.command("serverStatus")
        tools = {t: tool_version(self.cfg.tool(t)) for t in ("mongodump", "mongorestore")}
        return {
            "server": {"version": info.get("version"),
                       "storage_engine": status.get("storageEngine", {}).get("name"),
                       "replica_set": self.cfg.replset},
            "tools": tools,
        }

    def reset(self, tables: Tables) -> None:
        client.recreate_database(self.cfg)
        client.load_tables(self.cfg, tables)

    def snapshot(self) -> Snapshot:
        return client.snapshot(self.cfg)

    # ------------------------------------------------------------ backup / restore
    def backup(self, technique: str, work: Path) -> Artifact:
        name, gz, collection = LAYOUT[technique]
        path = work / name
        # captured BEFORE the dump: replay starts here (mongodump --db is not a snapshot)
        log_start = None if collection else backup.latest_oplog_ts(self.cfg)
        m = backup.dump(self.cfg, path, gzip=gz, collection=collection, server_pid=self.pid)
        return Artifact(technique, path, gz, collection, m, path_size_bytes(path), log_start)

    def restore(self, artifact: Artifact, *, check: bool = True) -> Measurement:
        return restore.restore(self.cfg, artifact.path, gzip=artifact.gzip, collection=artifact.table,
                               server_pid=self.pid, check=check)

    # ------------------------------------------------------------ failures / workload
    def drop_database(self) -> None:
        with client.connect(self.cfg) as conn:
            conn.drop_database(self.cfg.database)

    def drop_table(self, name: str) -> None:
        if name not in MONGO_COLLECTIONS:
            raise ValueError(f"Unknown collection {name!r}")
        with client.connect(self.cfg) as conn:
            self._db(conn).drop_collection(name)

    def apply_workload(self, workload: Workload) -> None:
        items, pays = group_by_order(workload.new_items), group_by_order(workload.new_payments)
        docs = (order_document(o, items.get(o[0], ()), pays.get(o[0], ())) for o in workload.new_orders)
        updates = [UpdateOne({"_id": oid}, {"$set": {"status": status}})
                   for oid, status in workload.status_updates]
        with client.connect(self.cfg) as conn:
            orders = self._db(conn)["orders"]
            for batch in client.batches(docs, LOAD_BATCH_SIZE):
                orders.insert_many(batch, ordered=False)
            if updates:
                orders.bulk_write(updates, ordered=False)

    def incident_marker(self) -> Timestamp:
        return backup.latest_oplog_ts(self.cfg)

    def delete_orders(self, order_ids: Iterable[str]) -> None:
        with client.connect(self.cfg) as conn:
            orders = self._db(conn)["orders"]
            for chunk in client.batches(order_ids, DELETE_CHUNK):
                orders.delete_many({"_id": {"$in": chunk}})

    # ------------------------------------------------------------ PITR
    def backup_logs(self, artifact: Artifact, marker: Timestamp, work: Path) -> LogBackup:
        bad_op = backup.first_op_after(self.cfg, marker)          # the accidental delete
        m, oplog_file = backup.dump_oplog_since(self.cfg, artifact.log_start, work / "oplog",
                                                server_pid=self.pid)
        return LogBackup(m, ref=(oplog_file, bad_op), size_bytes=path_size_bytes(work / "oplog"))

    def replay(self, artifact: Artifact, logs: LogBackup, marker: Timestamp, work: Path) -> Measurement:
        oplog_file, bad_op = logs.ref
        return restore.replay_oplog(self.cfg, oplog_file, bad_op, work, server_pid=self.pid)

    def corruption_target(self, artifact: Artifact) -> Path:
        return largest_file(artifact.path, ".bson.gz" if artifact.gzip else ".bson")
