"""Build results/<run>/RESULTS.md (+ tables/*.csv, charts/*.png) and the README results section.

    python -m dbrecovery analyse --run results/final [--readme]

RESULTS.md holds every table with exact numbers (mean ± standard deviation over
the measured runs) and every chart, in the order the report needs them.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import pandas as pd

from dbrecovery.analysis import charts, summary, workbook
from dbrecovery.config import PROJECT_ROOT
from dbrecovery.engines.mongo.server import OPLOG_REPLAY_ROLE
from dbrecovery.engines.mysql.setup import ADMIN_GLOBAL, BACKUP_GLOBAL, BACKUP_SCHEMA

START, END = "<!-- RESULTS:START -->", "<!-- RESULTS:END -->"   # README markers
TECHNIQUE_NAME = {"T1": "T1 full dump", "T2": "T2 gzip dump", "T3": "T3 PITR", "T4": "T4 single table"}
RESOURCE_STEPS = ["T1 backup", "T2 backup", "S1-T1 restore", "S3-T3 restore"]   # shown in the CPU/memory chart
S3_METHODS = (("Full restore (T1)", "full_restore_records_lost"), ("PITR (T3)", "pitr_records_lost"))
NONE = "_No rows for this part in this run._"


# ------------------------------------------------------------------ formatting
def _missing(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def _num(value, digits: int = 2) -> str:
    """Thousands separators and fixed decimals; "–" for a missing value."""
    if _missing(value):
        return "–"
    if isinstance(value, float) and value.is_integer() and digits == 0:
        return f"{int(value):,}"
    return f"{value:,.{digits}f}"


def _pm(mean, sd, digits: int = 2) -> str:
    """Mean ± SD as text, or only the mean when there is no SD (a single run)."""
    if _missing(sd):
        return _num(mean, digits)
    return f"{_num(mean, digits)} ± {_num(sd, digits)}"


def _yes(value) -> str:
    return "–" if _missing(value) else ("Yes" if value else "No")


def md_table(headers: list[str], rows: list[list[str]]) -> str:
    if not rows:
        return NONE
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def _engine(e: str) -> str:
    return charts.LABEL.get(e, e)


# ------------------------------------------------------------------ static table
def privilege_table() -> pd.DataFrame:
    """Least privilege actually granted by `make mysql-setup` / `make mongo-start`."""
    return pd.DataFrame([
        ("MySQL", "Backup (mysqldump, binlog copy)", "bench_backup",
         f"on the bench schemas: {BACKUP_SCHEMA}; server-wide: {BACKUP_GLOBAL}"),
        ("MySQL", "Restore", "bench_admin", f"ALL on the bench schemas only; server-wide: {ADMIN_GLOBAL}"),
        ("MySQL", "Point-in-time replay", "bench_admin", f"same as restore (BINLOG events need {ADMIN_GLOBAL})"),
        ("MongoDB", "Backup", "bench_backup", "built-in `backup` role"),
        ("MongoDB", "Restore", "bench_restore", "built-in `restore` role"),
        ("MongoDB", "Point-in-time replay", "bench_pitr",
         f"custom role `{OPLOG_REPLAY_ROLE}`: anyAction on anyResource (superuser-equivalent)"),
    ], columns=["engine", "step", "account", "privileges"])


# ------------------------------------------------------------------ sections
def _largest(table: pd.DataFrame) -> pd.DataFrame:
    """Only the rows of the largest dataset size in `table`."""
    return table[table["orders"] == table["orders"].max()] if not table.empty else table


def _size_name(table: pd.DataFrame) -> str:
    return charts.size_label(table["orders"].max()) if not table.empty else ""


Figures = dict[str, Path | None]   # chart key -> PNG path (None: no data for that chart)


def _figure(figs: Figures, key: str, caption: str) -> str:
    path = figs.get(key)
    return f"![{caption}](charts/{path.name})\n\n*{caption}*" if path else ""


def _dataset_section(tables: dict[str, pd.DataFrame], _: Figures) -> list[str]:
    return ["## 1. Dataset sizes", md_table(
        ["Size", "Orders", "Rows in all tables"],
        [[s, _num(o, 0), _num(t, 0)] for s, o, t in tables["datasets"].itertuples(index=False)])]


def _backup_section(tables: dict[str, pd.DataFrame], figs: Figures) -> list[str]:
    b = tables["backup"]
    return ["## 2. Backup time and size (T1, T2, T4)", md_table(
        ["Engine", "Size", "Technique", "Backup time (s)", "Backup size (MB)", "Compression ratio", "n"],
        [[_engine(x.engine), x.size, TECHNIQUE_NAME[x.technique], _pm(x.backup_s_mean, x.backup_s_sd),
          _num(x.backup_mb), _num(x.compression_ratio), x.n] for x in b.itertuples()] if not b.empty else []),
        _figure(figs, "backup_time", "Backup time vs dataset size (mean ± SD)"),
        _figure(figs, "backup_size", f"Backup size by technique at {_size_name(b)} orders")]


def _recovery_section(tables: dict[str, pd.DataFrame], figs: Figures) -> list[str]:
    r = tables["recovery"]
    return ["## 3. Recovery after each failure (S1–S3)", md_table(
        ["Engine", "Size", "Case", "Restore time (s)", "Records lost", "Stale rows", "Completeness (%)",
         "Integrity OK"],
        [[_engine(x.engine), x.size, x.case, _pm(x.restore_s_mean, x.restore_s_sd), _num(x.records_lost_mean, 0),
          _num(x.records_stale_mean, 0), _num(x.completeness_pct_mean), x.integrity] for x in r.itertuples()]
        if not r.empty else []),
        _figure(figs, "restore_time", "Restore time vs dataset size for each failure and technique (mean ± SD)")]


def _pitr_section(tables: dict[str, pd.DataFrame], figs: Figures) -> list[str]:
    p = tables["pitr"]
    return ["## 4. Point-in-time recovery vs full restore (S3)", md_table(
        ["Engine", "Size", "Full restore (s)", "PITR total (s)", "of which replay (s)", "Log backup (s)",
         "Log backup (MB)", "Lost: full", "Lost: PITR", "Stale: full", "Stale: PITR", "PITR exact"],
        [[_engine(x.engine), x.size, _num(x.full_restore_s), _num(x.pitr_restore_s), _num(x.replay_s),
          _num(x.log_backup_s), _num(x.log_backup_bytes / summary.MB), _num(x.full_restore_records_lost, 0),
          _num(x.pitr_records_lost, 0), _num(x.full_restore_stale, 0), _num(x.pitr_stale, 0), x.pitr_integrity]
         for x in p.itertuples()] if not p.empty else []),
        _figure(figs, "records_lost", f"Records lost after the S3 accident at {_size_name(p)} orders")]


def _corruption_section(tables: dict[str, pd.DataFrame], _: Figures) -> list[str]:
    c = tables["corruption"]
    return ["## 5. Corrupted backups (S4)", md_table(
        ["Engine", "Size", "Backup", "Damage", "Detected by SHA-256", "Restore tool reported success",
         "Records lost", "Silently changed rows", "Completeness (%)", "Data exact"],
        [[_engine(x.engine), x.size, TECHNIQUE_NAME[x.technique], x.corruption, _yes(x.detected),
          _yes(x.restore_ok), _num(x.records_lost, 0), _num(x.records_stale, 0), _num(x.completeness_pct),
          _yes(x.integrity_ok)] for x in c.itertuples()] if not c.empty else [])]


def _resource_section(tables: dict[str, pd.DataFrame], figs: Figures) -> list[str]:
    res = tables["resources"]
    big = _largest(res)
    return [f"## 6. CPU and memory at {_size_name(res)} orders (all sizes in tables/resources.csv)", md_table(
        ["Engine", "Step", "Client CPU (s)", "Server CPU (s)", "Client peak memory (MB)"],
        [[_engine(x.engine), x.step, _num(x.client_cpu_s), _num(x.server_cpu_s), _num(x.peak_rss_mb)]
         for x in big.itertuples()] if not big.empty else []),
        _figure(figs, "resources", f"CPU time and peak memory at {_size_name(res)} orders")]


def _privilege_section(tables: dict[str, pd.DataFrame], _: Figures) -> list[str]:
    return ["## 7. Privileges each step needs", md_table(
        ["Engine", "Step", "Account", "Privileges"], tables["privileges"].values.tolist())]


SECTIONS = (_dataset_section, _backup_section, _recovery_section, _pitr_section,
            _corruption_section, _resource_section, _privilege_section)


def _sections(tables: dict[str, pd.DataFrame], figs: Figures) -> list[str]:
    """The numbered RESULTS.md sections: a heading, a table and, where there is one, its chart."""
    return [part for section in SECTIONS for part in section(tables, figs) if part]


def _header(run_dir: Path, raw: pd.DataFrame, df: pd.DataFrame) -> str:
    """Title plus machine, server versions, plan and how many rows were used."""
    env_file = run_dir / "environment.json"
    env = json.loads(env_file.read_text()) if env_file.exists() else {}
    machine = env.get("machine", {})
    versions = "; ".join(f"{_engine(k)} {v.get('server', {}).get('version', '?')}"
                         for k, v in env.get("engines", {}).items())
    warm = int((raw["warmup"] == True).sum())  # noqa: E712
    errors = int((raw["error"] != "").sum())
    lines = [
        f"# Results: `{run_dir.name}`",
        "",
        f"- Machine: {machine.get('cpu', '?')}, {machine.get('ram_gb', '?')} GB RAM, {machine.get('os', '?')}",
        f"- Servers: {versions or '?'}; plan: {env.get('plan', '?')}",
        f"- Rows: {len(raw)} in raw.csv, **{len(df)} measured** used below "
        f"({warm} warm-up and {errors} failed attempts left out)",
        "- Times are mean ± standard deviation over the measured runs. Every table is also in `tables/*.csv`;"
        " charts are 300 dpi PNGs in `charts/`.",
        "- To make your own charts: `results.xlsx` has every table on its own sheet, plus every measured"
        " repetition (`measured`) and every raw row (`raw`).",
    ]
    return "\n".join(lines)


def _summary_tables(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    return {
        "datasets": summary.dataset_table(df), "backup": summary.backup_table(df),
        "recovery": summary.recovery_table(df), "pitr": summary.pitr_table(df),
        "corruption": summary.corruption_table(df), "resources": summary.resource_table(df),
        "privileges": privilege_table(),
    }


def _records_lost(pitr: pd.DataFrame) -> pd.DataFrame:
    """S3 records lost at the largest size, one row per engine and method (for the bar chart)."""
    if pitr.empty:
        return pd.DataFrame()
    top = _largest(pitr)
    return pd.concat([pd.DataFrame({"engine": top["engine"], "method": method, "lost": top[column]})
                      for method, column in S3_METHODS])


def _charts(tables: dict[str, pd.DataFrame], chart_dir: Path) -> Figures:
    """Draw every chart; a chart with no data is skipped (None)."""
    b, p = tables["backup"], tables["pitr"]
    techniques = list(summary.BACKUP_TECHNIQUES)
    return {
        "backup_time": charts.lines_by_size(b, "technique", techniques, "backup_s", "Backup time (s)",
                                            chart_dir / "backup_time.png", TECHNIQUE_NAME),
        "backup_size": charts.grouped_bars(_largest(b), "technique", techniques, "backup_mb",
                                           "Backup size (MB)", f"Backup size at {_size_name(b)} orders",
                                           chart_dir / "backup_size.png"),
        "restore_time": charts.lines_by_size(tables["recovery"], "case", list(summary.CASE_ORDER), "restore_s",
                                             "Restore time (s)", chart_dir / "restore_time.png", charts.CASE_TITLES),
        "records_lost": charts.grouped_bars(_records_lost(p), "method", [m for m, _ in S3_METHODS], "lost",
                                            "Records lost", f"S3: records lost at {_size_name(p)} orders",
                                            chart_dir / "records_lost.png", fmt="{:,.0f}"),
        "resources": charts.resource_panels(_largest(tables["resources"]), RESOURCE_STEPS,
                                            chart_dir / "resources.png"),
    }


def build(run_dir: Path) -> Path:
    """Write tables/*.csv, charts/*.png, results.xlsx and RESULTS.md for one run; return RESULTS.md."""
    run_dir = Path(run_dir)
    raw = summary.load_results(run_dir / "raw.csv")
    df = summary.measured(raw)
    tables = _summary_tables(df)
    table_dir = run_dir / "tables"
    table_dir.mkdir(exist_ok=True)
    for name, table in tables.items():
        table.to_csv(table_dir / f"{name}.csv", index=False)
    figs = _charts(tables, run_dir / "charts")
    workbook.write_workbook(run_dir / "results.xlsx", tables, df, raw)
    page = "\n\n".join([_header(run_dir, raw, df), *_sections(tables, figs)]) + "\n"
    out = run_dir / "RESULTS.md"
    out.write_text(page)
    return out


# ------------------------------------------------------------------ README
def readme_section(results_md: Path) -> str:
    """RESULTS.md rewritten for README.md: links made relative to the repo root, headings one level down."""
    rel = results_md.parent.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    body = results_md.read_text().replace("](charts/", f"]({rel}/charts/")
    body = body.replace("`tables/", f"`{rel}/tables/").replace("`charts/`", f"`{rel}/charts/`")
    body = body.replace("# Results:", "## Results:", 1).replace("\n## ", "\n### ")
    return f"_Generated by `make analyse` from `{rel}/raw.csv`. Do not edit by hand._\n\n{body}"


def update_readme(readme: Path, section: str) -> None:
    """Replace whatever is between the START and END markers with `section`."""
    text = readme.read_text()
    if START not in text or END not in text:
        raise ValueError(f"{readme} has no {START} ... {END} markers")
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    readme.write_text(f"{head}{START}\n{section.strip()}\n{END}{tail}")


def add_parser(sub) -> None:
    p = sub.add_parser("analyse", help="summary tables, charts and RESULTS.md for a run")
    p.add_argument("--run", type=Path, default=Path("results/final"))
    p.add_argument("--readme", action="store_true", help="also replace the Results section of README.md")
    p.set_defaults(fn=cmd_analyse)


def cmd_analyse(args: argparse.Namespace) -> int:
    run_dir = args.run if args.run.is_absolute() else PROJECT_ROOT / args.run
    if not (run_dir / "raw.csv").exists():
        raise FileNotFoundError(f"No raw.csv in {run_dir}; run an experiment first")
    out = build(run_dir)
    print(f"Wrote {out} (+ tables/ and charts/)")
    if args.readme:
        update_readme(PROJECT_ROOT / "README.md", readme_section(out))
        print("Updated the Results section in README.md")
    return 0
