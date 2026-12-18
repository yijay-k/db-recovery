"""The full experiment matrix against the real servers, on the tiny fixture dataset."""
import csv

import pytest

from dbrecovery.experiments.results import ResultWriter
from dbrecovery.experiments.runner import Plan, run_experiment
from dbrecovery.experiments.workload import make_workload


def _run_live(engine, fixture_tables, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    plan = Plan(engines=(engine.name,), sizes=("fixture",), repetitions=1, warmup=0, corruption=True)
    summary = run_experiment(plan, datasets=lambda _: fixture_tables, engines={engine.name: lambda: engine},
                             writer=ResultWriter(tmp_path / "raw.csv"), work_root=work)
    with open(tmp_path / "raw.csv", newline="") as fh:
        return summary, list(csv.DictReader(fh))


def _check(summary, rows, fixture_tables):
    assert summary.errors == 0, [r["error"] for r in rows if r["error"]]
    assert len(rows) == 6 + 4
    by = {(r["scenario"], r["technique"], r["corruption"]): r for r in rows}
    for key in (("S1", "T1", ""), ("S1", "T2", ""), ("S2", "T4", ""), ("S2", "T1", "")):
        assert by[key]["integrity_ok"] == "True", key
        assert float(by[key]["backup_seconds"]) > 0 and int(by[key]["backup_bytes"]) > 0
    wl = make_workload(fixture_tables)
    full, pitr = by[("S3", "T1", "")], by[("S3", "T3", "")]
    assert int(full["records_lost"]) == wl.rows_written
    assert int(full["records_stale"]) == len(wl.status_updates)
    assert pitr["integrity_ok"] == "True" and pitr["records_lost"] == "0"
    assert float(pitr["replay_seconds"]) > 0 and int(pitr["log_backup_bytes"]) > 0
    for r in rows:
        if r["scenario"] == "S4":
            assert r["corruption_detected"] == "True", r


def test_mongodb_matrix(mongo_cfg, fixture_tables, tmp_path):
    from dbrecovery.experiments.mongo_engine import MongoEngine

    engine = MongoEngine(mongo_cfg)
    assert engine.describe()["server"]["version"]
    _check(*_run_live(engine, fixture_tables, tmp_path), fixture_tables)


def test_mysql_matrix(mysql_cfg, fixture_tables, tmp_path):
    from dbrecovery.experiments.mysql_engine import MySQLEngine

    engine = MySQLEngine(mysql_cfg)
    assert engine.describe()["server"]["binlog_format"] == "ROW"
    _check(*_run_live(engine, fixture_tables, tmp_path), fixture_tables)


@pytest.mark.parametrize("bad", ["../etc", "orders; DROP"])
def test_adapters_refuse_unknown_tables(mongo_cfg, bad):
    from dbrecovery.experiments.mongo_engine import MongoEngine

    with pytest.raises(ValueError):
        MongoEngine(mongo_cfg).drop_table(bad)
