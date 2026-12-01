import stat
from pathlib import Path

import pytest

from dbrecovery.config import ConfigError, Credentials, validate_database_name
from dbrecovery.util.safety import UnsafePathError, ensure_inside_allowed, fresh_dir, remove_path, scrubbed_env
from dbrecovery.util.secrets import mongo_tool_config, mysql_defaults_file


def test_database_name_allow_list():
    assert validate_database_name("shopdb_bench") == "shopdb_bench"
    assert validate_database_name("shopdb_test") == "shopdb_test"
    for bad in ("shopdb", "mysql", "admin", "shopdb_bench2", "shopdbXbench"):
        with pytest.raises(ConfigError):
            validate_database_name(bad)


def test_credentials_repr_hides_password():
    assert "s3cret" not in repr(Credentials("u", "s3cret"))


def test_paths_outside_allowed_roots_are_refused():
    for bad in (Path.home(), Path("/"), Path(__file__).resolve().parent):
        with pytest.raises(UnsafePathError):
            ensure_inside_allowed(bad)


def test_fresh_dir_and_remove_inside_tmp(tmp_path):
    target = tmp_path / "work"
    (target / "old").mkdir(parents=True)
    assert fresh_dir(target) == target.resolve() and not any(target.iterdir())
    f = target / "x.sql"
    f.write_text("x")
    remove_path(f)
    remove_path(target)
    assert not target.exists()


def test_scrubbed_env(monkeypatch):
    monkeypatch.setenv("MYSQL_ROOT_PASSWORD", "x")
    monkeypatch.setenv("API_TOKEN", "y")
    env = scrubbed_env()
    assert "MYSQL_ROOT_PASSWORD" not in env and "API_TOKEN" not in env and "PATH" in env


def test_mysql_defaults_file_is_private_and_removed():
    with mysql_defaults_file(Credentials("u", 'p"w'), "127.0.0.1", 3306) as path:
        assert 'password="p\\"w"' in path.read_text() and "port=3306" in path.read_text()
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not path.exists()


def test_mongo_config_file_and_newline_rejected():
    with mongo_tool_config("secret") as path:
        assert path.read_text() == 'password: "secret"\n'
    assert not path.exists()
    with pytest.raises(ConfigError):
        with mongo_tool_config("a\nb"):
            pass
