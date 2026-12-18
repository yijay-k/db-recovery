import csv

import pytest

from dbrecovery.engines.mysql.restore import ReplayScopeError
from dbrecovery.experiments.results import ResultWriter
from dbrecovery.experiments.runner import Plan, run_experiment
from dbrecovery.experiments.workload import make_workload
from tests.unit.fake_engine import FakeEngine

PLAN = Plan(engines=("fake",), sizes=("tiny",), repetitions=2, warmup=1, corruption=True)


@pytest.fixture
def work_root(tmp_path):
    root = tmp_path / "work"
    root.mkdir()
    return root


def _run(fixture_tables, tmp_path, work_root, engine, plan=PLAN):
    writer = ResultWriter(tmp_path / "raw.csv")
    summary = run_experiment(plan, datasets=lambda size: fixture_tables,
                             engines={"fake": lambda: engine}, writer=writer, work_root=work_root)
    with open(tmp_path / "raw.csv", newline="") as fh:
        return summary, list(csv.DictReader(fh))


def _pick(rows, scenario, technique, corruption=""):
    return [r for r in rows if (r["scenario"], r["technique"], r["corruption"]) == (scenario, technique, corruption)]


def test_full_matrix_produces_every_row(fixture_tables, tmp_path, work_root):
    engine = FakeEngine()
    summary, rows = _run(fixture_tables, tmp_path, work_root, engine)
    assert summary.rows == len(rows) == 3 * 6 + 4          # 3 runs x 6 rows + 4 corruption rows
    assert summary.errors == 0
    assert [r["warmup"] for r in _pick(rows, "S1", "T1")] == ["True", "False", "False"]
    assert {r["rep"] for r in rows} == {"0", "1", "2"}
    assert engine.resets == 7                               # 1 load + 2 after S3 + 4 around S4
    assert not any(work_root.iterdir())                     # every case cleans up its backups


def test_whole_and_single_table_restores_are_complete(fixture_tables, tmp_path, work_root):
    _, rows = _run(fixture_tables, tmp_path, work_root, FakeEngine())
    for scenario, technique in (("S1", "T1"), ("S1", "T2"), ("S2", "T4"), ("S2", "T1")):
        for row in _pick(rows, scenario, technique):
            assert row["integrity_ok"] == "True" and row["completeness_pct"] == "100.0"
            assert row["restore_ok"] == "True" and row["error"] == ""


def test_full_restore_loses_post_backup_writes_but_pitr_does_not(fixture_tables, tmp_path, work_root):
    _, rows = _run(fixture_tables, tmp_path, work_root, FakeEngine())
    wl = make_workload(fixture_tables)
    for row in _pick(rows, "S3", "T1"):
        assert int(row["records_lost"]) == wl.rows_written
        assert int(row["records_stale"]) == len(wl.status_updates)
        assert row["integrity_ok"] == "False"
    for row in _pick(rows, "S3", "T3"):
        assert row["records_lost"] == "0" and row["records_stale"] == "0" and row["records_extra"] == "0"
        assert row["integrity_ok"] == "True"
        assert row["log_backup_seconds"] != "" and row["replay_seconds"] != ""


def test_corrupted_backups_are_detected(fixture_tables, tmp_path, work_root):
    _, rows = _run(fixture_tables, tmp_path, work_root, FakeEngine())
    corrupt = [r for r in rows if r["scenario"] == "S4"]
    assert {(r["technique"], r["corruption"]) for r in corrupt} == {
        ("T1", "truncate"), ("T1", "bitflip"), ("T2", "truncate"), ("T2", "bitflip")}
    assert all(r["corruption_detected"] == "True" for r in corrupt)
    assert all(r["integrity_ok"] == "False" for r in corrupt if r["corruption"] == "truncate")


def test_a_failing_case_is_recorded_and_the_run_continues(fixture_tables, tmp_path, work_root):
    summary, rows = _run(fixture_tables, tmp_path, work_root, FakeEngine(fail_once="drop_table"))
    failed = [r for r in rows if r["error"]]
    assert summary.errors == len(failed) == 1
    assert failed[0]["scenario"] == "S2" and "injected failure" in failed[0]["error"]
    later = _pick(rows, "S2", "T1")[0]                      # database was reloaded, next case is clean
    assert later["integrity_ok"] == "True"


def test_a_failed_reload_is_recorded_and_retried(fixture_tables, tmp_path, work_root):
    summary, rows = _run(fixture_tables, tmp_path, work_root, FakeEngine(fail_once="reset"))
    first = rows[0]
    assert (first["scenario"], first["technique"], first["rep"]) == ("S1", "T1", "0")
    assert "reload failed" in first["error"] and summary.errors == 1
    assert all(r["error"] == "" for r in rows[1:])


def test_a_failed_pitr_case_records_both_techniques(fixture_tables, tmp_path, work_root):
    _, rows = _run(fixture_tables, tmp_path, work_root, FakeEngine(fail_once="replay"))
    failed = [(r["scenario"], r["technique"]) for r in rows if r["error"]]
    assert failed == [("S3", "T1"), ("S3", "T3")]


def test_repeated_failures_stop_the_run(fixture_tables, tmp_path, work_root):
    with pytest.raises(RuntimeError, match="in a row"):
        _run(fixture_tables, tmp_path, work_root, FakeEngine(fail_once="backup", always=True))
    with open(tmp_path / "raw.csv", newline="") as fh:
        assert len(list(csv.DictReader(fh))) == 3


def test_resume_skips_cases_already_done(fixture_tables, tmp_path, work_root):
    _run(fixture_tables, tmp_path, work_root, FakeEngine())
    summary, rows = _run(fixture_tables, tmp_path, work_root, FakeEngine())
    assert summary.rows == 0 and summary.skipped == 3 * 5 + 4
    assert len(rows) == 22


def test_without_corruption_and_warmup(fixture_tables, tmp_path, work_root):
    plan = Plan(engines=("fake",), sizes=("tiny",), repetitions=1, warmup=0, corruption=False)
    summary, rows = _run(fixture_tables, tmp_path, work_root, FakeEngine(), plan)
    assert summary.rows == 6 and all(r["warmup"] == "False" for r in rows)


def test_safety_errors_stop_the_run(fixture_tables, tmp_path, work_root):
    engine = FakeEngine(fail_once="replay", error=ReplayScopeError("other database"))
    with pytest.raises(ReplayScopeError):
        _run(fixture_tables, tmp_path, work_root, engine)


def test_a_bad_load_stops_the_run(fixture_tables, tmp_path, work_root):
    with pytest.raises(RuntimeError, match="does not match"):
        _run(fixture_tables, tmp_path, work_root, FakeEngine(lose_on_load=True))


def test_plan_rejects_nonsense():
    with pytest.raises(ValueError):
        Plan(engines=(), sizes=("10k",))
    with pytest.raises(ValueError):
        Plan(engines=("mysql",), sizes=("10k",), repetitions=0)
