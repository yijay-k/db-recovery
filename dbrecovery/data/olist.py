"""Load, clean, subset and scale the Kaggle Olist e-commerce dataset.

Source: "Brazilian E-Commerce Public Dataset by Olist", Kaggle (CC BY-NC-SA 4.0).
https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce

All functions return new `Tables`; inputs are never modified. Values are plain
Python types (str, int, Decimal, datetime, None).
"""
from __future__ import annotations

import csv
import random
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Callable

from dbrecovery.config import SAMPLE_SEED, SCALE_UP_FACTOR, SIZE_ORDERS
from dbrecovery.data.schema import ENTITY_BY_NAME, Entity
from dbrecovery.data.tables import Row, Tables

DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
CENTS = Decimal("0.01")


class DatasetError(RuntimeError):
    """Raised when the raw dataset is missing, malformed or a request is invalid."""


# raw file -> (entity, {canonical column: raw column})
OLIST_SOURCES: dict[str, tuple[str, dict[str, str]]] = {
    "olist_customers_dataset.csv": ("customers", {
        "customer_id": "customer_id",
        "customer_unique_id": "customer_unique_id",
        "zip_code_prefix": "customer_zip_code_prefix",
        "city": "customer_city",
        "state": "customer_state",
    }),
    "olist_sellers_dataset.csv": ("sellers", {
        "seller_id": "seller_id",
        "zip_code_prefix": "seller_zip_code_prefix",
        "city": "seller_city",
        "state": "seller_state",
    }),
    "olist_products_dataset.csv": ("products", {
        "product_id": "product_id",
        "category_name": "product_category_name",
        "name_length": "product_name_lenght",          # sic - typo in the source data
        "description_length": "product_description_lenght",
        "photos_qty": "product_photos_qty",
        "weight_g": "product_weight_g",
        "length_cm": "product_length_cm",
        "height_cm": "product_height_cm",
        "width_cm": "product_width_cm",
    }),
    "olist_orders_dataset.csv": ("orders", {
        "order_id": "order_id",
        "customer_id": "customer_id",
        "status": "order_status",
        "purchase_ts": "order_purchase_timestamp",
        "approved_at": "order_approved_at",
        "delivered_carrier_at": "order_delivered_carrier_date",
        "delivered_customer_at": "order_delivered_customer_date",
        "estimated_delivery_at": "order_estimated_delivery_date",
    }),
    "olist_order_items_dataset.csv": ("order_items", {
        "order_id": "order_id",
        "item_seq": "order_item_id",
        "product_id": "product_id",
        "seller_id": "seller_id",
        "shipping_limit_at": "shipping_limit_date",
        "price": "price",
        "freight_value": "freight_value",
    }),
    "olist_order_payments_dataset.csv": ("payments", {
        "order_id": "order_id",
        "payment_seq": "payment_sequential",
        "payment_type": "payment_type",
        "installments": "payment_installments",
        "value": "payment_value",
    }),
}


# ---------------------------------------------------------------- converters
def _to_str(value: str) -> str | None:
    return value or None


def _to_int(value: str) -> int | None:
    if not value:
        return None
    try:
        return int(float(value))          # Olist stores some ints as "40.0"
    except ValueError as exc:
        raise DatasetError(f"Not an integer: {value!r}") from exc


def _to_decimal(value: str) -> Decimal | None:
    if not value:
        return None
    try:
        return Decimal(value).quantize(CENTS)
    except InvalidOperation as exc:
        raise DatasetError(f"Not a decimal: {value!r}") from exc


def _to_datetime(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, DATETIME_FORMAT)
    except ValueError as exc:
        raise DatasetError(f"Bad timestamp: {value!r}") from exc


def _converter(entity: Entity, column: str) -> Callable[[str], object]:
    if column in entity.decimal_cols:
        return _to_decimal
    if column in entity.datetime_cols:
        return _to_datetime
    if column in entity.int_cols:
        return _to_int
    return _to_str


# -------------------------------------------------------------------- loading
def _read_entity(path: Path, entity: Entity, mapping: dict[str, str]) -> tuple[Row, ...]:
    if not path.exists():
        raise DatasetError(
            f"Missing {path.name} in {path.parent}. Download the Olist dataset from Kaggle "
            "and unzip it into data/raw/."
        )
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        header = next(reader, None) or []
        missing = [raw for raw in mapping.values() if raw not in header]
        if missing:
            raise DatasetError(f"{path.name} is missing columns: {missing}")
        plan = [(header.index(mapping[col]), _converter(entity, col)) for col in entity.columns]
        rows = tuple(tuple(conv(rec[i].strip()) for i, conv in plan) for rec in reader if rec)
    return _dedupe(rows, entity)


def _dedupe(rows: tuple[Row, ...], entity: Entity) -> tuple[Row, ...]:
    idx = [entity.columns.index(k) for k in entity.key]
    seen: set = set()
    out = []
    for row in rows:
        key = tuple(row[i] for i in idx)
        if key not in seen:
            seen.add(key)
            out.append(row)
    return tuple(out)


def load_olist(raw_dir: Path) -> Tables:
    """Read the Olist CSVs and return clean, referentially consistent tables."""
    raw = {
        entity_name: _read_entity(Path(raw_dir) / filename, ENTITY_BY_NAME[entity_name], mapping)
        for filename, (entity_name, mapping) in OLIST_SOURCES.items()
    }
    return _drop_orphans(raw)


def _drop_orphans(raw: dict[str, tuple[Row, ...]]) -> Tables:
    customers = {r[0] for r in raw["customers"]}
    products = {r[0] for r in raw["products"]}
    sellers = {r[0] for r in raw["sellers"]}
    orders = tuple(r for r in raw["orders"] if r[1] in customers)
    order_ids = {r[0] for r in orders}
    items = tuple(
        r for r in raw["order_items"]
        if r[0] in order_ids and r[2] in products and r[3] in sellers
    )
    payments = tuple(r for r in raw["payments"] if r[0] in order_ids)
    return Tables.of({**raw, "orders": orders, "order_items": items, "payments": payments})


# ------------------------------------------------------------ subset / scale
def subset(tables: Tables, n_orders: int, seed: int = SAMPLE_SEED) -> Tables:
    """Deterministically sample `n_orders` orders plus everything they reference."""
    all_orders = sorted(tables.rows["orders"], key=lambda o: o[0])
    if not 0 < n_orders <= len(all_orders):
        raise DatasetError(f"Requested {n_orders} orders but only {len(all_orders)} available")
    chosen = random.Random(seed).sample(all_orders, n_orders)
    order_ids = {o[0] for o in chosen}
    customer_ids = {o[1] for o in chosen}
    items = tuple(i for i in tables.rows["order_items"] if i[0] in order_ids)
    product_ids = {i[2] for i in items}
    seller_ids = {i[3] for i in items}
    return Tables.of({
        "customers": tuple(c for c in tables.rows["customers"] if c[0] in customer_ids),
        "sellers": tuple(s for s in tables.rows["sellers"] if s[0] in seller_ids),
        "products": tuple(p for p in tables.rows["products"] if p[0] in product_ids),
        "orders": tuple(o for o in tables.rows["orders"] if o[0] in order_ids),
        "order_items": items,
        "payments": tuple(p for p in tables.rows["payments"] if p[0] in order_ids),
    })


def _suffix(value: str, copy_no: int) -> str:
    return value if copy_no == 0 else f"{value}-x{copy_no}"


def scale_up(tables: Tables, factor: int) -> Tables:
    """Clone customers/orders/items/payments `factor` times with offset IDs.

    The product and seller catalogue is shared, as in a real shop with more
    traffic. Clones differ only in their `-x<n>` ID suffix, so compression
    ratios at this size are optimistic (stated as a limitation in the report).
    """
    if factor < 1:
        raise DatasetError("Scale factor must be >= 1")
    r = tables.rows
    copies = range(factor)
    return Tables.of({
        "customers": tuple(
            (_suffix(c[0], k), _suffix(c[1], k), *c[2:]) for k in copies for c in r["customers"]
        ),
        "sellers": r["sellers"],
        "products": r["products"],
        "orders": tuple(
            (_suffix(o[0], k), _suffix(o[1], k), *o[2:]) for k in copies for o in r["orders"]
        ),
        "order_items": tuple((_suffix(i[0], k), *i[1:]) for k in copies for i in r["order_items"]),
        "payments": tuple((_suffix(p[0], k), *p[1:]) for k in copies for p in r["payments"]),
    })


def build_dataset(full: Tables, size: str) -> Tables:
    """Return the dataset for one experiment size label (see config.DATASET_SIZES)."""
    if size == "full":
        return full
    if size == "scale5x":
        return scale_up(full, SCALE_UP_FACTOR)
    if size in SIZE_ORDERS:
        return subset(full, SIZE_ORDERS[size])
    raise DatasetError(f"Unknown dataset size {size!r}")
