import csv
from pathlib import Path

import pytest

from dbrecovery.experiments.base import Artifact, CaseContext, LogBackup
from dbrecovery.experiments.results import COLUMNS, ResultWriter, case_key, make_row
from dbrecovery.integrity.fingerprint import compare, snapshot_from_tables
from dbrecovery.util.proc import Measurement

CTX = CaseContext(engine="mongodb", size="10k", orders=10_000, total_rows=50_000, rep=1, warmup=False)


def _m(seconds=1.5, ok=True):
    return Measurement(seconds, 0.5, 30.0, 0.25, (0 if ok else 1,), "")


def _artifact(tmp_path):
    return Artifact("T1", tmp_path / "dump", gzip=False, table=None, measurement=_m(2.0),
                    size_bytes=1234, log_start=None)


def test_make_row_maps_measurements_and_report(tmp_path, fixture_tables):
    snap = snapshot_from_tables(fixture_tables)
    logs = LogBackup(_m(0.3), ref=None, size_bytes=99)
    row = make_row(CTX, "S3", "T3", backup=_artifact(tmp_path), logs=logs, restore=_m(4.0),
                   replay=_m(1.0), report=compare(snap, snap))
    assert row["backup_seconds"] == 2.0 and row["backup_bytes"] == 1234
    assert row["log_backup_seconds"] == 0.3 and row["log_backup_bytes"] == 99
    assert row["restore_seconds"] == 4.0 and row["replay_seconds"] == 1.0
    assert row["restore_ok"] is True
    assert row["integrity_ok"] is True and row["records_lost"] == 0 and row["records_extra"] == 0
    assert row["completeness_pct"] == 100.0
    assert set(row) == set(COLUMNS)


def test_make_row_leaves_missing_parts_blank():
    row = make_row(CTX, "S1", "T1", error="ToolError: boom")
    assert row["backup_seconds"] == "" and row["integrity_ok"] == ""
    assert row["error"] == "ToolError: boom"
    assert row["warmup"] is False


def test_records_extra_counts_rows_that_should_not_be_there(fixture_tables):
    before = snapshot_from_tables(fixture_tables)
    empty = {name: fp for name, fp in before.items() if name != "orders"}
    row = make_row(CTX, "S3", "T1", report=compare(empty, before))
    assert row["records_extra"] == len(fixture_tables.rows["orders"])


def test_writer_appends_and_reports_completed_cases(tmp_path):
    path = tmp_path / "out" / "raw.csv"
    writer = ResultWriter(path)
    writer.write([make_row(CTX, "S1", "T1"), make_row(CTX, "S1", "T2", error="x")])
    ResultWriter(path).write([make_row(CTX, "S2", "T4")])
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert [r["technique"] for r in rows] == ["T1", "T2", "T4"]
    assert tuple(rows[0]) == COLUMNS
    done = ResultWriter(path).completed()
    assert case_key(make_row(CTX, "S1", "T1")) in done
    assert case_key(make_row(CTX, "S1", "T2")) not in done     # failed rows are retried


def test_writer_rejects_unknown_columns(tmp_path):
    with pytest.raises(ValueError):
        ResultWriter(tmp_path / "raw.csv").write([{"engine": "x", "surprise": 1}])


def test_writer_refuses_a_file_with_a_different_header(tmp_path):
    path = Path(tmp_path / "raw.csv")
    path.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError):
        ResultWriter(path).write([make_row(CTX, "S1", "T1")])
