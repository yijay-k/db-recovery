"""In-memory stand-in for a database engine, used to test the experiment runner.

It follows the same contract as the real adapters: logical backups to a file,
an operation log that can be replayed up to a marker, and failures that drop
data. Backups are pickled to the case's work directory so the corruption
scenario (S4) damages a real file.
"""
from __future__ import annotations

import pickle
from pathlib import Path

from dbrecovery.config import S2_TABLE
from dbrecovery.data.schema import ENTITIES, ENTITY_BY_NAME
from dbrecovery.experiments.base import Artifact, LogBackup
from dbrecovery.experiments.workload import Workload
from dbrecovery.integrity.fingerprint import fingerprint_rows
from dbrecovery.util.proc import Measurement, ToolError

OK = Measurement(0.01, 0.0, None, None, (0,), "")
FAILED = Measurement(0.01, 0.0, None, None, (1,), "corrupt")


def _key(entity_name, row):
    entity = ENTITY_BY_NAME[entity_name]
    return tuple(row[entity.columns.index(k)] for k in entity.key)


class FakeEngine:
    name = "fake"

    def __init__(self, fail_once: str | None = None, error: Exception | None = None,
                 lose_on_load: bool = False, always: bool = False):
        self.state: dict[str, dict] = {}
        self.ops: list[tuple] = []
        self.resets = 0
        self._fail_once = fail_once
        self._error = error or RuntimeError("injected failure")
        self._lose_on_load = lose_on_load
        self._always = always

    def _maybe_fail(self, method: str) -> None:
        if self._fail_once == method:
            if not self._always:
                self._fail_once = None
            raise self._error

    # ------------------------------------------------------------ setup / read
    def describe(self) -> dict:
        return {"engine": "fake"}

    def reset(self, tables) -> None:
        self._maybe_fail("reset")
        self.resets += 1
        self.ops = []
        self.state = {
            name: {_key(name, r): r for r in rows} for name, rows in tables.rows.items()
        }
        if self._lose_on_load:
            self.state["orders"] = {}

    def snapshot(self):
        return {e.name: fingerprint_rows(e, self.state.get(e.name, {}).values()) for e in ENTITIES}

    # ------------------------------------------------------------ backup / restore
    def backup(self, technique: str, work: Path) -> Artifact:
        self._maybe_fail("backup")
        table = S2_TABLE if technique == "T4" else None
        data = {table: self.state[table]} if table else self.state
        path = work / f"{technique}.pkl"
        path.write_bytes(pickle.dumps(data))
        return Artifact(technique, path, gzip=technique == "T2", table=table, measurement=OK,
                        size_bytes=path.stat().st_size, log_start=len(self.ops))

    def restore(self, artifact: Artifact, *, check: bool = True) -> Measurement:
        try:
            data = pickle.loads(artifact.path.read_bytes())   # test-only: our own temp file
        except Exception as exc:
            if check:
                raise ToolError(f"restore failed: {exc}") from exc
            return FAILED
        self.state = {**self.state, **data} if artifact.table else dict(data)
        return OK

    # ------------------------------------------------------------ failures / workload
    def drop_database(self) -> None:
        self.state = {}

    def drop_table(self, name: str) -> None:
        self._maybe_fail("drop_table")
        self.state = {k: v for k, v in self.state.items() if k != name}

    def _apply(self, op: tuple) -> None:
        kind = op[0]
        if kind == "insert":
            _, entity, row = op
            self.state[entity] = {**self.state.get(entity, {}), _key(entity, row): row}
        elif kind == "update":
            _, oid, status = op
            orders = self.state["orders"]
            old = orders[(oid,)]
            self.state["orders"] = {**orders, (oid,): (*old[:2], status, *old[3:])}
        elif kind == "delete":
            ids = set(op[1])
            self.state = {
                name: {k: r for k, r in rows.items() if r[0] not in ids}
                if name in ("orders", "order_items", "payments") else rows
                for name, rows in self.state.items()
            }

    def _log(self, op: tuple) -> None:
        self.ops.append(op)
        self._apply(op)

    def apply_workload(self, workload: Workload) -> None:
        for entity, rows in (("orders", workload.new_orders), ("order_items", workload.new_items),
                             ("payments", workload.new_payments)):
            for row in rows:
                self._log(("insert", entity, row))
        for oid, status in workload.status_updates:
            self._log(("update", oid, status))

    def incident_marker(self) -> int:
        return len(self.ops)

    def delete_orders(self, order_ids) -> None:
        self._log(("delete", tuple(order_ids)))

    # ------------------------------------------------------------ PITR
    def backup_logs(self, artifact: Artifact, marker: int, work: Path) -> LogBackup:
        return LogBackup(OK, ref=tuple(self.ops[artifact.log_start:]), size_bytes=len(self.ops))

    def replay(self, artifact: Artifact, logs: LogBackup, marker: int, work: Path) -> Measurement:
        self._maybe_fail("replay")
        for op in logs.ref[: marker - artifact.log_start]:
            self._apply(op)
        return OK

    def corruption_target(self, artifact: Artifact) -> Path:
        return artifact.path
