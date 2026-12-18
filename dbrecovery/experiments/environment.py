"""Record the hardware, software and settings of a run (results/<run>/environment.json).

These are the exact values for section 4.4 (Tools and Technologies) and for
reproducing the results.
"""
from __future__ import annotations

import json
import platform
import subprocess
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import TYPE_CHECKING, Mapping

import psutil

from dbrecovery import config
from dbrecovery.util.safety import scrubbed_env

if TYPE_CHECKING:
    from dbrecovery.experiments.runner import Plan

PACKAGES = ("PyMySQL", "pymongo", "psutil", "dbrecovery")
SETTINGS = ("DELETE_FRACTION", "POST_BACKUP_WRITES", "POST_BACKUP_UPDATES", "S2_TABLE", "SAMPLE_SEED",
            "SCALE_UP_FACTOR", "LOAD_BATCH_SIZE", "GZIP_BIN", "TOOL_TIMEOUT_SECONDS")


def _run(args: list[str]) -> str:
    """stdout of a short command, or "" if it fails."""
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=10, check=True,
                             env=scrubbed_env(), cwd=config.PROJECT_ROOT)
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _package(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return "not installed"


def machine() -> dict:
    """CPU, cores, RAM and OS of this computer."""
    return {
        "cpu": _run(["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"]) or platform.processor(),
        "cpu_cores": psutil.cpu_count(logical=False),
        "cpu_threads": psutil.cpu_count(logical=True),
        "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
        "os": f"macOS {platform.mac_ver()[0]}" if sys.platform == "darwin" else platform.platform(),
        "arch": platform.machine(),
    }


def collect(plan: Plan, engines: Mapping[str, dict]) -> dict:
    """Everything environment.json records; `engines` holds each Engine.describe()."""
    commit = _run(["git", "rev-parse", "HEAD"])
    return {
        "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "machine": machine(),
        "python": platform.python_version(),
        "packages": {p: _package(p) for p in PACKAGES},
        "git_commit": commit or "unknown",
        "git_dirty": bool(_run(["git", "status", "--porcelain"])) if commit else None,
        "plan": asdict(plan),
        "settings": {name: getattr(config, name) for name in SETTINGS},
        "engines": dict(engines),
    }


def write(path: Path, info: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(info, indent=2, default=str))
    return path
