import gzip

import pytest

from dbrecovery.data.schema import PAYMENTS
from dbrecovery.engines.mysql.backup import source_position
from dbrecovery.engines.mysql.client import insert_sql, schema_statements
from dbrecovery.engines.mysql.restore import binlog_range, foreign_databases
from dbrecovery.engines.mysql.setup import SetupError, check_server, grant_scope


@pytest.mark.parametrize("line", [
    "-- CHANGE REPLICATION SOURCE TO SOURCE_LOG_FILE='binlog.000042', SOURCE_LOG_POS=157;",
    "-- CHANGE MASTER TO MASTER_LOG_FILE='binlog.000042', MASTER_LOG_POS=157;",
])
def test_source_position_plain_and_gzip(tmp_path, line):
    header = f"-- MySQL dump\n--\n{line}\n"
    plain = tmp_path / "d.sql"
    plain.write_text(header)
    assert source_position(plain) == ("binlog.000042", 157)
    gz = tmp_path / "d.sql.gz"
    with gzip.open(gz, "wt") as fh:
        fh.write(header)
    assert source_position(gz, gzip=True) == ("binlog.000042", 157)


def test_source_position_missing(tmp_path):
    f = tmp_path / "d.sql"
    f.write_text("-- nothing\n")
    with pytest.raises(RuntimeError):
        source_position(f)


def test_binlog_range():
    files = ["b.1", "b.2", "b.3", "b.4"]
    assert binlog_range(files, "b.2", "b.3") == ["b.2", "b.3"]
    with pytest.raises(RuntimeError, match="purged"):
        binlog_range(files, "b.0", "b.3")
    with pytest.raises(RuntimeError):
        binlog_range(files, "b.3", "b.1")


def test_foreign_databases_detected():
    sql = ("#2412 Table_map: `shopdb_test`.`orders` mapped to number 90\n"
           "#2412 Table_map: `payroll`.`salaries` mapped to number 91\n"
           "use `crm`/*!*/;\n")
    assert foreign_databases(sql, "shopdb_test") == {"payroll", "crm"}
    assert foreign_databases("Table_map: `shopdb_test`.`x`", "shopdb_test") == set()


def test_grant_scope_escapes_wildcards():
    assert grant_scope("shopdb_bench") == "`shopdb\\_bench`.*"


class _Cur:
    def __init__(self, row):
        self.row = row

    def execute(self, _):
        pass

    def fetchone(self):
        return self.row


def test_check_server_requires_row_binlog():
    ok = check_server(_Cur(("9.0.0", 1, "ROW", "FULL", "ON", 2592000)))
    assert ok["binlog_format"] == "ROW"
    with pytest.raises(SetupError, match="log_bin"):
        check_server(_Cur(("9.0.0", 0, "ROW", "FULL", "ON", 0)))
    with pytest.raises(SetupError, match="ROW"):
        check_server(_Cur(("9.0.0", 1, "MIXED", "FULL", "ON", 0)))


def test_schema_and_insert_sql():
    stmts = schema_statements()
    assert len(stmts) == 6 and all(s.startswith("CREATE TABLE") for s in stmts)
    assert insert_sql(PAYMENTS).startswith("INSERT INTO `payments` (`order_id`")
