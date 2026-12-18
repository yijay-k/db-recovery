"""The writes that happen between the base backup and the accident (scenario S3).

Built once per dataset size from the dataset itself, so MySQL and MongoDB
receive exactly the same logical changes:
  * new orders (cloned from existing ones, with their items and payments)
  * status updates on existing orders (a full restore turns these into stale rows)
  * the accidental delete of DELETE_FRACTION of the original orders
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from dbrecovery.config import DELETE_FRACTION, POST_BACKUP_UPDATES, POST_BACKUP_WRITES, SAMPLE_SEED
from dbrecovery.data.tables import Row, Tables, group_by_order

MAX_ID_LENGTH = 40               # VARCHAR(40) keys in schema.sql
STATUS_CHANGE = ("canceled", "delivered")


@dataclass(frozen=True)
class Workload:
    new_orders: tuple[Row, ...]
    new_items: tuple[Row, ...]
    new_payments: tuple[Row, ...]
    status_updates: tuple[tuple[str, str], ...]     # (order_id, new status)
    delete_ids: tuple[str, ...]

    @property
    def rows_written(self) -> int:
        """Rows a full restore from the base backup cannot bring back."""
        return len(self.new_orders) + len(self.new_items) + len(self.new_payments)


def _new_status(current: str | None) -> str:
    """Flip between the two STATUS_CHANGE values so every update really changes the row."""
    return STATUS_CHANGE[1] if current == STATUS_CHANGE[0] else STATUS_CHANGE[0]


def make_workload(
    tables: Tables,
    *,
    new_orders: int = POST_BACKUP_WRITES,
    updates: int = POST_BACKUP_UPDATES,
    delete_fraction: float = DELETE_FRACTION,
    seed: int = SAMPLE_SEED,
) -> Workload:
    """Deterministic S3 workload for `tables` (same seed -> same changes for both engines)."""
    if not 0 < delete_fraction < 1:
        raise ValueError("delete_fraction must be between 0 and 1")
    orders = sorted(tables.rows["orders"], key=lambda o: o[0])
    if not orders:
        raise ValueError("Dataset has no orders")
    rng = random.Random(seed)
    n_delete = max(1, round(len(orders) * delete_fraction))
    delete_ids = tuple(sorted(o[0] for o in rng.sample(orders, n_delete)))
    deleted = set(delete_ids)

    survivors = [o for o in orders if o[0] not in deleted]
    picked = rng.sample(survivors, min(updates, len(survivors)))
    status_updates = tuple(sorted((o[0], _new_status(o[2])) for o in picked))

    items, pays = group_by_order(tables.rows["order_items"]), group_by_order(tables.rows["payments"])
    clones: list[Row] = []
    new_items: list[Row] = []
    new_pays: list[Row] = []
    for i in range(new_orders):
        src = orders[i % len(orders)]
        new_id = f"{src[0]}-w{i}"
        if len(new_id) > MAX_ID_LENGTH:
            raise ValueError(f"Generated id {new_id!r} is longer than {MAX_ID_LENGTH} characters")
        clones.append((new_id, *src[1:]))
        new_items.extend((new_id, *r[1:]) for r in items.get(src[0], ()))
        new_pays.extend((new_id, *r[1:]) for r in pays.get(src[0], ()))
    return Workload(tuple(clones), tuple(new_items), tuple(new_pays), status_updates, delete_ids)
