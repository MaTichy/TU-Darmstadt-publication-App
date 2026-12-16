"""Annual comparison counts for fictional publications.

Rebuild from the repository root in an isolated Python 3.11 environment:

    python -m pip install .
    python -m pip install matplotlib==3.11.2 seaborn==0.13.2 pandas==2.3.3
    python -m figures.plot
"""

from contextlib import closing
from io import StringIO
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from pub_analyzer import catalogue
from pub_analyzer.web import demo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/annual-comparison.svg"
FIGURE_TITLE = "Annual comparison counts for fictional publications"
INK, MUTED = "#182d41", "#44596a"
BLUE, RUST = "#135d86", "#af481c"


def style():
    """Consistent print scales and deterministic SVG identifiers."""
    sns.set_theme(
        context="paper",
        style="ticks",
        font="DejaVu Sans",
        rc={
            "text.color": INK,
            "axes.labelcolor": INK,
            "axes.edgecolor": "#92a2ad",
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "axes.linewidth": 0.75,
            "axes.spines.right": False,
            "axes.spines.top": False,
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
            "axes.labelsize": 11,
            "axes.titlesize": 12,
            "axes.titleweight": "bold",
            "legend.fontsize": 10,
            "grid.color": "#dce4e9",
            "grid.linewidth": 0.65,
            "axes.axisbelow": True,
            "legend.frameon": False,
            "svg.fonttype": "path",
            "svg.hashsalt": "app-results",
            "savefig.facecolor": "white",
        },
    )


def heading(fig, note):
    fig.text(0.04, 0.94, FIGURE_TITLE, va="top", family="STIXGeneral", weight="bold", fontsize=18)
    fig.text(0.04, 0.94 - 0.35 / fig.get_figheight(), note, va="top", fontsize=10, color=MUTED)


def demo_counts():
    # A matched pair occupies a single review_queue row, even with multiple authors.
    with closing(catalogue.connect(":memory:")) as db:
        comparison = demo(db)
        rows = pd.read_sql_query(
            """
            SELECT COALESCE(l.year, r.year) AS year, f.outcome, COUNT(*) AS findings
            FROM review_queue AS f
            LEFT JOIN publication AS l ON l.id = f.local_paper
            LEFT JOIN publication AS r ON r.id = f.remote_paper
            WHERE f.comparison_id = ?
            GROUP BY COALESCE(l.year, r.year), f.outcome
            """,
            db,
            params=(comparison,),
        )
    outcomes = ["matched", "review", "local", "remote"]
    if rows.year.isna().any() or set(rows.outcome) != set(outcomes):
        raise ValueError("Unexpected year or outcome in the fictional demo")
    return (
        rows.pivot(index="outcome", columns="year", values="findings")
        .loc[outcomes]
        .fillna(0)
        .astype(int)
    )


def plot():
    counts = demo_counts()
    total = int(counts.to_numpy().sum())
    fig, ax = plt.subplots(figsize=(9.5, 4.65))
    fig.subplots_adjust(left=0.202, right=0.955, top=0.736, bottom=0.175)
    heading(
        fig, f"SQLite demo   ·   {total} findings   ·   Each matched or review pair counts once"
    )
    sns.heatmap(
        counts,
        ax=ax,
        annot=True,
        fmt="d",
        linewidths=2,
        linecolor="white",
        cbar=False,
        cmap=sns.blend_palette(["#f1f5f7", "#adcede", BLUE], as_cmap=True),
        vmin=0,
        annot_kws={"fontsize": 13, "weight": "bold"},
        yticklabels=["DOI match", "Needs review", "Local only", "Source only"],
    )
    for label in ax.texts:
        label.set_color("white" if int(label.get_text()) == counts.to_numpy().max() else INK)
    ax.set(xlabel="Publication year", ylabel="")
    ax.tick_params(axis="both", length=0, pad=8, rotation=0, labelsize=11)
    return fig


def main():
    style()
    fig = plot()
    svg = StringIO()
    fig.savefig(
        svg,
        format="svg",
        metadata={"Date": None, "Title": FIGURE_TITLE, "Creator": "Matplotlib and Seaborn"},
    )
    plt.close(fig)
    # Matplotlib leaves spaces after SVG path segments. Keep the output diff-friendly.
    OUT.write_text(
        "".join(line.rstrip() + "\n" for line in svg.getvalue().splitlines()),
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
