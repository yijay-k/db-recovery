"""One full repetition of the real experiment per engine, on the tiny fixture data and the shopdb_test database."""
import pytest

from dbrecovery.experiment.adapters import MongoAdapter, MySQLAdapter
from dbrecovery.experiment.results import RAW_FILE, read_rows
from dbrecovery.experiment.runner import Plan, run_experiment


def _one_rep(adapter, fixture_tables, tmp_path):
    plan = Plan(engines=(adapter.name,), sizes=("full",), reps=1, warmup=0,
                out_dir=tmp_path / "results", backup_root=tmp_path / "bk")
    summary = run_experiment(plan, [adapter], lambda: fixture_tables, say=lambda _: None)
    assert summary == {"ran": 1, "failed": 0, "skipped": 0}
    rec = {(r["scenario"], r["technique"], r["corruption"]): r
           for r in read_rows(plan.out_dir / RAW_FILE) if r["phase"] == "recovery"}
    for key in (("S1", "T1", ""), ("S1", "T2", ""), ("S2", "T4", ""), ("S3", "T3", "")):
        assert rec[key]["integrity_ok"] == "True", key
    assert rec[("S3", "T1", "")]["integrity_ok"] == "False"
    assert int(rec[("S3", "T1", "")]["records_lost"]) > 0
    assert all(rec[("S4", t, m)]["detected_by_checksum"] == "True"
               for t in ("T1", "T2") for m in ("truncate", "bitflip"))


def test_runner_mysql(mysql_cfg, fixture_tables, tmp_path):
    _one_rep(MySQLAdapter(mysql_cfg), fixture_tables, tmp_path)


def test_runner_mongodb(mongo_cfg, fixture_tables, tmp_path):
    _one_rep(MongoAdapter(mongo_cfg), fixture_tables, tmp_path)


pytestmark = pytest.mark.integration
