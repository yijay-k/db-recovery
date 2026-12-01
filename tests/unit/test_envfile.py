import stat

from dbrecovery.envfile import ensure_env

TEMPLATE = "# c\nMYSQL_ROOT_PASSWORD=\nMYSQL_BENCH_USER=bench_admin\nMYSQL_BENCH_PASSWORD=\nMONGO_PORT=27018\n"


def _read(path):
    return dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)


def test_creates_env_with_random_bench_passwords(tmp_path):
    tpl, env = tmp_path / ".env.example", tmp_path / ".env"
    tpl.write_text(TEMPLATE)
    changed = ensure_env(tpl, env)
    values = _read(env)
    assert changed == ["MYSQL_BENCH_PASSWORD"]
    assert len(values["MYSQL_BENCH_PASSWORD"]) >= 20
    assert values["MYSQL_ROOT_PASSWORD"] == ""            # only the user types this
    assert values["MONGO_PORT"] == "27018"
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
    assert "# c" in env.read_text()


def test_never_overwrites_and_appends_new_keys(tmp_path):
    tpl, env = tmp_path / ".env.example", tmp_path / ".env"
    tpl.write_text(TEMPLATE + "MONGO_PITR_PASSWORD=\n")
    env.write_text("MYSQL_ROOT_PASSWORD=mine\nMYSQL_BENCH_USER=bench_admin\nMYSQL_BENCH_PASSWORD=keep\nMONGO_PORT=1\n")
    changed = ensure_env(tpl, env)
    values = _read(env)
    assert values["MYSQL_ROOT_PASSWORD"] == "mine" and values["MYSQL_BENCH_PASSWORD"] == "keep"
    assert values["MONGO_PORT"] == "1" and len(values["MONGO_PITR_PASSWORD"]) >= 20
    assert changed == ["MONGO_PITR_PASSWORD"]
    assert ensure_env(tpl, env) == []                     # idempotent


def test_fills_empty_bench_password_in_existing_file(tmp_path):
    tpl, env = tmp_path / ".env.example", tmp_path / ".env"
    tpl.write_text(TEMPLATE)
    env.write_text("MYSQL_ROOT_PASSWORD=\nMYSQL_BENCH_USER=bench_admin\nMYSQL_BENCH_PASSWORD=\nMONGO_PORT=27018\n")
    assert ensure_env(tpl, env) == ["MYSQL_BENCH_PASSWORD"]
    assert _read(env)["MYSQL_ROOT_PASSWORD"] == ""
