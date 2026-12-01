import subprocess
import sys
from datetime import datetime
from decimal import Decimal

from dbrecovery.data.schema import ORDERS
from dbrecovery.data.tables import Tables
from dbrecovery.integrity.fingerprint import (
    canonical_line,
    canonical_value,
    compare,
    fingerprint_rows,
    snapshot_from_tables,
)

ROW = ("o1", "c1", "x", None, None, None, None, None)


def test_canonical_values_are_type_tagged():
    line = canonical_line(("a", 1, Decimal("2.5"), datetime(2020, 1, 2, 3, 4, 5), None))
    assert line == "s:a\x1fi:1\x1fd:2.50\x1ft:2020-01-02 03:04:05\x1f\x00"
    assert canonical_value(1) != canonical_value("1") != canonical_value(1.0)
    assert canonical_value(None) != canonical_value("\\N")
    assert canonical_value(True) == "b:1"


def test_digest_ignores_row_order():
    rows = [ROW, ("o2", "c2", "y", None, None, None, None, None)]
    assert fingerprint_rows(ORDERS, rows).digest == fingerprint_rows(ORDERS, rows[::-1]).digest


def test_digest_detects_value_and_type_change():
    base = fingerprint_rows(ORDERS, [ROW]).digest
    assert fingerprint_rows(ORDERS, [("o1", "c1", "y", *ROW[3:])]).digest != base
    assert fingerprint_rows(ORDERS, [("o1", "c1", 1, *ROW[3:])]).digest != fingerprint_rows(
        ORDERS, [("o1", "c1", "1", *ROW[3:])]).digest


def test_digest_is_stable_across_processes():
    code = (
        "from dbrecovery.data.schema import ORDERS;"
        "from dbrecovery.integrity.fingerprint import fingerprint_rows;"
        f"print(fingerprint_rows(ORDERS, [{ROW!r}]).digest)"
    )
    other = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert other.stdout.strip() == fingerprint_rows(ORDERS, [ROW]).digest


def test_duplicate_keys_are_counted():
    fp = fingerprint_rows(ORDERS, [ROW, ROW])
    assert fp.count == 2 and fp.duplicate_keys == 1


def test_identical_snapshots_are_complete(fixture_tables):
    snap = snapshot_from_tables(fixture_tables)
    report = compare(snap, snap)
    assert report.integrity_ok and report.completeness_pct == 100.0 and report.records_lost == 0


def test_missing_rows_are_counted(fixture_tables):
    expected = snapshot_from_tables(fixture_tables)
    damaged = Tables.of({**fixture_tables.rows, "orders": fixture_tables.rows["orders"][1:]})
    report = compare(expected, snapshot_from_tables(damaged))
    total = fixture_tables.total_rows()
    assert not report.integrity_ok
    assert report.records_lost == 1 and report.tables["orders"].missing == 1
    assert report.completeness_pct == round(100 * (total - 1) / total, 4)


def test_extra_rows_break_integrity_not_completeness(fixture_tables):
    extra = ("zz", "c1", "x", None, None, None, None, None)
    grown = Tables.of({**fixture_tables.rows, "orders": fixture_tables.rows["orders"] + (extra,)})
    report = compare(snapshot_from_tables(fixture_tables), snapshot_from_tables(grown))
    assert report.completeness_pct == 100.0 and report.tables["orders"].extra == 1
    assert not report.integrity_ok


def test_changed_rows_are_stale(fixture_tables):
    orders = list(fixture_tables.rows["orders"])
    orders[0] = (orders[0][0], orders[0][1], "returned", *orders[0][3:])
    changed = Tables.of({**fixture_tables.rows, "orders": tuple(orders)})
    report = compare(snapshot_from_tables(fixture_tables), snapshot_from_tables(changed))
    assert report.records_stale == 1 and report.records_lost == 0
    assert not report.integrity_ok


def test_missing_entity_in_actual_counts_as_lost(fixture_tables):
    expected = snapshot_from_tables(fixture_tables)
    actual = {k: v for k, v in expected.items() if k != "products"}
    report = compare(expected, actual)
    assert report.tables["products"].missing == len(fixture_tables.rows["products"])


def test_report_serialisation(fixture_tables):
    snap = snapshot_from_tables(fixture_tables)
    report = compare(snap, snap)
    assert report.as_dict()["integrity_ok"] is True and "orders_changed" in report.as_dict()
    assert report.to_json()["tables"]["orders"]["digest_match"] is True
