"""Temporary option files so passwords never appear on a command line.

`--password=...` or a URI containing a password is visible to anyone who can
run `ps`. Instead a 0600 option file is written, read by the tool, and deleted.
"""
from __future__ import annotations

import contextlib
import os
import tempfile
from pathlib import Path
from typing import Iterator

from dbrecovery.config import ConfigError, Credentials


@contextlib.contextmanager
def _private_file(content: str, suffix: str) -> Iterator[Path]:
    fd, name = tempfile.mkstemp(prefix="dbr-", suffix=suffix)  # created 0600 by mkstemp
    path = Path(name)
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(content)
        yield path
    finally:
        path.unlink(missing_ok=True)


def _check(value: str) -> str:
    if "\n" in value or "\r" in value:
        raise ConfigError("Passwords/usernames must not contain line breaks")
    return value


def _quote(value: str) -> str:
    return _check(value).replace("\\", "\\\\").replace('"', '\\"')


@contextlib.contextmanager
def mysql_defaults_file(creds: Credentials, host: str, port: int) -> Iterator[Path]:
    """[client] option file for --defaults-extra-file (must be the FIRST argument)."""
    content = (
        "[client]\n"
        f'user="{_quote(creds.user)}"\n'
        f'password="{_quote(creds.password)}"\n'
        f"host={host}\nport={port}\nprotocol=TCP\n"
    )
    with _private_file(content, ".cnf") as path:
        yield path


@contextlib.contextmanager
def mongo_tool_config(password: str) -> Iterator[Path]:
    """YAML file for mongodump/mongorestore --config holding only the password."""
    with _private_file(f'password: "{_quote(password)}"\n', ".yaml") as path:
        yield path
