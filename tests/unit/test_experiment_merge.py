"""Proof tests for joining per-engine runs: no measured row may be lost or counted twice."""
import csv
import json

import pytest

from dbrecovery.experiments.merge import MergeError, merge_runs
from dbrecovery.experiments.results import COLUMNS

PLAN = {"sizes": ["10k", "full"], "repetitions": 5, "warmup": 1, "corruption": True}
MACHINE = {"cpu": "Apple M2", "ram_gb": 8.0}


def _run(folder, engine, reps):
    folder.mkdir()
    env = {"machine": MACHINE, "plan": {**PLAN, "engines": [engine]},
           "engines": {engine: {"server": {"version": "x"}}}}
    (folder / "environment.json").write_text(json.dumps(env))
    with (folder / "raw.csv").open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        for rep in range(reps):
            writer.writerow({**dict.fromkeys(COLUMNS, ""), "engine": engine, "size": "10k", "rep": rep,
                             "scenario": "S1", "technique": "T1"})
    return folder


def test_merge_keeps_every_row_once_and_both_engines(tmp_path):
    a = _run(tmp_path / "mongo", "mongodb", 6)
    b = _run(tmp_path / "mysql", "mysql", 6)
    out = tmp_path / "final"

    assert merge_runs([a, b], out, ("10k",)) == 12
    with (out / "raw.csv").open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    keys = {(r["engine"], r["rep"]) for r in rows}
    assert len(rows) == len(keys) == 12
    env = json.loads((out / "environment.json").read_text())
    assert env["plan"]["engines"] == ["mongodb", "mysql"]
    assert set(env["engines"]) == {"mongodb", "mysql"}
    assert env["machine"] == MACHINE
    assert env["plan"]["sizes"] == ["10k"]


def test_merge_refuses_a_size_one_engine_did_not_run(tmp_path):
    a = _run(tmp_path / "mongo", "mongodb", 6)
    b = _run(tmp_path / "mysql", "mysql", 6)
    with pytest.raises(MergeError, match="no size"):
        merge_runs([a, b], tmp_path / "final", ("10k", "scale5x"))


def test_merge_refuses_same_engine_twice_and_writes_nothing(tmp_path):
    a = _run(tmp_path / "first", "mongodb", 6)
    b = _run(tmp_path / "again", "mongodb", 6)
    out = tmp_path / "final"

    with pytest.raises(MergeError, match="more than one run"):
        merge_runs([a, b], out, ("10k",))
    assert not (out / "raw.csv").exists()
