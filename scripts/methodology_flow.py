"""Draw docs/methodology-flow.png (Fig. 1 in the report): python scripts/methodology_flow.py"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.patches import FancyBboxPatch, Polygon

OUT = Path(__file__).resolve().parent.parent / "docs" / "methodology-flow.png"
WIDTH, HEIGHT = 1038, 1848          # drawing units; the PNG is twice this size
MID, LEFT, RIGHT = 519, 284, 754    # column centres
GREY = "#f1f1f1"
LINE = 2.0
FONT = 18


def box(ax: Axes, x: float, top: float, w: float, h: float, *lines: str, title: str = "") -> None:
    """Rounded box centred on x; an optional bold title goes above the lines."""
    ax.add_patch(FancyBboxPatch((x - w / 2, top), w, h, boxstyle="round,pad=0,rounding_size=14",
                                facecolor=GREY, edgecolor="black", linewidth=LINE))
    text = ([title] if title else []) + list(lines)
    first = top + h / 2 - 30 * (len(text) - 1) / 2
    for i, line in enumerate(text):
        ax.text(x, first + 30 * i, line, ha="center", va="center", fontsize=FONT,
                fontweight="bold" if title and i == 0 else "normal")


def arrow(ax: Axes, start: tuple[float, float], end: tuple[float, float]) -> None:
    ax.annotate("", xy=end, xytext=start,
                arrowprops={"arrowstyle": "-|>", "color": "black", "linewidth": LINE,
                            "mutation_scale": 16, "shrinkA": 0, "shrinkB": 0})


def draw(ax: Axes) -> None:
    box(ax, MID, 40, 640, 70, "Download Olist e-commerce dataset (Kaggle)")
    arrow(ax, (MID, 110), (MID, 150))
    box(ax, MID, 150, 640, 90, "Clean data and build dataset sizes", "(10k, 25k, 50k and full)")
    arrow(ax, (430, 240), (LEFT, 295))
    arrow(ax, (608, 240), (RIGHT, 295))
    box(ax, LEFT, 295, 416, 106, "Load into MySQL 9.0", "(6 tables)")
    box(ax, RIGHT, 295, 416, 106, "Load into MongoDB 8.0", "(4 collections, items and", "payments embedded)")
    arrow(ax, (LEFT, 401), (430, 456))
    arrow(ax, (RIGHT, 401), (608, 456))
    box(ax, MID, 456, 640, 70, "Fingerprint data before failure")
    arrow(ax, (MID, 526), (MID, 566))
    box(ax, MID, 566, 866, 150, "T1 full dump  |  T2 compressed dump", "T3 base backup + binlog / oplog",
        "T4 single table / collection", title="Back up with least-privilege user")
    arrow(ax, (MID, 716), (MID, 756))
    box(ax, MID, 756, 866, 150, "S1 drop database  |  S2 drop table / collection",
        "S3 delete 10% of orders",
        "S4 save SHA-256 checksum, corrupt backup, drop database", title="Inject failure")
    arrow(ax, (MID, 906), (MID, 946))

    ax.add_patch(Polygon([(MID, 946), (692, 1016), (MID, 1086), (346, 1016)], closed=True,
                         facecolor="white", edgecolor="black", linewidth=LINE))
    ax.text(MID, 1016, "S4 corrupted\nbackup?", ha="center", va="center", fontsize=FONT)
    ax.plot([692, 830], [1016, 1016], color="black", linewidth=LINE)
    arrow(ax, (830, 1016), (830, 1086))
    ax.text(760, 994, "Yes", ha="center", va="center", fontsize=FONT, style="italic")
    box(ax, 830, 1086, 340, 106, "Check SHA-256 checksum,", "record if corruption", "is detected")
    arrow(ax, (830, 1192), (830, 1242))
    arrow(ax, (MID, 1086), (MID, 1242))
    ax.text(490, 1140, "No", ha="center", va="center", fontsize=FONT, style="italic")

    box(ax, MID, 1242, 962, 106, "Restore: full restore, PITR replay or partial restore",
        "(S4: restore is still attempted)")
    arrow(ax, (MID, 1348), (MID, 1388))
    box(ax, MID, 1388, 640, 70, "Fingerprint data after recovery")
    arrow(ax, (MID, 1458), (MID, 1498))
    box(ax, MID, 1498, 640, 96, "Compare before vs after:", "RTO, RPO, completeness, integrity")
    arrow(ax, (MID, 1594), (MID, 1634))
    box(ax, MID, 1634, 866, 160, "S1 to S3: 1 warm-up run + 5 measured runs",
        "S4: 1 run for each backup type (T1, T2) and damage type",
        "Then build result tables and charts", title="Repeat for each dataset size")


def main() -> None:
    plt.rcParams["font.family"] = ["Times New Roman", "DejaVu Serif"]
    fig = plt.figure(figsize=(WIDTH / 100, HEIGHT / 100))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, WIDTH), ylim=(HEIGHT, 0))
    ax.axis("off")
    draw(ax)
    fig.savefig(OUT, dpi=200, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
