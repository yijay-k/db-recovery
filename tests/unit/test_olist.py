from datetime import datetime
from decimal import Decimal

import pytest

from dbrecovery.data.olist import DatasetError, build_dataset, load_olist, scale_up, subset
from dbrecovery.data.schema import ENTITIES, ENTITY_BY_NAME
from dbrecovery.data.tables import Tables, referential_errors


def _col(entity, column):
    return ENTITY_BY_NAME[entity].columns.index(column)


def test_load_contains_all_entities(fixture_tables):
    assert set(fixture_tables.rows) == {e.name for e in ENTITIES}


def test_orphan_order_and_children_are_dropped(fixture_tables):
    assert "o5" not in {r[0] for r in fixture_tables.rows["orders"]}
    assert all(r[0] != "o5" for r in fixture_tables.rows["order_items"])
    assert all(r[0] != "o5" for r in fixture_tables.rows["payments"])
    assert len(fixture_tables.rows["orders"]) == 4


def test_zip_codes_keep_leading_zeros(fixture_tables):
    zips = {r[0]: r[_col("customers", "zip_code_prefix")] for r in fixture_tables.rows["customers"]}
    assert zips["c1"] == "01151"


def test_types_are_converted(fixture_tables):
    item = next(r for r in fixture_tables.rows["order_items"] if r[0] == "o1")
    assert item[_col("order_items", "price")] == Decimal("29.99")
    assert isinstance(item[_col("order_items", "item_seq")], int)
    assert item[_col("order_items", "shipping_limit_at")] == datetime(2017, 10, 6, 11, 7, 15)


def test_missing_values_become_none(fixture_tables):
    p3 = next(r for r in fixture_tables.rows["products"] if r[0] == "p3")
    assert p3[_col("products", "category_name")] is None
    assert p3[_col("products", "name_length")] is None
    assert p3[_col("products", "weight_g")] == 500
    o3 = next(r for r in fixture_tables.rows["orders"] if r[0] == "o3")
    assert o3[_col("orders", "delivered_customer_at")] is None


def test_loaded_data_is_referentially_consistent(fixture_tables):
    assert referential_errors(fixture_tables) == []


def test_referential_errors_are_reported(fixture_tables):
    broken = Tables.of({**fixture_tables.rows, "customers": ()})
    assert any("missing customer" in e for e in referential_errors(broken))


def test_missing_file_raises(tmp_path):
    with pytest.raises(DatasetError, match="olist_customers_dataset.csv"):
        load_olist(tmp_path)


def test_missing_column_raises(tmp_path, fixture_dir):
    for f in fixture_dir.iterdir():
        (tmp_path / f.name).write_text(f.read_text())
    (tmp_path / "olist_sellers_dataset.csv").write_text('"seller_id"\n"s1"\n')
    with pytest.raises(DatasetError, match="missing columns"):
        load_olist(tmp_path)


def test_bad_values_raise(tmp_path, fixture_dir):
    for f in fixture_dir.iterdir():
        (tmp_path / f.name).write_text(f.read_text())
    path = tmp_path / "olist_order_items_dataset.csv"
    path.write_text(path.read_text().replace('"29.99"', '"abc"', 1))
    with pytest.raises(DatasetError, match="decimal"):
        load_olist(tmp_path)


def test_subset_keeps_requested_orders_and_references(fixture_tables):
    small = subset(fixture_tables, 2, seed=7)
    assert len(small.rows["orders"]) == 2
    assert referential_errors(small) == []


def test_subset_is_deterministic_and_pure(fixture_tables):
    before = dict(fixture_tables.rows)
    assert subset(fixture_tables, 2, seed=1).rows == subset(fixture_tables, 2, seed=1).rows
    assert dict(fixture_tables.rows) == before


def test_subset_too_large_raises(fixture_tables):
    with pytest.raises(DatasetError):
        subset(fixture_tables, 99)


def test_scale_up_multiplies_transactional_data(fixture_tables):
    big = scale_up(fixture_tables, 3)
    for name in ("customers", "orders", "order_items", "payments"):
        assert len(big.rows[name]) == 3 * len(fixture_tables.rows[name])
    for name in ("products", "sellers"):
        assert big.rows[name] == fixture_tables.rows[name]
    assert referential_errors(big) == []
    ids = [r[0] for r in big.rows["orders"]]
    assert len(ids) == len(set(ids))


def test_scale_up_rejects_bad_factor(fixture_tables):
    assert scale_up(fixture_tables, 1).rows == fixture_tables.rows
    with pytest.raises(DatasetError):
        scale_up(fixture_tables, 0)


def test_build_dataset_labels(fixture_tables):
    assert build_dataset(fixture_tables, "full") is fixture_tables
    assert build_dataset(fixture_tables, "scale5x").counts()["orders"] == 20
    with pytest.raises(DatasetError):
        build_dataset(fixture_tables, "10k")      # fixture is far smaller than 10k orders
    with pytest.raises(DatasetError):
        build_dataset(fixture_tables, "huge")


def test_counts_summary(fixture_tables):
    assert fixture_tables.counts()["orders"] == 4
    assert fixture_tables.total_rows() == sum(len(v) for v in fixture_tables.rows.values())
