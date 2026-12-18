"""One-off MySQL setup using the root account from .env.

Creates two least-privilege accounts (for 'localhost' and '127.0.0.1'):

  bench_admin   ALL on shopdb_bench / shopdb_test only, plus
                REPLICATION_APPLIER   (apply BINLOG row events during PITR replay)
                SESSION_VARIABLES_ADMIN (SET SESSION sql_log_bin / pseudo_thread_id)
  bench_backup  SELECT, SHOW VIEW, TRIGGER, LOCK TABLES, EVENT on those schemas, plus
                RELOAD (FLUSH TABLES WITH READ LOCK for --source-data),
                REPLICATION CLIENT (SHOW BINARY LOG STATUS / LOGS),
                REPLICATION SLAVE (copy binlogs with mysqlbinlog --read-from-remote-server)

Underscores are escaped in schema grants: in GRANT, `_` is a wildcard, so an
unescaped `shopdb_bench` would also match e.g. `shopdbXbench`.

Re-running revokes everything first, then grants, then verifies by logging in
as each account. Checks the server settings PITR depends on.
"""
from __future__ import annotations

import logging

import pymysql

from dbrecovery.config import TEST_DATABASE, ConfigError, Credentials, MySQLConfig

log = logging.getLogger(__name__)
HOSTS = ("localhost", "127.0.0.1")
ADMIN_GLOBAL = "REPLICATION_APPLIER, SESSION_VARIABLES_ADMIN"
BACKUP_SCHEMA = "SELECT, SHOW VIEW, TRIGGER, LOCK TABLES, EVENT"
BACKUP_GLOBAL = "RELOAD, REPLICATION CLIENT, REPLICATION SLAVE"


class SetupError(RuntimeError):
    """Raised when the server or the accounts are not fit for the experiment."""


def grant_scope(database: str) -> str:
    """GRANT target for every table of `database`, with `_` escaped (see above)."""
    return "`" + database.replace("_", "\\_") + "`.*"


def check_server(cur) -> dict:
    """Server version and binlog settings; SetupError if PITR cannot work."""
    cur.execute("SELECT @@version, @@log_bin, @@binlog_format, @@binlog_row_image, "
                "@@gtid_mode, @@binlog_expire_logs_seconds")
    version, log_bin, fmt, row_image, gtid, expire = cur.fetchone()
    settings = {"version": version, "log_bin": bool(log_bin), "binlog_format": fmt,
                "binlog_row_image": row_image, "gtid_mode": gtid,
                "binlog_expire_logs_seconds": int(expire)}
    if not settings["log_bin"]:
        raise SetupError("log_bin is OFF - point-in-time recovery needs binary logging")
    if fmt != "ROW":
        raise SetupError(f"binlog_format is {fmt}; the experiment requires ROW")
    return settings


def _reset_user(cur, creds: Credentials) -> None:
    """Create the account if needed, set its password and remove every privilege."""
    for host in HOSTS:
        cur.execute("CREATE USER IF NOT EXISTS %s@%s IDENTIFIED BY %s", (creds.user, host, creds.password))
        cur.execute("ALTER USER %s@%s IDENTIFIED BY %s", (creds.user, host, creds.password))
        cur.execute("REVOKE ALL PRIVILEGES, GRANT OPTION FROM %s@%s", (creds.user, host))


def _grant(cur, privileges: str, scope: str, user: str) -> None:
    for host in HOSTS:
        cur.execute(f"GRANT {privileges} ON {scope} TO %s@%s", (user, host))


def _check_account(cfg: MySQLConfig, creds: Credentials, statements: list[str]) -> None:
    """Log in as `creds` and run each statement; SetupError names the first one refused."""
    conn = pymysql.connect(host=cfg.host, port=cfg.port, user=creds.user,
                           password=creds.password, connect_timeout=10)
    try:
        with conn.cursor() as cur:
            for stmt in statements:
                try:
                    cur.execute(stmt)
                    cur.fetchall()
                except pymysql.MySQLError as exc:
                    raise SetupError(f"{creds.user} cannot run '{stmt}': {exc}") from exc
    finally:
        conn.close()


def _verify_accounts(cfg: MySQLConfig) -> None:
    """Log in as each account and run the statements the experiment needs."""
    _check_account(cfg, cfg.admin, ["SET SESSION sql_log_bin = 0", "SET SESSION pseudo_thread_id = 1"])
    _check_account(cfg, cfg.backup, ["SHOW BINARY LOG STATUS", "SHOW BINARY LOGS"])


def run_setup(cfg: MySQLConfig) -> dict:
    """Create/refresh both bench accounts as root, verify them, return the server settings."""
    if cfg.root is None:
        raise ConfigError("Set MYSQL_ROOT_PASSWORD in .env (used only for this setup)")
    conn = pymysql.connect(host=cfg.host, port=cfg.port, user=cfg.root.user,
                           password=cfg.root.password, autocommit=True, connect_timeout=10)
    try:
        with conn.cursor() as cur:
            settings = check_server(cur)
            _reset_user(cur, cfg.admin)
            _reset_user(cur, cfg.backup)
            for database in sorted({cfg.database, TEST_DATABASE}):
                _grant(cur, "ALL PRIVILEGES", grant_scope(database), cfg.admin.user)
                _grant(cur, BACKUP_SCHEMA, grant_scope(database), cfg.backup.user)
            _grant(cur, ADMIN_GLOBAL, "*.*", cfg.admin.user)
            _grant(cur, BACKUP_GLOBAL, "*.*", cfg.backup.user)
    finally:
        conn.close()
    _verify_accounts(cfg)
    log.info("MySQL ready: %s", settings)
    return settings
