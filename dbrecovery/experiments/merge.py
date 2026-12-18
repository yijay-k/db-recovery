"""Combine runs of different engines into one run folder.

The two engines can't share a resumed run (the saved plan includes the engines), and they
must not run at the same time (CPU and timing numbers would disturb each other). So each
engine runs into its own folder, and this joins them into one folder for `make analyse`:

    python -m dbrecovery experiment merge --out results/final \
        --inputs results/final-mongodb results/final-mysql --sizes 10k,25k,50k,full
"""
from __future__ import annotations

import csv
import json
import os
import tempfile
from pathlib import Path

from dbrecovery.experiments.results import COLUMNS

SHARED_PLAN_KEYS = ("repetitions", "warmup", "corruption")


class MergeError(ValueError):
    """The inputs can't be combined without losing or double-counting rows."""


def _read_rows(raw: Path) -> list[dict]:
    with raw.open(newline="") as fh:
        reader = csv.DictReader(fh)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise MergeError(f"{raw} has different columns from this version of the runner")
        return list(reader)


def _read_env(run: Path) -> dict:
    env_file = run / "environment.json"
    if not env_file.exists():
        raise MergeError(f"{run} has no environment.json")
    return json.loads(env_file.read_text())


def merged_environment(envs: list[dict], sizes: tuple[str, ...]) -> dict:
    """One environment.json: same machine and plan (except engines and sizes); engines from every run.

    Only `sizes` are kept, and every run must have measured all of them, so both engines are
    compared on exactly the same dataset sizes.
    """
    first = envs[0]
    for env in envs:
        missing = [s for s in sizes if s not in env["plan"].get("sizes", [])]
        if missing:
            raise MergeError(f"the run of {env['plan'].get('engines')} has no size(s) {missing}")
    for env in envs[1:]:
        if env.get("machine") != first.get("machine"):
            raise MergeError("runs were made on different machines")
        for key in SHARED_PLAN_KEYS:
            if env["plan"].get(key) != first["plan"].get(key):
                raise MergeError(f"runs used a different plan {key!r}: "
                                 f"{first['plan'].get(key)} vs {env['plan'].get(key)}")
    engines: dict = {}
    for env in envs:
        overlap = set(engines) & set(env.get("engines", {}))
        if overlap:
            raise MergeError(f"engine(s) {sorted(overlap)} appear in more than one run")
        engines = {**engines, **env.get("engines", {})}
    plan = {**first["plan"], "sizes": list(sizes),
            "engines": [e for env in envs for e in env["plan"]["engines"]]}
    return {
        **first,
        "plan": plan,
        "engines": engines,
        "merged_from": [{"started_at": e.get("started_at"), "git_commit": e.get("git_commit"),
                         "engines": e["plan"]["engines"]} for e in envs],
    }


def _write_atomic(path: Path, write) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", newline="") as fh:
            write(fh)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def merge_runs(inputs: list[Path], out: Path, sizes: tuple[str, ...]) -> int:
    """Write out/raw.csv and out/environment.json from the inputs (rows of `sizes` only); return the row count."""
    if len(inputs) < 2:
        raise MergeError("give at least two runs to merge")
    if (out / "raw.csv").exists():
        raise MergeError(f"{out} already has a raw.csv; choose another --out")
    envs = [_read_env(run) for run in inputs]
    environment = merged_environment(envs, sizes)   # refuses overlapping engines before any write
    rows = [row for run in inputs for row in _read_rows(run / "raw.csv") if row["size"] in sizes]
    out.mkdir(parents=True, exist_ok=True)

    def write_csv(fh) -> None:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    _write_atomic(out / "raw.csv", write_csv)
    _write_atomic(out / "environment.json", lambda fh: fh.write(json.dumps(environment, indent=2) + "\n"))
    return len(rows)
