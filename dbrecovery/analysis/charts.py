"""Report charts from results/summary.csv (PNG, 200 dpi, white background).

Line charts show a metric against dataset size; bar charts compare techniques at
the reference size (the full dataset when it was run). Error bars are ±1 SD over
the repetitions. MySQL is always blue and MongoDB always orange.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from dbrecovery.analysis.summary import ENGINE_LABEL, SIZE_ORDER, reference_size  # noqa: E402

COLORS = {"mysql": "#257de0", "mongodb": "#f47230"}       # validated categorical slots 1 and 2
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
TECH_LABEL = {"T1": "T1 full", "T2": "T2 gzip", "T3": "T3 PITR", "T4": "T4 partial",
              "T3-base": "T3 base dump", "T3-log": "T3 log backup"}

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": TEXT, "xtick.color": MUTED,
    "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True, "axes.titlesize": 11,
    "axes.titleweight": "bold", "legend.frameon": False, "savefig.dpi": 200, "figure.dpi": 100,
})


def _sel(s: pd.DataFrame, **eq) -> pd.DataFrame:
    for k, v in eq.items():
        s = s[s[k].astype(str) == v]
    return s


def _save(fig, out: Path) -> Path:
    fig.tight_layout()
    fig.savefig(out, facecolor="white")
    plt.close(fig)
    return out


def _engines(s: pd.DataFrame) -> list[str]:
    return [e for e in ("mysql", "mongodb") if e in set(s["engine"])]


def line_vs_size(s: pd.DataFrame, panels: list[tuple[str, dict]], metric: str, ylabel: str,
                 title: str, out: Path) -> Path | None:
    panels = [(t, eq) for t, eq in panels if len(_sel(s, **eq))]
    if not panels:
        return None
    fig, axes = plt.subplots(1, len(panels), figsize=(4.2 * len(panels), 3.6), sharey=False, squeeze=False)
    for ax, (ptitle, eq) in zip(axes[0], panels, strict=True):
        sub = _sel(s, **eq)
        sizes = [z for z in SIZE_ORDER if z in set(sub["size"].astype(str))]
        x = np.arange(len(sizes))
        for engine in _engines(sub):
            e = _sel(sub, engine=engine)
            e = e.set_index(e["size"].astype(str))
            y = [e.loc[z, f"{metric}_mean"] if z in e.index else np.nan for z in sizes]
            sd = [e.loc[z, f"{metric}_sd"] if z in e.index else np.nan for z in sizes]
            ax.errorbar(x, y, yerr=np.nan_to_num(sd), color=COLORS[engine], lw=2, marker="o", ms=5,
                        capsize=3, elinewidth=1, label=ENGINE_LABEL[engine])
        ax.set_xticks(x, sizes)
        ax.set_xlabel("Dataset size (orders)")
        ax.set_title(ptitle, loc="left")
    axes[0][0].set_ylabel(ylabel)
    axes[0][0].legend(loc="upper left")
    fig.suptitle(title, x=0.01, ha="left", fontsize=12, fontweight="bold", color=TEXT)
    return _save(fig, out)


def bars(s: pd.DataFrame, cats: list[tuple[str, dict]], metric: str, ylabel: str, title: str,
         out: Path, *, pct: bool = False) -> Path | None:
    cats = [(c, eq) for c, eq in cats if len(_sel(s, **eq))]
    if not cats:
        return None
    engines = _engines(s)
    width = 0.8 / len(engines)
    fig, ax = plt.subplots(figsize=(max(5.0, 1.3 * len(cats) + 1.5), 3.8))
    x = np.arange(len(cats))
    for i, engine in enumerate(engines):
        means, sds = [], []
        for _, eq in cats:
            hit = _sel(s, engine=engine, **eq)
            col = metric if pct else f"{metric}_mean"
            means.append(hit[col].iloc[0] if len(hit) else np.nan)
            sds.append(0 if pct or not len(hit) else hit[f"{metric}_sd"].fillna(0).iloc[0])
        pos = x - 0.4 + width * (i + 0.5)
        ax.bar(pos, means, width * 0.92, yerr=None if pct else sds, capsize=3, color=COLORS[engine],
               label=ENGINE_LABEL[engine], error_kw={"elinewidth": 1, "ecolor": TEXT})
        for p, m, sd in zip(pos, means, sds, strict=True):
            if not np.isnan(m):
                ax.annotate(f"{m:.0f}%" if pct else f"{m:.3g}", (p, m + (sd or 0)), xytext=(0, 3),
                            textcoords="offset points", ha="center", fontsize=8, color=TEXT)
    ax.set_xticks(x, [c for c, _ in cats])
    ax.set_ylabel(ylabel)
    ax.grid(axis="x", visible=False)
    if pct:
        ax.set_ylim(0, 115)
    else:
        ax.set_ylim(0, ax.get_ylim()[1] * 1.12)
    ax.set_title(title, loc="left", pad=24)
    ax.legend(ncol=2, loc="lower right", bbox_to_anchor=(1, 1.0), borderaxespad=0.2)
    return _save(fig, out)


def make_charts(s: pd.DataFrame, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    ref = reference_size(s)
    made = [
        line_vs_size(s, [("T1 full backup", dict(phase="backup", technique="T1")),
                         ("T2 compressed backup", dict(phase="backup", technique="T2"))],
                     "seconds", "Backup time (s)", "Fig. 2  Backup time vs dataset size",
                     out_dir / "fig2_backup_time_vs_size.png"),
        line_vs_size(s, [("S1 restore from T1", dict(phase="recovery", scenario="S1", technique="T1")),
                         ("S1 restore from T2", dict(phase="recovery", scenario="S1", technique="T2"))],
                     "seconds", "Recovery time, RTO (s)", "Fig. 3  Full-database recovery time vs dataset size",
                     out_dir / "fig3_restore_time_vs_size.png"),
        line_vs_size(s, [("S3 plain full restore", dict(phase="recovery", scenario="S3", technique="T1")),
                         ("S3 point-in-time recovery", dict(phase="recovery", scenario="S3", technique="T3"))],
                     "seconds", "Recovery time (s)", "Fig. 4  PITR vs full restore time by dataset size",
                     out_dir / "fig4_pitr_time_vs_size.png"),
        bars(s, [(TECH_LABEL[t], dict(phase="backup", technique=t, size=ref))
                 for t in ("T1", "T2", "T4", "T3-log")],
             "backup_mb", "Backup size (MB)", f"Fig. 5  Backup size by technique ({ref} dataset)",
             out_dir / "fig5_backup_size.png"),
        bars(s, [(f"{sc} {TECH_LABEL[t]}", dict(phase="recovery", scenario=sc, technique=t, size=ref))
                 for sc, t in (("S1", "T1"), ("S1", "T2"), ("S2", "T4"), ("S3", "T1"), ("S3", "T3"))],
             "seconds", "Recovery time (s)", f"Fig. 6  Recovery time by scenario ({ref} dataset)",
             out_dir / "fig6_recovery_time_by_scenario.png"),
        bars(s, [("Full restore (T1)", dict(phase="recovery", scenario="S3", technique="T1", size=ref)),
                 ("PITR (T3)", dict(phase="recovery", scenario="S3", technique="T3", size=ref))],
             "records_lost", "Records lost (rows)", f"Fig. 7  S3 data loss (RPO in rows, {ref} dataset)",
             out_dir / "fig7_s3_records_lost.png"),
        bars(s, [(TECH_LABEL[t], dict(phase="backup", technique=t, size=ref)) for t in ("T1", "T2", "T4")]
             + [(f"restore {TECH_LABEL[t]}", dict(phase="recovery", scenario="S1", technique=t, size=ref))
                for t in ("T1", "T2")],
             "client_cpu_seconds", "Tool CPU time (s)", f"Fig. 8a  Client (tool) CPU ({ref} dataset)",
             out_dir / "fig8a_client_cpu.png"),
        bars(s, [(TECH_LABEL[t], dict(phase="backup", technique=t, size=ref)) for t in ("T1", "T2", "T4")]
             + [(f"restore {TECH_LABEL[t]}", dict(phase="recovery", scenario="S1", technique=t, size=ref))
                for t in ("T1", "T2")],
             "server_cpu_seconds", "Server CPU time (s)", f"Fig. 8b  Server (mysqld / mongod) CPU ({ref} dataset)",
             out_dir / "fig8b_server_cpu.png"),
        bars(s, [(TECH_LABEL[t], dict(phase="backup", technique=t, size=ref)) for t in ("T1", "T2", "T4")]
             + [(f"restore {TECH_LABEL[t]}", dict(phase="recovery", scenario="S1", technique=t, size=ref))
                for t in ("T1", "T2")],
             "client_peak_rss_mb", "Peak tool memory (MB)", f"Fig. 9  Peak memory of the tools ({ref} dataset)",
             out_dir / "fig9_peak_memory.png"),
        bars(s, [(f"{t} {mode}", dict(phase="recovery", scenario="S4", technique=t, corruption=mode, size=ref))
                 for t in ("T1", "T2") for mode in ("truncate", "bitflip")],
             "tool_error_pct", "Restore tool reported an error (%)",
             f"Fig. 10  S4: did the restore tool notice the corruption? ({ref} dataset)",
             out_dir / "fig10_s4_corruption.png", pct=True),
    ]
    return [p for p in made if p is not None]
