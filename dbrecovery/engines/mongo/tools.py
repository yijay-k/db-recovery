"""Shared command-line arguments for the MongoDB database tools."""
from __future__ import annotations

from pathlib import Path

from dbrecovery.config import Credentials, MongoConfig


def tool_args(cfg: MongoConfig, tool: str, creds: Credentials, config_file: Path) -> list[str]:
    """Base args for mongodump/mongorestore. The password lives in `config_file`."""
    return [
        cfg.tool(tool),
        f"--host={cfg.host}",
        f"--port={cfg.port}",
        f"--username={creds.user}",
        "--authenticationDatabase=admin",
        f"--config={config_file}",
        "--quiet",
    ]
