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
    return {m[1]: m[2].strip() for line in text.splitlines() if (m := LINE_RE.match(line.strip()))}


def _fill(key: str, value: str) -> str:
    if value or key in USER_ONLY_KEYS or not key.endswith("_PASSWORD"):
        return value
    return secrets.token_urlsafe(PASSWORD_BYTES)


def ensure_env(template: Path, target: Path) -> list[str]:
    """Write/complete `target`. Returns the keys that were added or filled."""
    template_values = _parse(template.read_text())
    if not target.exists():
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
    existing_text = target.read_text()
    existing = _parse(existing_text)
    missing = [k for k in template_values if k not in existing]
    empty = [k for k, v in existing.items() if not v and _fill(k, v)]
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
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(content)
    os.chmod(path, 0o600)
