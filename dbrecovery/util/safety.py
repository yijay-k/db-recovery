"""Guards for destructive filesystem operations and child-process environments."""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from dbrecovery.config import BACKUP_DIR

SECRET_MARKERS = ("PASSWORD", "SECRET", "TOKEN")


class UnsafePathError(RuntimeError):
    """Raised when code tries to delete something outside the allowed areas."""


def allowed_roots() -> tuple[Path, ...]:
    """The only places files may be deleted or corrupted: backups/ and the system temp folder."""
    return (BACKUP_DIR.resolve(), Path(tempfile.gettempdir()).resolve())


def ensure_inside_allowed(path: Path) -> Path:
    """Resolved `path` if it is strictly inside an allowed root, else UnsafePathError."""
    resolved = Path(path).resolve()
    for root in allowed_roots():
        if resolved != root and resolved.is_relative_to(root):
            return resolved
    raise UnsafePathError(f"Refusing to modify {resolved}: not inside {allowed_roots()}")


def fresh_dir(path: Path) -> Path:
    """Empty (or create) a backup working directory - only inside allowed roots."""
    resolved = ensure_inside_allowed(path)
    if resolved.exists():
        shutil.rmtree(resolved)
    resolved.mkdir(parents=True)
    return resolved


def remove_path(path: Path) -> None:
    """Delete a partial backup file/dir after a failure (allowed roots only)."""
    resolved = ensure_inside_allowed(path)
    if resolved.is_dir():
        shutil.rmtree(resolved, ignore_errors=True)
    else:
        resolved.unlink(missing_ok=True)


def scrubbed_env() -> dict[str, str]:
    """Environment for child processes without any password/secret variables."""
    return {
        k: v for k, v in os.environ.items()
        if not any(marker in k.upper() for marker in SECRET_MARKERS)
    }


def fsync_tree(path: Path) -> None:
    """Flush a backup file (or every file in a backup directory) to stable storage."""
    path = Path(path)
    files = [path] if path.is_file() else [p for p in path.rglob("*") if p.is_file()]
    for file in files:
        fd = os.open(file, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
