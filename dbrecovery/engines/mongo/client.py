"""MongoDB data access: recreate the benchmark DB, bulk-load, snapshot."""
from __future__ import annotations

import logging
from itertools import islice
from typing import Iterable, Iterator

from pymongo import ASCENDING, MongoClient

from dbrecovery.config import LOAD_BATCH_SIZE, Credentials, MongoConfig
from dbrecovery.data.document_model import FLAT_ENTITIES, flat_row, iter_documents, split_order
from dbrecovery.data.schema import MONGO_COLLECTIONS, ORDER_ITEMS, ORDERS, PAYMENTS
from dbrecovery.data.tables import Tables
from dbrecovery.integrity.fingerprint import Fingerprinter, TableFingerprint

log = logging.getLogger(__name__)
READ_BATCH = 10_000

# Secondary indexes, the MongoDB counterparts of the KEYs in engines/mysql/schema.sql.
INDEXES = {
    "orders": [("customer_id", ASCENDING), ("purchase_ts", ASCENDING), ("items.product_id", ASCENDING)],
}


def connect(cfg: MongoConfig, creds: Credentials | None = None) -> MongoClient:
    return MongoClient(cfg.uri(creds or cfg.admin), serverSelectionTimeoutMS=10_000)


def recreate_database(cfg: MongoConfig) -> None:
    with connect(cfg) as client:
        client.drop_database(cfg.database)
        db = client[cfg.database]
        for name in MONGO_COLLECTIONS:
            db.create_collection(name)
        for coll, keys in INDEXES.items():
            for key in keys:
                db[coll].create_index([key])


def batches(items: Iterable, size: int) -> Iterator[list]:
    """Consume `items` lazily in lists of at most `size`."""
    it = iter(items)
    while batch := list(islice(it, size)):
        yield batch


def load_tables(cfg: MongoConfig, tables: Tables, batch_size: int = LOAD_BATCH_SIZE) -> dict[str, int]:
    """Stream documents in batches (freshly built dicts, so insert_many may own them)."""
    counts = {}
    with connect(cfg) as client:
        db = client[cfg.database]
        for name in MONGO_COLLECTIONS:
            inserted = 0
            for batch in batches(iter_documents(tables, name), batch_size):
                inserted += len(db[name].insert_many(batch, ordered=False).inserted_ids)
            counts[name] = inserted
    log.info("MongoDB loaded %s", counts)
    return counts


def snapshot(cfg: MongoConfig) -> dict[str, TableFingerprint]:
    """Stream every document once; orders feed three fingerprints (orders/items/payments)."""
    with connect(cfg) as client:
        db = client[cfg.database]
        existing = set(db.list_collection_names())
        result = {}
        for name, entity in FLAT_ENTITIES.items():
            fp = Fingerprinter(entity)
            if name in existing:
                for doc in db[name].find({}, batch_size=READ_BATCH):
                    fp.add(flat_row(entity, doc))
            result[name] = fp.result()
        orders, items, pays = Fingerprinter(ORDERS), Fingerprinter(ORDER_ITEMS), Fingerprinter(PAYMENTS)
        if "orders" in existing:
            for doc in db["orders"].find({}, batch_size=READ_BATCH):
                order, item_rows, pay_rows = split_order(doc)
                orders.add(order)
                items.add_all(item_rows)
                pays.add_all(pay_rows)
        result.update(orders=orders.result(), order_items=items.result(), payments=pays.result())
        return result


def collection_counts(cfg: MongoConfig) -> dict[str, int]:
    """Document count per collection (0 for a missing one)."""
    with connect(cfg) as client:
        db = client[cfg.database]
        existing = set(db.list_collection_names())
        return {n: db[n].count_documents({}) if n in existing else 0 for n in MONGO_COLLECTIONS}


def db_hash(cfg: MongoConfig) -> dict[str, str]:
    """MongoDB's native per-collection MD5 (dbHash command)."""
    with connect(cfg) as client:
        return dict(client[cfg.database].command("dbHash").get("collections", {}))


def server_pid(cfg: MongoConfig) -> int:
    """mongod's pid, used to measure server CPU."""
    with connect(cfg) as client:
        return int(client.admin.command("serverStatus")["pid"])
