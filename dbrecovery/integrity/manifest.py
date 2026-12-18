"""SHA-256 backup manifests and deliberate corruption (scenario S4).

A manifest is written right after every backup. Verifying it before a restore
detects silent corruption that the restore tools themselves may not notice.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from dbrecovery.util.safety import ensure_inside_allowed

CHUNK = 1 << 20
MANIFEST_NAME = "MANIFEST.sha256.json"


def _sha256(path: Path) -> str:
    sha = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK), b""):
            sha.update(chunk)
    return sha.hexdigest()


def _files(backup: Path) -> list[Path]:
    """The backup file itself, or every file in a backup directory except the manifest."""
    if backup.is_file():
        return [backup]
    return sorted(p for p in backup.rglob("*") if p.is_file() and p.name != MANIFEST_NAME)


def build_manifest(backup: Path) -> dict[str, str]:
    """{relative file name: SHA-256} for every file of the backup."""
    root = backup if backup.is_dir() else backup.parent
    return {str(p.relative_to(root)): _sha256(p) for p in _files(backup)}


def manifest_path(backup: Path) -> Path:
    """Inside a backup directory, or next to a single backup file."""
    return backup / MANIFEST_NAME if backup.is_dir() else backup.with_name(backup.name + ".sha256.json")


def write_manifest(backup: Path) -> Path:
    path = manifest_path(backup)
    path.write_text(json.dumps(build_manifest(backup), indent=2, sort_keys=True))
    return path


def verify_manifest(backup: Path) -> list[str]:
    """Return files whose hash differs from (or are missing vs) the manifest."""
    path = manifest_path(backup)
    if not path.exists():
        raise FileNotFoundError(f"No manifest for {backup}")
    expected = json.loads(path.read_text())
    actual = build_manifest(backup)
    return sorted(
        name for name in set(expected) | set(actual) if expected.get(name) != actual.get(name)
    )


def largest_file(backup: Path, suffix: str = "") -> Path:
    """The biggest file ending in `suffix`: the one corrupted in a MongoDB dump directory."""
    candidates = [p for p in _files(backup) if p.name.endswith(suffix)]
    if not candidates:
        raise FileNotFoundError(f"No files ending {suffix!r} in {backup}")
    return max(candidates, key=lambda p: p.stat().st_size)


def truncate(path: Path, keep_fraction: float = 0.5) -> int:
    """Cut the file, as an interrupted copy or full disk would. Returns new size."""
    if not 0 < keep_fraction < 1:
        raise ValueError("keep_fraction must be between 0 and 1")
    path = ensure_inside_allowed(path)
    new_size = int(path.stat().st_size * keep_fraction)
    with open(path, "r+b") as fh:
        fh.truncate(new_size)
    return new_size


def bitflip(path: Path, at_fraction: float = 0.5) -> int:
    """Flip the lowest bit of one byte (silent media corruption). Returns the offset."""
    path = ensure_inside_allowed(path)
    size = path.stat().st_size
    if size == 0:
        raise ValueError("Cannot corrupt an empty file")
    offset = min(size - 1, int(size * at_fraction))
    with open(path, "r+b") as fh:
        fh.seek(offset)
        byte = fh.read(1)[0]
        fh.seek(offset)
        fh.write(bytes([byte ^ 0x01]))
    return offset
