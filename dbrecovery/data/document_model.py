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
from dbrecovery.data.tables import Row, Tables, group_by_order

FLAT_ENTITIES: dict[str, Entity] = {e.name: e for e in (CUSTOMERS, SELLERS, PRODUCTS)}


def _to_bson(value):
    return Decimal128(value) if isinstance(value, Decimal) else value


def _from_bson(value):
    return value.to_decimal() if isinstance(value, Decimal128) else value


# ------------------------------------------------------------- rows -> documents
def _fields(entity: Entity, row: Row) -> dict:
    """Every column except the first (the `_id`, or the parent order's id for children)."""
    return {col: _to_bson(val) for col, val in zip(entity.columns[1:], row[1:], strict=True)}


def _flat_doc(entity: Entity, row: Row) -> dict:
    return {"_id": row[0], **_fields(entity, row)}


def order_document(order: Row, items: Iterable[Row], payments: Iterable[Row]) -> dict:
    """One order with its items and payments embedded, each sorted by sequence number."""
    doc = _flat_doc(ORDERS, order)
    doc["items"] = [_fields(ORDER_ITEMS, r) for r in sorted(items, key=lambda r: r[1])]
    doc["payments"] = [_fields(PAYMENTS, r) for r in sorted(payments, key=lambda r: r[1])]
    return doc


def iter_documents(tables: Tables, collection: str) -> Iterator[dict]:
    """Yield the MongoDB documents of one collection, one at a time."""
    if collection in FLAT_ENTITIES:
        entity = FLAT_ENTITIES[collection]
        return (_flat_doc(entity, r) for r in tables.rows[collection])
    if collection == "orders":
        items = group_by_order(tables.rows["order_items"])
        payments = group_by_order(tables.rows["payments"])
        return (
            order_document(o, items.get(o[0], ()), payments.get(o[0], ()))
            for o in tables.rows["orders"]
        )
    raise ValueError(f"Unknown collection {collection!r}")


# ------------------------------------------------------------- documents -> rows
def flat_row(entity: Entity, doc: Mapping) -> Row:
    return (doc["_id"], *(_from_bson(doc.get(col)) for col in entity.columns[1:]))


def _child_rows(entity: Entity, order_id: str, children: Iterable[Mapping]) -> list[Row]:
    return [(order_id, *(_from_bson(c.get(col)) for col in entity.columns[1:])) for c in children]


def split_order(doc: Mapping) -> tuple[Row, list[Row], list[Row]]:
    """One order document -> (order row, item rows, payment rows)."""
    order_id = doc["_id"]
    items = _child_rows(ORDER_ITEMS, order_id, doc.get("items", []))
    payments = _child_rows(PAYMENTS, order_id, doc.get("payments", []))
    return flat_row(ORDERS, doc), items, payments
