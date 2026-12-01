import pytest
from pymongo.errors import OperationFailure

from dbrecovery.engines.mongo import backup, client, restore
from dbrecovery.integrity.fingerprint import compare, snapshot_from_tables
from dbrecovery.util.proc import ToolError


@pytest.fixture
def loaded(mongo_cfg, fixture_tables):
    client.recreate_database(mongo_cfg)
    client.load_tables(mongo_cfg, fixture_tables)
    return snapshot_from_tables(fixture_tables)


def test_load_matches_dataset(mongo_cfg, loaded):
    assert compare(loaded, client.snapshot(mongo_cfg)).integrity_ok
    assert client.collection_counts(mongo_cfg)["orders"] == 4
    assert set(client.db_hash(mongo_cfg)) >= {"orders", "customers"}


def test_full_dump_restore_after_drop(mongo_cfg, loaded, work_dir):
    pid = client.server_pid(mongo_cfg)
    m = backup.dump(mongo_cfg, work_dir / "dump", server_pid=pid)
    assert m.ok and m.server_cpu_seconds is not None
    with client.connect(mongo_cfg) as c:
        c.drop_database(mongo_cfg.database)
    restore.restore(mongo_cfg, work_dir / "dump", server_pid=pid)
    assert compare(loaded, client.snapshot(mongo_cfg)).integrity_ok


def test_gzip_and_single_collection(mongo_cfg, loaded, work_dir):
    backup.dump(mongo_cfg, work_dir / "gz", gzip=True)
    assert list((work_dir / "gz").rglob("*.bson.gz"))
    backup.dump(mongo_cfg, work_dir / "one", collection="products")
    with client.connect(mongo_cfg) as c:
        c[mongo_cfg.database].drop_collection("products")
    restore.restore(mongo_cfg, work_dir / "one", collection="products")
    assert compare(loaded, client.snapshot(mongo_cfg)).integrity_ok


def test_point_in_time_recovery(mongo_cfg, loaded, work_dir):
    base_ts = backup.latest_oplog_ts(mongo_cfg)          # captured BEFORE the dump
    backup.dump(mongo_cfg, work_dir / "base")
    with client.connect(mongo_cfg) as c:
        db = c[mongo_cfg.database]
        db.orders.insert_one({"_id": "new1", "customer_id": "c1", "status": "created", "items": [], "payments": []})
        db.orders.update_one({"_id": "o1"}, {"$set": {"status": "shipped"}})
    expected = client.snapshot(mongo_cfg)
    pre_ts = backup.latest_oplog_ts(mongo_cfg)
    with client.connect(mongo_cfg) as c:
        c[mongo_cfg.database].orders.delete_many({"_id": {"$in": ["o2", "o3"]}})
    bad_ts = backup.first_op_after(mongo_cfg, pre_ts)
    _, oplog_file = backup.dump_oplog_since(mongo_cfg, base_ts, work_dir / "oplog")
    restore.restore(mongo_cfg, work_dir / "base")
    restore.replay_oplog(mongo_cfg, oplog_file, bad_ts, work_dir)
    assert compare(expected, client.snapshot(mongo_cfg)).integrity_ok


def test_backup_user_cannot_modify_data(mongo_cfg, loaded):
    with client.connect(mongo_cfg, mongo_cfg.backup) as c:
        with pytest.raises(OperationFailure):
            c[mongo_cfg.database].orders.delete_many({})


def test_failed_dump_leaves_no_partial_backup(mongo_cfg, loaded, work_dir):
    from dataclasses import replace
    from pathlib import Path

    bad = replace(mongo_cfg, bin_dir=Path("/nonexistent"))
    with pytest.raises(ToolError):
        backup.dump(bad, work_dir / "partial")
    assert not (work_dir / "partial").exists()
