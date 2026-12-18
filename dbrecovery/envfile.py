"""Create or complete `.env` from `.env.example` without ever overwriting a value.

Every empty `*_PASSWORD` gets a random value, except the user's own
MYSQL_ROOT_PASSWORD, which only the user may type. Keys missing from an
existing .env (e.g. added in a newer version of the template) are appended.
"""
from __future__ import annotations

import os
import re
import secrets
from pathlib import Path

USER_ONLY_KEYS = frozenset({"MYSQL_ROOT_PASSWORD"})
LINE_RE = re.compile(r"^([A-Z0-9_]+)=(.*)$")
PASSWORD_BYTES = 18


def _parse(text: str) -> dict[str, str]:
    """KEY=value lines -> {KEY: value}; comments and blank lines are skipped."""
    return {m[1]: m[2].strip() for line in text.splitlines() if (m := LINE_RE.match(line.strip()))}


def _generated(key: str) -> bool:
    """Keys this tool may fill with a random password."""
    return key.endswith("_PASSWORD") and key not in USER_ONLY_KEYS


def _fill(key: str, value: str) -> str:
    """The value to write: unchanged, or a random password for an empty generated key."""
    return value if value or not _generated(key) else secrets.token_urlsafe(PASSWORD_BYTES)


def ensure_env(template: Path, target: Path) -> list[str]:
    """Write/complete `target`. Returns the keys that were added or filled."""
    if not target.exists():
        return _create(template, target)
    return _complete(template, target)


def _create(template: Path, target: Path) -> list[str]:
    """Copy the template (comments included), filling empty passwords."""
    lines, changed = [], []
    for line in template.read_text().splitlines():
        m = LINE_RE.match(line.strip())
        if m:
            value = _fill(m[1], m[2].strip())
            if value != m[2].strip():
                changed.append(m[1])
            line = f"{m[1]}={value}"
        lines.append(line)
    _write_private(target, "\n".join(lines) + "\n")
    return changed


def _complete(template: Path, target: Path) -> list[str]:
    """Fill empty passwords in place and append keys the template has but `target` lacks."""
    template_values = _parse(template.read_text())
    existing_text = target.read_text()
    existing = _parse(existing_text)
    missing = [k for k in template_values if k not in existing]
    empty = [k for k, v in existing.items() if not v and _generated(k)]
    if not missing and not empty:
        return []
    out = []
    for line in existing_text.splitlines():
        m = LINE_RE.match(line.strip())
        out.append(f"{m[1]}={_fill(m[1], '')}" if m and m[1] in empty else line)
    out += [f"{k}={_fill(k, template_values[k])}" for k in missing]
    _write_private(target, "\n".join(out) + "\n")
    return missing + empty


def _write_private(path: Path, content: str) -> None:
    """Write `content` to a file only the owner can read (0600)."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(content)
    os.chmod(path, 0o600)
