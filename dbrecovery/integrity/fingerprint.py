"""Database-independent integrity and completeness checks.

Both databases are reduced to the same canonical rows (dbrecovery.data.schema)
and fed, row by row, into a `Fingerprinter` per entity:
  * count       - number of rows
  * digest      - order-independent multiset hash: sum of 128-bit BLAKE2b row
                  hashes mod 2**128 (no sorting, so constant extra memory)
  * row_hashes  - {64-bit key hash: 128-bit row hash}, to count missing,
                  extra and changed (stale) records

Hashes are deterministic across processes, so a snapshot can be saved and
compared later. Values are type-tagged, so a restore that turns an int into a
string or a Decimal into a float is detected rather than hidden.

Comparing the snapshot taken BEFORE a failure with the one taken AFTER
recovery gives: integrity (digests equal), completeness (% of expected rows
present), records lost (measured RPO, in rows) and stale rows (present but old).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from hashlib import blake2b
from types import MappingProxyType
from typing import Iterable, Mapping

from dbrecovery.data.schema import ENTITIES, ENTITY_BY_NAME, Entity
from dbrecovery.data.tables import Row, Tables

FIELD_SEP = "\x1f"
NULL_TOKEN = "\x00"          # cannot occur in real data, unlike the string "\N"
MOD128 = 1 << 128
SUMMARY_KEYS = ("expected_rows", "recovered_rows", "records_lost", "records_stale",
                "completeness_pct", "integrity_ok")


def canonical_value(value) -> str:
    """Type-tagged text form of one value, identical for both databases' drivers."""
    if value is None:
        return NULL_TOKEN
    if isinstance(value, bool):
        return f"b:{int(value)}"
    if isinstance(value, int):
        return f"i:{value}"
    if isinstance(value, Decimal):
        return f"d:{value:.2f}"
    if isinstance(value, datetime):
        return "t:" + value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, float):
        return f"f:{value!r}"
    if isinstance(value, str):
        return f"s:{value}"
    return f"{type(value).__name__}:{value}"


def canonical_line(row: Row) -> str:
    return FIELD_SEP.join(canonical_value(v) for v in row)


def _h(text: str, size: int) -> int:
    """BLAKE2b hash of `text` as an integer of `size` bytes."""
    return int.from_bytes(blake2b(text.encode("utf-8"), digest_size=size).digest(), "big")


@dataclass(frozen=True)
class TableFingerprint:
    name: str
    count: int
    digest: str
    duplicate_keys: int
    row_hashes: Mapping[int, int]


class Fingerprinter:
    """Accumulates one entity's rows; call `result()` once at the end."""

    def __init__(self, entity: Entity):
        self.entity = entity
        self._key_idx = [entity.columns.index(k) for k in entity.key]
        self._rows: dict[int, int] = {}
        self._sum = 0
        self._count = 0
        self._dupes = 0

    def add(self, row: Row) -> None:
        row_hash = _h(canonical_line(row), 16)
        key_hash = _h(FIELD_SEP.join(canonical_value(row[i]) for i in self._key_idx), 8)
        if key_hash in self._rows:
            self._dupes += 1
        self._rows[key_hash] = row_hash
        self._sum = (self._sum + row_hash) % MOD128
        self._count += 1

    def add_all(self, rows: Iterable[Row]) -> "Fingerprinter":
        for row in rows:
            self.add(row)
        return self

    def result(self) -> TableFingerprint:
        return TableFingerprint(
            name=self.entity.name,
            count=self._count,
            digest=f"{self._sum:032x}",
            duplicate_keys=self._dupes,
            row_hashes=MappingProxyType(self._rows),
        )


Snapshot = Mapping[str, TableFingerprint]


def fingerprint_rows(entity: Entity, rows: Iterable[Row]) -> TableFingerprint:
    return Fingerprinter(entity).add_all(rows).result()


def snapshot_from_tables(tables: Tables) -> dict[str, TableFingerprint]:
    return {name: fingerprint_rows(ENTITY_BY_NAME[name], rows) for name, rows in tables.rows.items()}


@dataclass(frozen=True)
class TableDiff:
    expected_count: int
    actual_count: int
    missing: int
    extra: int
    changed: int
    digest_match: bool


@dataclass(frozen=True)
class IntegrityReport:
    tables: Mapping[str, TableDiff]
    expected_rows: int
    recovered_rows: int
    records_lost: int
    records_stale: int
    completeness_pct: float
    integrity_ok: bool

    def as_dict(self) -> dict:
        """Flat summary plus <table>_missing/_extra/_changed, as used by the result CSV."""
        flat = {k: getattr(self, k) for k in SUMMARY_KEYS}
        for name, diff in self.tables.items():
            flat[f"{name}_missing"] = diff.missing
            flat[f"{name}_extra"] = diff.extra
            flat[f"{name}_changed"] = diff.changed
        return flat

    def to_json(self) -> dict:
        """Summary plus the full per-table diffs, nested."""
        summary = {k: getattr(self, k) for k in SUMMARY_KEYS}
        return {**summary, "tables": {k: asdict(v) for k, v in self.tables.items()}}


def _empty(name: str) -> TableFingerprint:
    return TableFingerprint(name, 0, f"{0:032x}", 0, MappingProxyType({}))


def compare(expected: Snapshot, actual: Snapshot) -> IntegrityReport:
    """What `actual` lacks, adds or changed compared with `expected`; missing tables count as empty."""
    diffs = {}
    for entity in ENTITIES:
        exp = expected.get(entity.name, _empty(entity.name))
        act = actual.get(entity.name, _empty(entity.name))
        exp_rows, act_rows = exp.row_hashes, act.row_hashes
        diffs[entity.name] = TableDiff(
            expected_count=exp.count,
            actual_count=act.count,
            missing=sum(1 for k in exp_rows if k not in act_rows),
            extra=sum(1 for k in act_rows if k not in exp_rows),
            changed=sum(1 for k, h in exp_rows.items() if k in act_rows and act_rows[k] != h),
            digest_match=exp.digest == act.digest and exp.count == act.count,
        )
    expected_rows = sum(d.expected_count for d in diffs.values())
    lost = sum(d.missing for d in diffs.values())
    completeness = 100.0 if expected_rows == 0 else round(100 * (expected_rows - lost) / expected_rows, 4)
    return IntegrityReport(
        tables=MappingProxyType(diffs),
        expected_rows=expected_rows,
        recovered_rows=expected_rows - lost,
        records_lost=lost,
        records_stale=sum(d.changed for d in diffs.values()),
        completeness_pct=completeness,
        integrity_ok=all(d.digest_match for d in diffs.values()),
    )
