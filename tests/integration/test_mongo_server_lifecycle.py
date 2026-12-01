"""Start, inspect and stop a throwaway mongod (port 27119, temp dirs)."""
from dataclasses import replace

import pytest

from dbrecovery.config import ConfigError, load_mongo_config
from dbrecovery.engines.mongo import server

PORT = 27119


@pytest.fixture
def scratch(tmp_path):
    try:
        cfg = replace(load_mongo_config(), port=PORT)
    except ConfigError as exc:
        pytest.skip(str(exc))
    if not (cfg.bin_dir / "mongod").exists():
        pytest.skip("mongod not installed")
    paths = server.Paths(tmp_path / "data", tmp_path / "logs", tmp_path / "key")
    yield cfg, paths
    try:
        server.stop(cfg, paths)
    except server.MongoServerError:
        pass


def test_start_status_restart_stop(scratch):
    cfg, paths = scratch
    assert server.status(cfg) == {"running": False}
    server.start(cfg, paths)
    state = server.status(cfg)
    assert state["running"] and state["primary"] and state["replica_set"] == cfg.replset
    server.start(cfg, paths)                         # idempotent on a running server
    assert server.stop(cfg, paths) is True
    assert server.stop(cfg, paths) is False          # nothing left to stop


def test_refuses_foreign_server_on_port(scratch, tmp_path):
    cfg, paths = scratch
    server.start(cfg, paths)
    other = server.Paths(tmp_path / "elsewhere", paths.logs, paths.keyfile)
    with pytest.raises(server.MongoServerError, match="another mongod"):
        server.stop(cfg, other)
