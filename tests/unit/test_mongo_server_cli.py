import stat

from dbrecovery.cli import build_parser, main
from dbrecovery.config import load_mongo_config
from dbrecovery.engines.mongo.server import OPLOG_REPLAY_ROLE, ensure_keyfile, user_roles


def test_keyfile_created_read_only(tmp_path):
    key = ensure_keyfile(tmp_path / "rt" / "key")
    assert stat.S_IMODE(key.stat().st_mode) == 0o400 and len(key.read_bytes()) > 900
    assert ensure_keyfile(key) == key        # idempotent


def test_only_pitr_user_gets_superuser_role():
    cfg = load_mongo_config()
    roles = user_roles(cfg)
    holders = [u for u, rs in roles.items() if any(r["role"] == OPLOG_REPLAY_ROLE for r in rs)]
    assert holders == [cfg.pitr.user]
    assert roles[cfg.backup.user] == [{"role": "backup", "db": "admin"}]
    assert roles[cfg.restore.user] == [{"role": "restore", "db": "admin"}]


def test_parser_and_unknown_command():
    assert build_parser().parse_args(["mongo", "status"]).action == "status"


def test_data_summary_on_fixture(monkeypatch, fixture_dir, capsys):
    monkeypatch.setattr("dbrecovery.cli.DATA_RAW_DIR", fixture_dir)
    monkeypatch.setattr("dbrecovery.cli.DATASET_SIZES", ("full", "scale5x"))
    assert main(["data", "summary"]) == 0
    out = capsys.readouterr().out
    assert "scale5x" in out and "20" in out


def test_doctor_reports_without_crashing(capsys):
    code = main(["doctor"])
    out = capsys.readouterr().out
    assert code in (0, 1) and "MongoDB" in out and "MySQL" in out
