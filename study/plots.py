"""Reproducible vector figures from the planning and study tables."""

from matplotlib import rc_context
from matplotlib.figure import Figure
from matplotlib.ticker import PercentFormatter

INK = "#143049"
MUTED = "#496176"
TEAL = "#006D68"
WARM = "#B4461F"
LIGHT = "#D9E5EB"


def _save(fig, path):
    with rc_context({"svg.hashsalt": "mipt-autonomous-v1", "svg.fonttype": "none"}):
        fig.savefig(
            path, metadata={"Date": None}, format="svg", bbox_inches="tight", pad_inches=0.15
        )
    path.write_text("".join(line.rstrip() + "\n" for line in path.read_text().splitlines()))


def _plot_area(ax):
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=MUTED, pad=6)
    ax.grid(axis="x", color=LIGHT, lw=0.75)
    ax.set_axisbelow(True)


def planning(rows, path):
    names = {
        "variable": "Variable outcomes",
        "rare_peg": "Rare peg gains",
        "moderate": "Moderate changes",
        "frequent": "Frequent changes",
    }
    fig = Figure(figsize=(10.4, 3.95))
    fig.text(
        0.012,
        0.94,
        "How often would we detect a five-point gain?",
        color=INK,
        fontsize=18,
        weight="bold",
    )
    fig.text(
        0.012,
        0.86,
        "Simulated studies with the same true average gain on the two main tasks",
        color=MUTED,
        fontsize=11,
    )
    ax = fig.add_axes((0.23, 0.21, 0.72, 0.54))
    _plot_area(ax)
    selected = {
        (r["case"], int(r["repetitions"])): float(r["detect_positive"])
        for r in rows
        if float(r["target_pp"]) == 5
    }
    ax.set(xlim=(-0.06, 1.07), ylim=(-0.5, 3.6))
    ax.set_yticks(range(4), list(names.values()), color=INK)
    ax.set_xticks([i / 5 for i in range(6)])
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    ax.axvline(0.8, color=WARM, lw=1.3, ls="--")
    ax.text(0.8, 3.77, "80% target", color=WARM, ha="center", fontsize=10)
    for y, case in enumerate(names):
        a, b = selected[case, 9], selected[case, 30]
        ax.plot([a, b], [y, y], color="#A0BBC6", lw=3)
        ax.plot(a, y, marker="o", mfc="white", mec=MUTED, mew=1.6, ms=9)
        ax.plot(b, y, marker="o", color=TEAL, ms=9)
        ax.annotate(
            f"{a:.1%}",
            (a, y),
            xytext=(-9, 0),
            textcoords="offset points",
            va="center",
            ha="right",
            color=MUTED,
            fontsize=10,
            bbox={"fc": "white", "ec": "none", "pad": 0.9},
        )
        ax.annotate(
            f"{b:.1%}",
            (b, y),
            xytext=(9, 0),
            textcoords="offset points",
            va="center",
            color=TEAL,
            fontsize=10,
            weight="bold",
            bbox={"fc": "white", "ec": "none", "pad": 0.9},
        )
    fig.text(
        0.012,
        0.032,
        "Open circles show 9 repetitions. Filled circles show 30. Each point uses 20,000 simulated studies.",
        color=MUTED,
        fontsize=10,
    )
    _save(fig, path)
