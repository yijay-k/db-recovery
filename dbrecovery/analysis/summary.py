"""Summary tables (mean, standard deviation, n) from the raw experiment rows.

Only measured rows are used: warm-up runs and failed attempts (non-empty
`error`) are dropped first. Every table is tidy (one row per group, one value
per column) so it can be pasted into Excel or Word as it is.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from dbrecovery.experiments.results import BACKUP_FIELDS, OUTCOME_FIELDS, RESTORE_FIELDS, TABLE_FIELDS

NUMERIC = ("orders", "total_rows", "rep") + tuple(
    c for c in BACKUP_FIELDS + RESTORE_FIELDS + OUTCOME_FIELDS + TABLE_FIELDS
    if c not in ("restore_ok", "corruption_detected", "integrity_ok")
)
BOOLEAN = ("warmup", "restore_ok", "corruption_detected", "integrity_ok")
BACKUP_TECHNIQUES = ("T1", "T2", "T4")
RECOVERY_SCENARIOS = ("S1", "S2", "S3")
CASE_ORDER = ("S1-T1", "S1-T2", "S2-T4", "S2-T1", "S3-T1", "S3-T3")
MB = 1_000_000


def load_results(path: Path) -> pd.DataFrame:
    """raw.csv with numbers as numbers and "True"/"False" as booleans (empty -> NaN)."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    for col in NUMERIC:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in BOOLEAN:
        df[col] = df[col].map({"True": True, "False": False})
    return df


def measured(df: pd.DataFrame) -> pd.DataFrame:
    """Drop warm-up runs and failed attempts."""
    return df[(df["error"] == "") & (df["warmup"] != True)].copy()  # noqa: E712 (NaN-safe)


def _sorted(df: pd.DataFrame, *keys: str) -> pd.DataFrame:
    """Smallest dataset first, MySQL before MongoDB, then by `keys`."""
    return df.sort_values(["orders", "engine", *keys], ascending=[True, False, *[True] * len(keys)],
                          ignore_index=True)


def _stats(groups, column: str, name: str) -> pd.DataFrame:
    """<name>_mean and <name>_sd (sample SD) of `column` per group."""
    g = groups[column]
    return pd.DataFrame({f"{name}_mean": g.mean(), f"{name}_sd": g.std(ddof=1)})


def dataset_table(df: pd.DataFrame) -> pd.DataFrame:
    sizes = df.groupby("size", as_index=False)[["orders", "total_rows"]].first()
    return sizes.sort_values("orders", ignore_index=True)


def _backup_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Rows whose backup was a T1/T2/T4 dump (S4 corruption rows are left out)."""
    return df[df["scenario"].isin(RECOVERY_SCENARIOS) & df["technique"].isin(BACKUP_TECHNIQUES)]


def _resource_means(groups, prefix: str) -> pd.DataFrame:
    """Mean client CPU, server CPU and peak memory of the `prefix` ("backup"/"restore") step."""
    return pd.concat([groups[f"{prefix}_client_cpu_s"].mean().rename("client_cpu_s"),
                      groups[f"{prefix}_server_cpu_s"].mean().rename("server_cpu_s"),
                      groups[f"{prefix}_peak_rss_mb"].mean().rename("peak_rss_mb")], axis=1)


def backup_table(df: pd.DataFrame) -> pd.DataFrame:
    """Backup time (mean, SD), size and compression ratio per engine, size and technique."""
    rows = _backup_rows(df)
    if rows.empty:
        return pd.DataFrame()
    keys = ["engine", "size", "orders", "technique"]
    g = rows.groupby(keys)
    out = pd.concat([
        g.size().rename("n"),
        _stats(g, "backup_seconds", "backup_s"),
        (g["backup_bytes"].mean() / MB).rename("backup_mb"),
        _resource_means(g, "backup"),
    ], axis=1).reset_index()
    full = out[out["technique"] == "T1"].set_index(["engine", "size"])["backup_mb"]
    out["compression_ratio"] = [
        full.get((e, s)) / mb if t == "T2" and (e, s) in full.index and mb else float("nan")
        for e, s, t, mb in zip(out["engine"], out["size"], out["technique"], out["backup_mb"], strict=True)
    ]
    return _sorted(out, "technique")


def _recovery_rows(df: pd.DataFrame) -> pd.DataFrame:
    rows = df[df["scenario"].isin(RECOVERY_SCENARIOS)].copy()
    rows["case"] = rows["scenario"] + "-" + rows["technique"]
    return rows


def recovery_table(df: pd.DataFrame) -> pd.DataFrame:
    """Restore time (mean, SD), records lost/stale, completeness and integrity per failure case."""
    rows = _recovery_rows(df)
    if rows.empty:
        return pd.DataFrame()
    g = rows.groupby(["engine", "size", "orders", "case"])
    ok = g["integrity_ok"].sum().astype(int).astype(str) + "/" + g.size().astype(str)
    out = pd.concat([
        g.size().rename("n"),
        _stats(g, "restore_seconds", "restore_s"),
        g["replay_seconds"].mean().rename("replay_s_mean"),
        g["records_lost"].mean().rename("records_lost_mean"),
        g["records_stale"].mean().rename("records_stale_mean"),
        g["records_extra"].mean().rename("records_extra_mean"),
        g["completeness_pct"].mean().rename("completeness_pct_mean"),
        ok.rename("integrity"),
    ], axis=1).reset_index()
    out["case_order"] = out["case"].map({c: i for i, c in enumerate(CASE_ORDER)}).fillna(99)
    return _sorted(out, "case_order").drop(columns="case_order")


def pitr_table(df: pd.DataFrame) -> pd.DataFrame:
    """Scenario S3: full restore (T1) vs point-in-time recovery (T3) after the same accident."""
    s3 = df[df["scenario"] == "S3"]
    full, pitr = s3[s3["technique"] == "T1"], s3[s3["technique"] == "T3"]
    if full.empty or pitr.empty:
        return pd.DataFrame()
    keys = ["engine", "size", "orders"]
    f, p = full.groupby(keys), pitr.groupby(keys)
    out = pd.concat([
        f["restore_seconds"].mean().rename("full_restore_s"),
        p["restore_seconds"].mean().rename("pitr_restore_s"),
        p["replay_seconds"].mean().rename("replay_s"),
        p["log_backup_seconds"].mean().rename("log_backup_s"),
        p["log_backup_bytes"].mean().rename("log_backup_bytes"),
        f["records_lost"].mean().rename("full_restore_records_lost"),
        f["records_stale"].mean().rename("full_restore_stale"),
        p["records_lost"].mean().rename("pitr_records_lost"),
        p["records_stale"].mean().rename("pitr_stale"),
        (p["integrity_ok"].sum().astype(int).astype(str) + "/" + p.size().astype(str)).rename("pitr_integrity"),
    ], axis=1).reset_index()
    return _sorted(out)


def corruption_table(df: pd.DataFrame) -> pd.DataFrame:
    """Scenario S4, one row per attempt (it runs once, so there is nothing to average)."""
    s4 = df[df["scenario"] == "S4"]
    cols = ["engine", "size", "orders", "technique", "corruption", "corruption_detected", "restore_ok",
            "records_lost", "records_stale", "completeness_pct", "integrity_ok"]
    out = s4[cols].rename(columns={"corruption_detected": "detected"})
    return _sorted(out, "technique", "corruption") if not out.empty else pd.DataFrame()


def resource_table(df: pd.DataFrame) -> pd.DataFrame:
    """Client CPU, server CPU and client peak memory per backup and per recovery step."""
    keys = ["engine", "size", "orders"]
    parts = []
    backups = _backup_rows(df)
    if not backups.empty:
        b = _resource_means(backups.groupby(keys + ["technique"]), "backup").reset_index()
        b["step"] = b.pop("technique") + " backup"
        parts.append(b)
    restores = _recovery_rows(df)
    if not restores.empty:
        r = _resource_means(restores.groupby(keys + ["case"]), "restore").reset_index()
        r["step"] = r.pop("case") + " restore"
        parts.append(r)
    if not parts:
        return pd.DataFrame()
    out = pd.concat(parts, ignore_index=True)[keys + ["step", "client_cpu_s", "server_cpu_s", "peak_rss_mb"]]
    return _sorted(out, "step")
