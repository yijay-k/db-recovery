"""Map the relational tables to MongoDB documents and back.

Document model:
  customers, sellers, products -> one flat collection each, `_id` = natural key.
  orders -> one document per order with `items` and `payments` EMBEDDED as arrays
            (always read with their order, never shared); customer / product /
            seller are REFERENCED by id.
Money uses Decimal128 so no precision is lost (same as MySQL DECIMAL(10,2)).

Documents are produced lazily (generators) so multi-million-row datasets are
never materialised as dicts all at once.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Iterable, Iterator, Mapping

from bson.decimal128 import Decimal128

from dbrecovery.data.schema import CUSTOMERS, ORDER_ITEMS, ORDERS, PAYMENTS, PRODUCTS, SELLERS, Entity
from dbrecovery.data.tables import Row, Tables

FLAT_ENTITIES: dict[str, Entity] = {e.name: e for e in (CUSTOMERS, SELLERS, PRODUCTS)}


def _to_bson(value):
    return Decimal128(value) if isinstance(value, Decimal) else value


def _from_bson(value):
    return value.to_decimal() if isinstance(value, Decimal128) else value


def _flat_doc(entity: Entity, row: Row) -> dict:
    doc = {"_id": row[0]}
    doc.update({col: _to_bson(val) for col, val in zip(entity.columns[1:], row[1:], strict=True)})
    return doc


def _child_doc(entity: Entity, row: Row) -> dict:
    # order_id is implicit from the parent document
    return {col: _to_bson(val) for col, val in zip(entity.columns[1:], row[1:], strict=True)}


def _group_by_order(rows: Iterable[Row]) -> dict[str, list[Row]]:
    grouped: dict[str, list[Row]] = {}
    for row in rows:
        grouped.setdefault(row[0], []).append(row)
    return grouped


def order_document(order: Row, items: Iterable[Row], payments: Iterable[Row]) -> dict:
    doc = _flat_doc(ORDERS, order)
    doc["items"] = [_child_doc(ORDER_ITEMS, r) for r in sorted(items, key=lambda r: r[1])]
    doc["payments"] = [_child_doc(PAYMENTS, r) for r in sorted(payments, key=lambda r: r[1])]
    return doc


def iter_documents(tables: Tables, collection: str) -> Iterator[dict]:
    """Yield the MongoDB documents of one collection, one at a time."""
    if collection in FLAT_ENTITIES:
        entity = FLAT_ENTITIES[collection]
        return (_flat_doc(entity, r) for r in tables.rows[collection])
    if collection == "orders":
        items = _group_by_order(tables.rows["order_items"])
        payments = _group_by_order(tables.rows["payments"])
        return (
            order_document(o, items.get(o[0], ()), payments.get(o[0], ()))
            for o in tables.rows["orders"]
        )
    raise ValueError(f"Unknown collection {collection!r}")


def flat_row(entity: Entity, doc: Mapping) -> Row:
    return (doc["_id"], *(_from_bson(doc.get(col)) for col in entity.columns[1:]))


def split_order(doc: Mapping) -> tuple[Row, list[Row], list[Row]]:
    """One order document -> (order row, item rows, payment rows)."""
    order_id = doc["_id"]
    items = [
        (order_id, *(_from_bson(i.get(c)) for c in ORDER_ITEMS.columns[1:]))
        for i in doc.get("items", [])
    ]
    pays = [
        (order_id, *(_from_bson(p.get(c)) for c in PAYMENTS.columns[1:]))
        for p in doc.get("payments", [])
    ]
    return flat_row(ORDERS, doc), items, pays
