"""Report charts (PNG, 300 dpi, sized for an IEEE column / page width).

Style rules (from the project's dataviz guidance):
  * colour follows the engine everywhere: MySQL blue, MongoDB orange (validated
    colour-blind safe pair); MySQL circles, MongoDB squares as a second cue
  * one y-axis per panel; different units go in separate panels (small multiples)
  * 2 pt lines, thin capped bars, hairline solid grid, text in neutral inks
  * error bars are +/- one standard deviation across the measured runs
Every chart has a matching table in RESULTS.md (exact numbers, colour-free).
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.artist import Artist  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator  # noqa: E402

ENGINES = ("mysql", "mongodb")
LABEL = {"mysql": "MySQL", "mongodb": "MongoDB"}
COLOR = {"mysql": "#257de0", "mongodb": "#f47230"}
MARKER = {"mysql": "o", "mongodb": "s"}
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e3e3e3"
DPI = 300
FULL_WIDTH, COLUMN_WIDTH = 7.0, 3.5      # inches (IEEE two-column page)
CASE_TITLES = {
    "S1-T1": "S1 database dropped: full dump", "S1-T2": "S1 database dropped: gzip dump",
    "S2-T4": "S2 table dropped: that table only", "S2-T1": "S2 table dropped: full dump",
    "S3-T1": "S3 bad delete: full restore", "S3-T3": "S3 bad delete: PITR",
}

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 7, "axes.titlesize": 7.5, "axes.labelsize": 7,
    "xtick.labelsize": 6.5, "ytick.labelsize": 6.5, "legend.fontsize": 7,
    "text.color": TEXT, "axes.labelcolor": TEXT_2, "xtick.color": TEXT_2, "ytick.color": TEXT_2,
    "axes.edgecolor": GRID, "axes.linewidth": 0.6, "axes.grid": True, "axes.axisbelow": True,
    "grid.color": GRID, "grid.linewidth": 0.6, "grid.linestyle": "-",
    "axes.spines.top": False, "axes.spines.right": False, "figure.facecolor": "white",
})


def size_label(orders: float) -> str:
    """10000 -> "10k"."""
    return f"{orders / 1000:.0f}k" if orders >= 1000 else f"{orders:.0f}"


def _engines(df: pd.DataFrame) -> list[str]:
    """Engines present in `df`, MySQL first."""
    return [e for e in ENGINES if e in set(df["engine"])]


def _legend(fig, engines: list[str], bars: bool = False) -> None:
    handles: list[Artist] = [
        Patch(color=COLOR[e], label=LABEL[e]) if bars
        else plt.Line2D([], [], color=COLOR[e], marker=MARKER[e], lw=2, ms=4.5, label=LABEL[e])
        for e in engines
    ]
    fig.legend(handles=handles, loc="upper center", ncol=len(handles), frameon=False, bbox_to_anchor=(0.5, 1.0))


def _bar_positions(n_categories: int, engine_index: int, n_engines: int, bar: float) -> list[float]:
    """x of one engine's bars, so the engines sit side by side around each category tick."""
    return [k + (engine_index - (n_engines - 1) / 2) * bar for k in range(n_categories)]


def _save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    return path


def _size_axis(ax, orders: list[float]) -> None:
    ax.set_xscale("log")
    ax.xaxis.set_major_locator(FixedLocator(orders))
    ax.xaxis.set_minor_locator(NullLocator())
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: size_label(v)))
    ax.set_xlabel("Orders in dataset (log scale)")


def lines_by_size(table: pd.DataFrame, group: str, panels: list[str], y: str, ylabel: str,
                  path: Path, titles: dict[str, str] | None = None) -> Path | None:
    """Small multiples: one panel per technique/case, metric vs dataset size, one line per engine."""
    panels = [p for p in panels if p in set(table.get(group, []))]
    if not panels:
        return None
    ncols = min(3, len(panels))
    nrows = -(-len(panels) // ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(FULL_WIDTH, 2.1 * nrows + 0.3), squeeze=False)
    orders = sorted(set(table["orders"]))
    for ax, panel in zip(axes.flat, panels, strict=False):
        sub = table[table[group] == panel]
        for engine in _engines(sub):
            d = sub[sub["engine"] == engine].sort_values("orders")
            sd = d[f"{y}_sd"].fillna(0) if f"{y}_sd" in d else None
            ax.errorbar(d["orders"], d[f"{y}_mean"], yerr=sd, color=COLOR[engine], marker=MARKER[engine],
                        ms=4.5, lw=2, capsize=2, elinewidth=0.8, label=LABEL[engine])
        ax.set_title((titles or {}).get(panel, panel), color=TEXT)
        ax.set_ylabel(ylabel)
        ax.set_ylim(bottom=0)
        _size_axis(ax, orders)
    for ax in list(axes.flat)[len(panels):]:
        ax.set_visible(False)
    _legend(fig, _engines(table))
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    return _save(fig, path)


def grouped_bars(table: pd.DataFrame, category: str, categories: list[str], value: str, ylabel: str,
                 title: str, path: Path, fmt: str = "{:.1f}", width: float = COLUMN_WIDTH) -> Path | None:
    """One group per category, one bar per engine, value printed on each bar cap."""
    categories = [c for c in categories if c in set(table[category])] if not table.empty else []
    if not categories:
        return None
    engines = _engines(table)
    fig, ax = plt.subplots(figsize=(width, 2.4))
    bar = 0.8 / max(len(engines), 1)
    for i, engine in enumerate(engines):
        sub = table[table["engine"] == engine].set_index(category)
        xs = _bar_positions(len(categories), i, len(engines), bar)
        vals = [float(sub[value].get(c, float("nan"))) for c in categories]
        bars = ax.bar(xs, vals, width=bar * 0.9, color=COLOR[engine], label=LABEL[engine])
        ax.bar_label(bars, labels=["" if pd.isna(v) else fmt.format(v) for v in vals],
                     padding=1.5, fontsize=6, color=TEXT)
    ax.set_xticks(range(len(categories)), categories)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel(ylabel)
    ax.set_title(title, color=TEXT)
    ax.margins(y=0.15)
    _legend(fig, engines, bars=True)
    fig.tight_layout(rect=(0, 0, 1, 0.88))
    return _save(fig, path)


def resource_panels(table: pd.DataFrame, steps: list[str], path: Path) -> Path | None:
    """Client CPU, server CPU and peak memory side by side (separate units -> separate panels)."""
    steps = [s for s in steps if not table.empty and s in set(table["step"])]
    if not steps:
        return None
    metrics = (("client_cpu_s", "Client CPU (s)"), ("server_cpu_s", "Server CPU (s)"),
               ("peak_rss_mb", "Client peak memory (MB)"))
    engines = _engines(table)
    fig, axes = plt.subplots(1, 3, figsize=(FULL_WIDTH, 2.4))
    bar = 0.8 / max(len(engines), 1)
    for ax, (col, label) in zip(axes, metrics, strict=True):
        for i, engine in enumerate(engines):
            sub = table[table["engine"] == engine].set_index("step")
            xs = _bar_positions(len(steps), i, len(engines), bar)
            ax.bar(xs, [float(sub[col].get(s, float("nan"))) for s in steps], width=bar * 0.9,
                   color=COLOR[engine], label=LABEL[engine])
        ax.set_xticks(range(len(steps)), steps, rotation=30, ha="right")
        ax.grid(axis="x", visible=False)
        ax.set_title(label, color=TEXT)
    _legend(fig, engines, bars=True)
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    return _save(fig, path)
