import pytest

from dbrecovery.integrity.manifest import bitflip, largest_file, truncate, verify_manifest, write_manifest
from dbrecovery.util.safety import UnsafePathError


def _dir_backup(tmp_path):
    d = tmp_path / "dump" / "db"
    d.mkdir(parents=True)
    (d / "orders.bson").write_bytes(bytes(range(256)) * 40)
    (d / "products.bson").write_bytes(b"p" * 100)
    return tmp_path / "dump"


def test_clean_backup_verifies(tmp_path):
    backup = _dir_backup(tmp_path)
    write_manifest(backup)
    assert verify_manifest(backup) == []


def test_bitflip_is_detected(tmp_path):
    backup = _dir_backup(tmp_path)
    write_manifest(backup)
    target = largest_file(backup, ".bson")
    before = target.read_bytes()
    offset = bitflip(target)
    after = target.read_bytes()
    assert before[offset] ^ after[offset] == 1 and len(before) == len(after)
    assert verify_manifest(backup) == ["db/orders.bson"]


def test_truncate_single_file_is_detected(tmp_path):
    f = tmp_path / "dump.sql"
    f.write_text("x" * 1000)
    write_manifest(f)
    assert truncate(f, 0.5) == 500
    assert verify_manifest(f) == ["dump.sql"]


def test_errors(tmp_path):
    f = tmp_path / "a.sql"
    f.write_text("abc")
    with pytest.raises(FileNotFoundError):
        verify_manifest(f)
    with pytest.raises(ValueError):
        truncate(f, 1.5)
    with pytest.raises(FileNotFoundError):
        largest_file(tmp_path, ".bson")
    empty = tmp_path / "e"
    empty.write_bytes(b"")
    with pytest.raises(ValueError):
        bitflip(empty)


def test_corruption_refused_outside_allowed_roots():
    from pathlib import Path

    with pytest.raises(UnsafePathError):
        bitflip(Path(__file__))
