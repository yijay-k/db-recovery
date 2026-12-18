"""Central configuration loaded from environment variables (.env).

All settings are immutable (frozen dataclasses). Secrets come only from `.env`
(gitignored). Database names are validated so a typo can never point the
destructive benchmark code at someone else's database.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# ---- Paths ----------------------------------------------------------------
DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw"
BACKUP_DIR = PROJECT_ROOT / "backups"
RESULTS_DIR = PROJECT_ROOT / "results"
RUNTIME_DIR = PROJECT_ROOT / ".runtime"          # local mongod data, logs, keyfile

# ---- Experiment constants -------------------------------------------------
DATASET_SIZES: tuple[str, ...] = ("10k", "25k", "50k", "full", "scale5x")
SIZE_ORDERS = {"1k": 1_000, "10k": 10_000, "25k": 25_000, "50k": 50_000}
SCALE_UP_FACTOR = 5
SAMPLE_SEED = 42
REPETITIONS = 5
WARMUP_RUNS = 1
DELETE_FRACTION = 0.10          # scenario S3: share of orders "accidentally" deleted
POST_BACKUP_WRITES = 200        # scenario S3: new orders written after the base backup
POST_BACKUP_UPDATES = 100       # scenario S3: existing orders whose status changes after the backup
S2_TABLE = "products"           # scenario S2: the table/collection that is dropped (same data in both DBs)
DELETE_CHUNK = 5_000            # scenario S3: ids per DELETE statement / deleteMany call
TOOL_TIMEOUT_SECONDS = 3600     # hard limit for any single dump/restore command
LOAD_BATCH_SIZE = 5_000
GZIP_BIN = "/usr/bin/gzip"      # pinned: same binary every run
TEST_DATABASE = "shopdb_test"
ALLOWED_DATABASE_RE = re.compile(r"^shopdb_(bench|test)$")


class ConfigError(RuntimeError):
    """Raised when a required setting is missing or invalid."""


def _require(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ConfigError(f"Missing setting {name}. Copy .env.example to .env and fill it in.")
    return value


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc


def validate_database_name(name: str) -> str:
    """Return `name` if it is one of the two benchmark databases, else raise ConfigError."""
    if not ALLOWED_DATABASE_RE.match(name):
        raise ConfigError(
            f"Refusing to use database {name!r}: only shopdb_bench / shopdb_test are allowed, "
            "because the benchmark drops and recreates it."
        )
    return name


def _creds(prefix: str) -> "Credentials":
    return Credentials(_require(f"{prefix}_USER"), _require(f"{prefix}_PASSWORD"))


@dataclass(frozen=True)
class Credentials:
    user: str
    password: str

    def __repr__(self) -> str:  # never leak passwords into logs/tracebacks
        return f"Credentials(user={self.user!r}, password='***')"


@dataclass(frozen=True)
class MySQLConfig:
    bin_dir: Path
    host: str
    port: int
    database: str
    root: Credentials | None
    admin: Credentials        # owns the benchmark schema; restores + replays
    backup: Credentials       # read-only + binlog access; takes backups

    def tool(self, name: str) -> str:
        return str(self.bin_dir / name)

    def with_database(self, name: str) -> "MySQLConfig":
        return replace(self, database=validate_database_name(name))


@dataclass(frozen=True)
class MongoConfig:
    bin_dir: Path
    host: str
    port: int
    replset: str
    database: str
    root: Credentials         # setup / server management only
    admin: Credentials        # readWrite + dbAdmin on the benchmark DBs
    backup: Credentials       # built-in `backup` role
    restore: Credentials      # built-in `restore` role
    pitr: Credentials         # oplog replay (needs anyAction - see engines/mongo/server.py)

    def tool(self, name: str) -> str:
        return str(self.bin_dir / name)

    def uri(self, creds: Credentials) -> str:
        return (
            f"mongodb://{quote_plus(creds.user)}:{quote_plus(creds.password)}"
            f"@{self.host}:{self.port}/?authSource=admin&directConnection=true"
        )

    def with_database(self, name: str) -> "MongoConfig":
        return replace(self, database=validate_database_name(name))


def load_mysql_config() -> MySQLConfig:
    root_pw = os.getenv("MYSQL_ROOT_PASSWORD", "").strip()
    return MySQLConfig(
        bin_dir=Path(os.getenv("MYSQL_BIN_DIR", "/usr/local/mysql/bin")),
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=_int("MYSQL_PORT", 3306),
        database=validate_database_name(os.getenv("MYSQL_DATABASE", "shopdb_bench")),
        root=Credentials(os.getenv("MYSQL_ROOT_USER", "root"), root_pw) if root_pw else None,
        admin=_creds("MYSQL_BENCH"),
        backup=_creds("MYSQL_BACKUP"),
    )


def load_mongo_config() -> MongoConfig:
    return MongoConfig(
        bin_dir=Path(os.getenv("MONGO_BIN_DIR", "/opt/homebrew/bin")),
        host=os.getenv("MONGO_HOST", "127.0.0.1"),
        port=_int("MONGO_PORT", 27018),
        replset=os.getenv("MONGO_REPLSET", "rs0"),
        database=validate_database_name(os.getenv("MONGO_DATABASE", "shopdb_bench")),
        root=_creds("MONGO_ADMIN"),
        admin=_creds("MONGO_BENCH"),
        backup=_creds("MONGO_BACKUP"),
        restore=_creds("MONGO_RESTORE"),
        pitr=_creds("MONGO_PITR"),
    )
