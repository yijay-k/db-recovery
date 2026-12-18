"""Manage the project-local MongoDB replica set (`make mongo-start/stop/status`).

  start  - create keyfile (0400, no readable window), launch mongod with auth,
           initiate the replica set, create users. Idempotent.
  stop   - clean shutdown through the `shutdown` command (mongod --shutdown is
           Linux-only and fails on macOS).
  status - is it up, is it ours, is it primary.

Data, logs and keyfile live in `.runtime/` so the Homebrew instance is untouched.

Users (auth DB `admin`), least privilege per task:
  root     root                                   setup and shutdown only
  admin    readWrite + dbAdmin on shopdb_bench/test,  load data, simulate failures
           clusterMonitor (server pid for CPU metrics)
  backup   built-in `backup`                       mongodump (+ oplog read)
  restore  built-in `restore`                      mongorestore
  pitr     benchOplogReplay = anyAction/anyResource mongorestore --oplogReplay ONLY
"""
from __future__ import annotations

import base64
import logging
import os
import secrets
import socket
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pymongo import MongoClient
from pymongo.errors import AutoReconnect, ConnectionFailure, OperationFailure, PyMongoError

from dbrecovery.config import RUNTIME_DIR, TEST_DATABASE, MongoConfig
from dbrecovery.util.safety import scrubbed_env

log = logging.getLogger(__name__)
OPLOG_REPLAY_ROLE = "benchOplogReplay"
PRIMARY_WAIT_SECONDS = 30
SHUTDOWN_WAIT_SECONDS = 30
KEYFILE_BYTES = 756
CODE_UNAUTHORIZED, CODE_NOT_YET_INITIALIZED, CODE_USER_EXISTS = 13, 94, 51003


@dataclass(frozen=True)
class Paths:
    data: Path
    logs: Path
    keyfile: Path

    @staticmethod
    def default() -> "Paths":
        return Paths(RUNTIME_DIR / "mongo-data", RUNTIME_DIR / "mongo-logs", RUNTIME_DIR / "mongo-keyfile")


class MongoServerError(RuntimeError):
    """Raised when the local server cannot be started, identified or stopped."""


# ------------------------------------------------------------------- helpers
def _port_open(host: str, port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex((host, port)) == 0


def _no_auth(cfg: MongoConfig) -> MongoClient[dict[str, Any]]:
    return MongoClient(host=cfg.host, port=cfg.port, directConnection=True, serverSelectionTimeoutMS=5000)


def _root(cfg: MongoConfig) -> MongoClient[dict[str, Any]]:
    return MongoClient(cfg.uri(cfg.root), serverSelectionTimeoutMS=5000)


def ensure_keyfile(path: Path) -> Path:
    """Create the replica-set keyfile with mode 0400 atomically (O_EXCL)."""
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
    with os.fdopen(fd, "wb") as fh:
        fh.write(base64.b64encode(secrets.token_bytes(KEYFILE_BYTES)))
    return path


def _launch(cfg: MongoConfig, paths: Paths) -> None:
    """Start mongod in the background (--fork) with auth and the replica-set keyfile."""
    paths.data.mkdir(parents=True, exist_ok=True)
    paths.logs.mkdir(parents=True, exist_ok=True)
    ensure_keyfile(paths.keyfile)
    args = [
        cfg.tool("mongod"), "--replSet", cfg.replset, "--port", str(cfg.port),
        "--bind_ip", cfg.host, "--dbpath", str(paths.data),
        "--logpath", str(paths.logs / "mongod.log"), "--logappend",
        "--auth", "--keyFile", str(paths.keyfile), "--fork",
    ]
    result = subprocess.run(args, capture_output=True, text=True, env=scrubbed_env(), timeout=120)
    if result.returncode != 0:
        raise MongoServerError(f"mongod failed to start: {result.stdout[-800:]} {result.stderr[-800:]}")


def _assert_ours(cfg: MongoConfig, paths: Paths) -> None:
    """Something listens on the port: make sure it is our mongod, not another server."""
    try:
        with _root(cfg) as client:
            opts = client.admin.command("getCmdLineOpts")["parsed"]
    except PyMongoError as exc:
        raise MongoServerError(
            f"Port {cfg.port} is in use by a server this project cannot log in to: {exc}"
        ) from exc
    db_path = Path(opts.get("storage", {}).get("dbPath", "")).resolve()
    if db_path != paths.data.resolve():
        raise MongoServerError(f"Port {cfg.port} is used by another mongod (dbPath {db_path})")


# -------------------------------------------------------- replica set + users
def _ensure_replica_set(cfg: MongoConfig) -> None:
    with _no_auth(cfg) as client:
        try:
            client.admin.command("replSetGetStatus")
            return
        except OperationFailure as exc:
            if exc.code == CODE_UNAUTHORIZED:
                return                         # already initiated and users exist
            if exc.code != CODE_NOT_YET_INITIALIZED:
                raise
        client.admin.command(
            "replSetInitiate",
            {"_id": cfg.replset, "members": [{"_id": 0, "host": f"{cfg.host}:{cfg.port}"}]},
        )
        log.info("Replica set %s initiated", cfg.replset)


def _wait_for_primary(cfg: MongoConfig) -> None:
    deadline = time.monotonic() + PRIMARY_WAIT_SECONDS
    while time.monotonic() < deadline:
        with _no_auth(cfg) as client:
            if client.admin.command("hello").get("isWritablePrimary"):
                return
        time.sleep(1)
    raise MongoServerError("Replica set did not elect a primary in time")


def _ensure_root_user(cfg: MongoConfig) -> None:
    """First user via the localhost exception (only works while no users exist)."""
    with _no_auth(cfg) as client:
        try:
            client.admin.command("createUser", cfg.root.user, pwd=cfg.root.password, roles=["root"])
            log.info("Created root user %s", cfg.root.user)
        except OperationFailure as exc:
            if exc.code not in (CODE_UNAUTHORIZED, CODE_USER_EXISTS):
                raise


def _upsert_user(db, name: str, password: str, roles: list) -> None:
    """Create the user, or reset its password and roles if it already exists."""
    if db.command("usersInfo", name)["users"]:
        db.command("updateUser", name, pwd=password, roles=roles)
    else:
        db.command("createUser", name, pwd=password, roles=roles)


def user_roles(cfg: MongoConfig) -> dict[str, list]:
    """Roles of each bench account (see the table in the module docstring)."""
    bench_dbs = sorted({cfg.database, TEST_DATABASE})
    data_roles = [{"role": r, "db": d} for d in bench_dbs for r in ("readWrite", "dbAdmin")]
    return {
        cfg.admin.user: data_roles + [{"role": "clusterMonitor", "db": "admin"}],
        cfg.backup.user: [{"role": "backup", "db": "admin"}],
        cfg.restore.user: [{"role": "restore", "db": "admin"}],
        cfg.pitr.user: [{"role": OPLOG_REPLAY_ROLE, "db": "admin"}],
    }


def _ensure_bench_users(cfg: MongoConfig) -> None:
    passwords = {c.user: c.password for c in (cfg.admin, cfg.backup, cfg.restore, cfg.pitr)}
    with _root(cfg) as client:
        admin = client.admin
        if not admin.command("rolesInfo", OPLOG_REPLAY_ROLE)["roles"]:
            admin.command(
                "createRole", OPLOG_REPLAY_ROLE,
                privileges=[{"resource": {"anyResource": True}, "actions": ["anyAction"]}],
                roles=[],
            )
        for user, roles in user_roles(cfg).items():
            _upsert_user(admin, user, passwords[user], roles)
    log.info("Users ready: %s", ", ".join(passwords))


# ------------------------------------------------------------------ commands
def start(cfg: MongoConfig, paths: Paths | None = None) -> None:
    """Start (or adopt an already running) project mongod and make sure accounts exist."""
    paths = paths or Paths.default()
    if _port_open(cfg.host, cfg.port):
        log.info("Port %s already open - checking it is this project's mongod", cfg.port)
        _assert_ours(cfg, paths)
    else:
        _launch(cfg, paths)
    _ensure_replica_set(cfg)
    _wait_for_primary(cfg)
    _ensure_root_user(cfg)
    _ensure_bench_users(cfg)


def stop(cfg: MongoConfig, paths: Paths | None = None) -> bool:
    """Shut down our mongod. Returns False if nothing was running."""
    paths = paths or Paths.default()
    if not _port_open(cfg.host, cfg.port):
        return False
    _assert_ours(cfg, paths)
    with _root(cfg) as client:
        try:
            client.admin.command("shutdown", timeoutSecs=10)
        except (AutoReconnect, ConnectionFailure):
            pass                               # expected: the server closes the socket
    deadline = time.monotonic() + SHUTDOWN_WAIT_SECONDS
    while _port_open(cfg.host, cfg.port) and time.monotonic() < deadline:
        time.sleep(0.5)
    if _port_open(cfg.host, cfg.port):
        raise MongoServerError(f"mongod did not shut down within {SHUTDOWN_WAIT_SECONDS}s")
    return True


def status(cfg: MongoConfig) -> dict:
    """Is the server up, and is it the writable primary of its replica set?"""
    if not _port_open(cfg.host, cfg.port):
        return {"running": False}
    with _no_auth(cfg) as client:
        hello = client.admin.command("hello")
    return {"running": True, "primary": bool(hello.get("isWritablePrimary")),
            "replica_set": hello.get("setName"), "port": cfg.port}
