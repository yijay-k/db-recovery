import pytest

from dbrecovery.config import load_mysql_config
from dbrecovery.engines.mysql import backup, client, restore
from dbrecovery.integrity.fingerprint import compare, snapshot_from_tables


@pytest.fixture
def loaded(mysql_cfg, fixture_tables):
    client.recreate_database(mysql_cfg)
    client.load_tables(mysql_cfg, fixture_tables)
    return snapshot_from_tables(fixture_tables)


def _exec(cfg, *sql, creds=None, log_bin=True):
    conn = client.connect(cfg, creds=creds, database=cfg.database, log_bin=log_bin)
    try:
        with conn.cursor() as cur:
            for stmt in sql:
                cur.execute(stmt)
        conn.commit()
    finally:
        conn.close()


def _drop_db(cfg):
    conn = client.connect(cfg, log_bin=False)
    with conn.cursor() as cur:
        cur.execute(f"DROP DATABASE `{cfg.database}`")
    conn.close()


def test_load_matches_dataset(mysql_cfg, loaded):
    assert compare(loaded, client.snapshot(mysql_cfg)).integrity_ok
    assert client.table_counts(mysql_cfg)["orders"] == 4
    assert set(client.checksum_tables(mysql_cfg)) >= {"orders", "payments"}


def test_full_dump_restore_after_drop(mysql_cfg, loaded, work_dir):
    pid = client.server_pid()
    out = work_dir / "full.sql"
    m = backup.dump(mysql_cfg, out, server_pid=pid)
    assert m.ok and m.server_cpu_seconds is not None
    assert backup.source_position(out)[1] > 0          # real --source-data header parses
    _drop_db(mysql_cfg)
    restore.restore(mysql_cfg, out, server_pid=pid)
    assert compare(loaded, client.snapshot(mysql_cfg)).integrity_ok


def test_gzip_and_single_table(mysql_cfg, loaded, work_dir):
    gz = work_dir / "full.sql.gz"
    backup.dump(mysql_cfg, gz, gzip=True)
    _drop_db(mysql_cfg)
    restore.restore(mysql_cfg, gz, gzip=True)
    one = work_dir / "products.sql"
    backup.dump(mysql_cfg, one, table="products")
    _exec(mysql_cfg, "SET FOREIGN_KEY_CHECKS = 0", "DROP TABLE products", log_bin=False)
    restore.restore(mysql_cfg, one, table="products")
    assert compare(loaded, client.snapshot(mysql_cfg)).integrity_ok


def test_fk_blocks_accidental_drop_of_referenced_table(mysql_cfg, loaded):
    import pymysql

    with pytest.raises(pymysql.MySQLError):
        _exec(mysql_cfg, "DROP TABLE products", log_bin=False)


def test_pitr_multi_file_ignores_other_database(mysql_cfg, loaded, work_dir):
    """Replay must restore only shopdb_test even when shopdb_bench changes in the same window."""
    other = load_mysql_config()                               # shopdb_bench
    client.recreate_database(other)
    base = work_dir / "base.sql"
    backup.dump(mysql_cfg, base)
    start_file, start_pos = backup.source_position(base)
    _exec(mysql_cfg, "INSERT INTO customers (customer_id, customer_unique_id) VALUES ('cx', 'ux')")
    _exec(other, "INSERT INTO customers (customer_id, customer_unique_id) VALUES ('other', 'o')")
    conn = client.connect(mysql_cfg, creds=mysql_cfg.backup)
    with conn.cursor() as cur:
        cur.execute("FLUSH BINARY LOGS")                      # force a second binlog file
    conn.close()
    _exec(mysql_cfg, "UPDATE orders SET status = 'shipped' WHERE order_id = 'o1'")
    expected = client.snapshot(mysql_cfg)
    other_before = client.snapshot(other)
    stop_file, stop_pos = client.binlog_position(mysql_cfg)
    _exec(mysql_cfg, "DELETE FROM orders WHERE order_id IN ('o2', 'o3')")

    restore.restore(mysql_cfg, base)
    _, binlog_dir = backup.backup_binlogs(mysql_cfg, start_file, work_dir / "binlogs")
    files = restore.binlog_range(client.binlog_files(mysql_cfg), start_file, stop_file)
    assert len(files) >= 2
    restore.replay_binlog(mysql_cfg, binlog_dir, files, start_pos, stop_pos)

    assert compare(expected, client.snapshot(mysql_cfg)).integrity_ok
    assert compare(other_before, client.snapshot(other)).integrity_ok   # untouched by replay
