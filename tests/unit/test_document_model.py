from decimal import Decimal

import pytest
from bson.decimal128 import Decimal128

from dbrecovery.data.document_model import FLAT_ENTITIES, flat_row, iter_documents, split_order
from dbrecovery.data.schema import MONGO_COLLECTIONS


def _docs(tables):
    return {name: list(iter_documents(tables, name)) for name in MONGO_COLLECTIONS}


def _rows(docs):
    out = {name: [flat_row(FLAT_ENTITIES[name], d) for d in docs[name]] for name in FLAT_ENTITIES}
    out.update(orders=[], order_items=[], payments=[])
    for doc in docs["orders"]:
        order, items, pays = split_order(doc)
        out["orders"].append(order)
        out["order_items"].extend(items)
        out["payments"].extend(pays)
    return out


def test_orders_embed_items_and_payments(fixture_tables):
    o2 = next(d for d in _docs(fixture_tables)["orders"] if d["_id"] == "o2")
    assert [i["item_seq"] for i in o2["items"]] == [1, 2]
    assert o2["payments"][0]["payment_type"] == "boleto"
    assert isinstance(o2["items"][0]["price"], Decimal128)


def test_flat_collections_use_natural_key_as_id(fixture_tables):
    docs = _docs(fixture_tables)
    assert {d["_id"] for d in docs["customers"]} == {r[0] for r in fixture_tables.rows["customers"]}


def test_order_without_items_has_empty_array(fixture_tables):
    o3 = next(d for d in _docs(fixture_tables)["orders"] if d["_id"] == "o3")
    assert o3["items"] == []


def test_round_trip_is_lossless(fixture_tables):
    rows = _rows(_docs(fixture_tables))
    for name, original in fixture_tables.rows.items():
        assert sorted(rows[name], key=repr) == sorted(original, key=repr), name


def test_decimal128_is_converted_back(fixture_tables):
    price = next(r for r in _rows(_docs(fixture_tables))["order_items"] if r[0] == "o1")[5]
    assert price == Decimal("29.99") and isinstance(price, Decimal)


def test_documents_are_lazy_and_unknown_collection_rejected(fixture_tables):
    gen = iter_documents(fixture_tables, "orders")
    assert not isinstance(gen, (list, tuple))
    with pytest.raises(ValueError):
        iter_documents(fixture_tables, "nope")
