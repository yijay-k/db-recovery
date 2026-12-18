"""Immutable in-memory dataset shared by both database engines."""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Iterable, Mapping

from dbrecovery.data.schema import ENTITIES

Row = tuple   # one record, values in the entity's canonical column order


@dataclass(frozen=True)
class Tables:
    """Immutable bundle of entity rows (tuples in canonical column order)."""

    rows: Mapping[str, tuple[Row, ...]]

    @staticmethod
    def of(rows: Mapping[str, tuple[Row, ...]]) -> "Tables":
        return Tables(MappingProxyType({e.name: tuple(rows[e.name]) for e in ENTITIES}))

    def counts(self) -> dict[str, int]:
        return {name: len(r) for name, r in self.rows.items()}

    def total_rows(self) -> int:
        return sum(self.counts().values())


def group_by_order(rows: Iterable[Row]) -> dict[str, list[Row]]:
    """Group child rows (order items, payments) by their order id, the first column."""
    grouped: dict[str, list[Row]] = {}
    for row in rows:
        grouped.setdefault(row[0], []).append(row)
    return grouped


def referential_errors(tables: Tables) -> list[str]:
    """Human-readable foreign-key violations (empty list = consistent)."""
    r = tables.rows
    customers = {x[0] for x in r["customers"]}
    products = {x[0] for x in r["products"]}
    sellers = {x[0] for x in r["sellers"]}
    orders = {x[0] for x in r["orders"]}
    errors = [f"order {o[0]} -> missing customer {o[1]}" for o in r["orders"] if o[1] not in customers]
    for item in r["order_items"]:
        if item[0] not in orders:
            errors.append(f"item {item[:2]} -> missing order")
        if item[2] not in products:
            errors.append(f"item {item[:2]} -> missing product {item[2]}")
        if item[3] not in sellers:
            errors.append(f"item {item[:2]} -> missing seller {item[3]}")
    errors.extend(f"payment {p[:2]} -> missing order" for p in r["payments"] if p[0] not in orders)
    return errors
