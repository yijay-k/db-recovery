"""Single source of truth for the logical schema shared by MySQL and MongoDB.

Every entity has a fixed, ordered list of canonical columns. Loaders, the
integrity checker and the MongoDB document mapper all use these definitions,
so both databases are compared on exactly the same logical data.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Entity:
    name: str
    columns: tuple[str, ...]
    key: tuple[str, ...]
    decimal_cols: tuple[str, ...] = ()
    datetime_cols: tuple[str, ...] = ()
    int_cols: tuple[str, ...] = ()


CUSTOMERS = Entity(
    name="customers",
    columns=("customer_id", "customer_unique_id", "zip_code_prefix", "city", "state"),
    key=("customer_id",),
)

SELLERS = Entity(
    name="sellers",
    columns=("seller_id", "zip_code_prefix", "city", "state"),
    key=("seller_id",),
)

PRODUCTS = Entity(
    name="products",
    columns=(
        "product_id", "category_name", "name_length", "description_length",
        "photos_qty", "weight_g", "length_cm", "height_cm", "width_cm",
    ),
    key=("product_id",),
    int_cols=(
        "name_length", "description_length", "photos_qty",
        "weight_g", "length_cm", "height_cm", "width_cm",
    ),
)

ORDERS = Entity(
    name="orders",
    columns=(
        "order_id", "customer_id", "status", "purchase_ts", "approved_at",
        "delivered_carrier_at", "delivered_customer_at", "estimated_delivery_at",
    ),
    key=("order_id",),
    datetime_cols=(
        "purchase_ts", "approved_at", "delivered_carrier_at",
        "delivered_customer_at", "estimated_delivery_at",
    ),
)

ORDER_ITEMS = Entity(
    name="order_items",
    columns=(
        "order_id", "item_seq", "product_id", "seller_id",
        "shipping_limit_at", "price", "freight_value",
    ),
    key=("order_id", "item_seq"),
    decimal_cols=("price", "freight_value"),
    datetime_cols=("shipping_limit_at",),
    int_cols=("item_seq",),
)

PAYMENTS = Entity(
    name="payments",
    columns=("order_id", "payment_seq", "payment_type", "installments", "value"),
    key=("order_id", "payment_seq"),
    decimal_cols=("value",),
    int_cols=("payment_seq", "installments"),
)

# Load order respects foreign keys (parents first).
ENTITIES: tuple[Entity, ...] = (CUSTOMERS, SELLERS, PRODUCTS, ORDERS, ORDER_ITEMS, PAYMENTS)
ENTITY_BY_NAME = {e.name: e for e in ENTITIES}

# Entities that MongoDB embeds inside the `orders` document.
EMBEDDED_IN_ORDERS = {"order_items": "items", "payments": "payments"}
MONGO_COLLECTIONS = ("customers", "sellers", "products", "orders")
