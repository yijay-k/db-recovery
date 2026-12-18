"""Scenario S3 workload: new writes after the base backup, then an accidental delete.

Everything is derived deterministically from the dataset and the repetition
number, so MySQL and MongoDB receive exactly the same changes in every run.

  * POST_BACKUP_WRITES new orders, each with one item and one payment
    (these rows are what a plain full restore loses: the measured RPO)
  * STATUS_UPDATES existing orders get a new status
    (a plain full restore brings back the old value: "stale" rows)
  * DELETE_FRACTION of the original orders are then deleted by mistake
    (cascading to their items and payments in both databases)
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from dbrecovery.config import DELETE_FRACTION, POST_BACKUP_WRITES, SAMPLE_SEED
from dbrecovery.data.tables import Row, Tables

STATUS_UPDATES = 50
UPDATED_STATUS = "on_hold"           # not an Olist status, so every update really changes the row
NEW_ORDER_TS = datetime(2018, 10, 20, 12, 0, 0)
NEW_ITEM_PRICE = Decimal("49.90")
NEW_ITEM_FREIGHT = Decimal("9.10")


@dataclass(frozen=True)
class Workload:
    new_orders: tuple[Row, ...]
    new_items: tuple[Row, ...]
    new_payments: tuple[Row, ...]
    updated_ids: tuple[str, ...]
    deleted_ids: tuple[str, ...]

    @property
    def new_rows(self) -> int:
        return len(self.new_orders) + len(self.new_items) + len(self.new_payments)


def build_workload(
    tables: Tables,
    rep: int,
    *,
    new_orders: int = POST_BACKUP_WRITES,
    updates: int = STATUS_UPDATES,
    delete_fraction: float = DELETE_FRACTION,
) -> Workload:
    order_ids = sorted(o[0] for o in tables.rows["orders"])
    customers = sorted(c[0] for c in tables.rows["customers"])
    items = sorted(tables.rows["order_items"], key=lambda i: (i[0], i[1]))
    if not order_ids or not customers or not items:
        raise ValueError("Dataset needs orders, customers and order items")
    rng = random.Random(SAMPLE_SEED * 1000 + rep)
    n_delete = max(1, round(delete_fraction * len(order_ids)))
    deleted = rng.sample(order_ids, n_delete)
    remaining = sorted(set(order_ids) - set(deleted))
    updated = rng.sample(remaining, min(updates, len(remaining)))

    orders_out, items_out, pays_out = [], [], []
    for n in range(new_orders):
        oid = f"s3new-r{rep}-{n:05d}"
        item = items[(n * 7919) % len(items)]                 # spread over the catalogue
        orders_out.append((oid, customers[(n * 104729) % len(customers)], "created",
                           NEW_ORDER_TS, None, None, None, None))
        items_out.append((oid, 1, item[2], item[3], None, NEW_ITEM_PRICE, NEW_ITEM_FREIGHT))
        pays_out.append((oid, 1, "credit_card", 1, NEW_ITEM_PRICE + NEW_ITEM_FREIGHT))
    return Workload(tuple(orders_out), tuple(items_out), tuple(pays_out),
                    tuple(sorted(updated)), tuple(sorted(deleted)))


def chunks(values: tuple[str, ...], size: int = 1000) -> list[tuple[str, ...]]:
    return [values[i:i + size] for i in range(0, len(values), size)]
