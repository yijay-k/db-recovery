"""Runner, results file and analysis, driven by an in-memory fake engine (no database needed)."""
import gzip
import pickle
from pathlib import Path

import pytest

from dbrecovery.data.schema import ENTITIES, ENTITY_BY_NAME
from dbrecovery.experiment.results import FIELDS, RAW_FILE, Row, append_rows, completed_groups, read_rows
from dbrecovery.experiment.runner import Plan, run_experiment
from dbrecovery.experiment.workload import UPDATED_STATUS, build_workload
from dbrecovery.integrity.fingerprint import fingerprint_rows
from dbrecovery.util.proc import Measurement

OK = Measurement(0.01, 0.005, 12.0, 0.002, (0,), "")
BAD = Measurement(0.01, 0.005, None, None, (1,), "corrupt")


class FakeAdapter:
    """A tiny 'database' kept in a dict, with a write log standing in for the binlog/oplog."""

    def __init__(self, name="mysql"):
        self.name = name
        self.state: dict[str, dict] = {}
        self.log: list[tuple] = []

    # -- helpers
    @staticmethod
    def _key(entity, row):
        return tuple(row[entity.columns.index(k)] for k in entity.key)

    def _load(self, rows_by_name):
        for name, rows in rows_by_name.items():
            e = ENTITY_BY_NAME[name]
            self.state[name] = {self._key(e, r): r for r in rows}

    def _dump(self, names):
        return {n: list(self.state.get(n, {}).values()) for n in names}

    def _apply(self, op):
        kind, payload = op
        if kind == "insert":
            name, row = payload
            self.state[name][self._key(ENTITY_BY_NAME[name], row)] = row
        elif kind == "status":
            oid = payload
            row = self.state["orders"][(oid,)]
            self.state["orders"][(oid,)] = (*row[:2], UPDATED_STATUS, *row[3:])
        elif kind == "delete":
            oid = payload
            self.state["orders"].pop((oid,), None)
            for child in ("order_items", "payments"):
                self.state[child] = {k: v for k, v in self.state[child].items() if v[0] != oid}

    # -- adapter interface
    def version(self):
        return "fake-1.0"

    def server_pid(self):
        return None

    def reset(self, tables):
        self.state, self.log = {}, []
        self._load(tables.rows)

    def snapshot(self):
        return {e.name: fingerprint_rows(e, self.state.get(e.name, {}).values()) for e in ENTITIES}

    def drop_database(self):
        self.state = {}

    def drop_partial(self):
        self.state.pop("products", None)

    def backup_path(self, root, technique):
        return root / {"T1": "full.pkl", "T2": "full.pkl.gz", "T4": "products.pkl", "T3": "base.pkl"}[technique]

    def backup(self, technique, out, pid):
        names = ["products"] if technique == "T4" else [e.name for e in ENTITIES]
        data = pickle.dumps(self._dump(names))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(gzip.compress(data) if technique == "T2" else data)
        return OK

    def restore(self, technique, path, pid, *, check=True):
        try:
            raw = path.read_bytes()
            data = pickle.loads(gzip.decompress(raw) if technique == "T2" else raw)
        except Exception:
            if check:
                raise
            return BAD
        if technique != "T4":
            self.state = {}
        self._load(data)
        return OK

    def corruption_target(self, technique, path):
        return path

    def pitr_base(self, out, pid):
        from dbrecovery.experiment.adapters import PitrBase
        m = self.backup("T1", out, pid)
        return m, PitrBase(out, len(self.log))

    def apply_writes(self, w):
        for name, rows in (("orders", w.new_orders), ("order_items", w.new_items), ("payments", w.new_payments)):
            for r in rows:
                self.log.append(("insert", (name, r)))
                self._apply(self.log[-1])
        for oid in w.updated_ids:
            self.log.append(("status", oid))
            self._apply(self.log[-1])

    def log_marker(self):
        return len(self.log)

    def accidental_delete(self, w):
        for oid in w.deleted_ids:
            self.log.append(("delete", oid))
            self._apply(self.log[-1])

    def stop_point(self, before):
        return before

    def backup_logs(self, base, out, pid):
        out.mkdir(parents=True, exist_ok=True)
        f = out / "log.pkl"
        f.write_bytes(pickle.dumps(self.log[base.start:]))
        return OK, f

    def pitr_restore(self, base, logs, stop, work, pid):
        self.restore("T1", base.path, pid)
        for op in pickle.loads(logs.read_bytes())[: stop - base.start]:
            self._apply(op)
        return OK


@pytest.fixture
def plan(tmp_path):
    return Plan(engines=("mysql", "mongodb"), sizes=("full",), reps=2, warmup=1,
                out_dir=tmp_path / "results", backup_root=tmp_path / "bk")


def _run(plan, fixture_tables, adapters=None):
    adapters = adapters or [FakeAdapter("mysql"), FakeAdapter("mongodb")]
    return run_experiment(plan, adapters, lambda: fixture_tables, say=lambda _: None)


def test_workload_is_deterministic_and_consistent(fixture_tables):
    a, b = build_workload(fixture_tables, 3, new_orders=5, updates=1), build_workload(fixture_tables, 3, new_orders=5,
                                                                                       updates=1)
    assert a == b and a.new_rows == 15
    assert not set(a.updated_ids) & set(a.deleted_ids)
    assert build_workload(fixture_tables, 4, new_orders=5).new_orders[0][0] != a.new_orders[0][0]


def test_full_run_writes_every_step(plan, fixture_tables):
    summary = _run(plan, fixture_tables)
    assert summary == {"ran": 6, "failed": 0, "skipped": 0}
    rows = read_rows(plan.out_dir / RAW_FILE)
    assert list(rows[0]) == FIELDS
    per_rep = [r for r in rows if r["engine"] == "mysql" and r["rep"] == "1"]
    steps = {(r["phase"], r["scenario"], r["technique"], r["corruption"]) for r in per_rep}
    assert len(per_rep) == len(steps) == 3 + 2 + 1 + 4 + 2 + 2      # backups, S1, S2, S4, S3 backups, S3
    by = {(r["scenario"], r["technique"], r["corruption"]): r for r in per_rep if r["phase"] == "recovery"}
    assert all(by[("S1", t, "")]["integrity_ok"] == "True" for t in ("T1", "T2"))
    assert by[("S2", "T4", "")]["integrity_ok"] == "True"
    assert by[("S3", "T3", "")]["integrity_ok"] == "True"            # PITR loses nothing
    full = by[("S3", "T1", "")]
    assert full["integrity_ok"] == "False" and int(full["records_lost"]) > 0 and int(full["records_stale"]) > 0
    assert all(by[("S4", t, m)]["detected_by_checksum"] == "True"
               for t in ("T1", "T2") for m in ("truncate", "bitflip"))
    assert {r["warmup"] for r in rows if r["rep"] == "0"} == {"True"}
    assert not (plan.backup_root / "mysql" / "full" / "rep1").exists()  # backups cleaned up


def test_rerun_resumes_and_failures_are_retried(plan, fixture_tables):
    class Broken(FakeAdapter):
        def backup(self, technique, out, pid):
            raise RuntimeError("disk full")

    first = _run(plan, fixture_tables, [FakeAdapter("mysql"), Broken("mongodb")])
    assert first == {"ran": 3, "failed": 3, "skipped": 0}
    assert len(read_rows(plan.out_dir / "failed_reps.csv")) == 3
    second = _run(plan, fixture_tables)
    assert second == {"ran": 3, "failed": 0, "skipped": 3}
    assert completed_groups(plan.out_dir / RAW_FILE) == {(e, "full", r) for e in ("mysql", "mongodb")
                                                        for r in range(3)}
    assert _run(plan, fixture_tables)["ran"] == 0


def test_row_rejects_unknown_fields():
    with pytest.raises(KeyError):
        Row().set(not_a_field=1)


def test_analysis_tables_and_charts(plan, fixture_tables, tmp_path):
    from dbrecovery.analysis.charts import make_charts
    from dbrecovery.analysis.summary import write_summary

    _run(plan, fixture_tables)
    df, summary = write_summary(plan.out_dir / RAW_FILE, plan.out_dir)
    assert set(df["warmup"].astype(str)) == {"False"}                 # warm-up excluded
    assert summary["n"].max() == 2
    md = (plan.out_dir / "tables.md").read_text()
    for heading in ("Table 1", "Table 3", "Table 4", "Table 6"):
        assert heading in md
    charts = make_charts(summary, tmp_path / "charts")
    assert len(charts) >= 8 and all(Path(c).stat().st_size > 5_000 for c in charts)


def test_append_rows_writes_header_once(tmp_path):
    path = tmp_path / "r.csv"
    append_rows(path, [Row().set(engine="mysql", size="10k", rep=1)])
    append_rows(path, [Row().set(engine="mysql", size="10k", rep=2)])
    assert path.read_text().count("run_id") == 1
    assert completed_groups(path) == {("mysql", "10k", 1), ("mysql", "10k", 2)}
