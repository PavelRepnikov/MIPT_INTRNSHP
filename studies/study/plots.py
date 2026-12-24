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
    if path.suffix == ".pdf":
        fig.savefig(path, metadata={"CreationDate": None}, bbox_inches="tight", pad_inches=0.15)
        return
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


def outcomes(contrasts, curves, folder, demo):
    """Mean validation curves and per-repetition test differences, with ties visible."""
    from math import ceil
    from statistics import mean

    from . import design

    heading = (
        "Rehearsal with archived replies   /   Software check only"
        if demo
        else ("Autonomous program search   /   Exploratory study")
    )
    palette = dict(zip(design.METHODS, [MUTED, "#307BC6", TEAL, WARM, "#874890"], strict=True))
    labels = ["Unrestricted", "Phase", "Clearance", "Random", "Fresh samples"]
    points = sorted({r["checkpoint"] for r in curves})
    fig = Figure(figsize=(12, 8.7))
    fig.text(0.01, 0.976, heading, fontsize=15, weight="bold", color=INK)
    fig.text(
        0.01,
        0.934,
        "Best validation success through each checkpoint. Dots mark means across searches. Identical curves overlap.",
        color=MUTED,
    )
    axes = fig.subplots(3, 3, squeeze=False)
    fig.subplots_adjust(left=0.07, right=0.98, bottom=0.15, top=0.86, wspace=0.28, hspace=0.38)
    dimensions = [
        ("assigned", "Charged search episodes"),
        ("executed", "Recorded search episodes"),
        ("tokens", "Known attributed tokens (thousands)"),
    ]
    for col, task in enumerate(design.TASKS):
        for row, (field, caption) in enumerate(dimensions):
            ax = axes[row, col]
            _plot_area(ax)
            if row == 0:
                ax.set_title(task, color=INK, pad=11, weight="bold")
            if col == 0:
                ax.set_ylabel("Best success", color=MUTED)
            ax.set_xlabel(caption, color=MUTED)
            top = right = 0
            for index, (method, color) in enumerate(palette.items()):
                batch = [r for r in curves if r["task"] == task and r["method"] == method]
                coords = [[r for r in batch if r["checkpoint"] == p] for p in points]
                x = [0] + [
                    mean(r[field] for r in g) / (1000 if field == "tokens" else 1) for g in coords
                ]
                y = [0] + [mean(r["best"] for r in g) for g in coords]
                ax.plot(
                    x, y, marker="osD^v"[index], ms=5, color=color, lw=1.75, label=labels[index]
                )
                right = max(right, max(x))
                top = max(top, max(y))
            if not right:
                ax.set(xlim=(-0.05, 1), xticks=[0])
            high = min(1, max(0.05, ceil(top * 21) / 20))
            ax.set(ylim=(-0.035 * high, 1.04 * high), yticks=[0, high / 2, high])
            ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=1))
    fig.legend(
        *axes[0, 0].get_legend_handles_labels(),
        loc="lower center",
        frameon=False,
        ncol=5,
        bbox_to_anchor=(0.5, 0.043),
    )
    fig.text(
        0.01,
        0.015,
        "Checkpoints are fixed by charged proposals. Actual episodes and token costs can differ. The origin is zero by convention.",
        fontsize=10,
        color=MUTED,
    )
    _save(fig, folder / "curves.svg")

    paired = Figure(figsize=(14.5, 6.4))
    paired.text(0.01, 0.95, heading, fontsize=15, weight="bold", color=INK)
    paired.text(
        0.01,
        0.892,
        "Test differences in percentage points. Circles show paired repetitions. Diamonds give the mean. The ManiSkill mean weights peg and kits equally.",
        color=MUTED,
    )
    axes = paired.subplots(2, 4, squeeze=False)
    paired.subplots_adjust(left=0.098, right=0.98, top=0.795, bottom=0.19, wspace=0.19, hspace=0.42)
    comparisons = [
        ("clearance_minus_phase", "Clearance\nminus phase"),
        ("phase_minus_fresh", "Phase minus\nfresh samples"),
    ]
    for col, task in enumerate(("ManiSkill", *design.TASKS)):
        for row, (contrast, caption) in enumerate(comparisons):
            ax = axes[row, col]
            _plot_area(ax)
            stats = contrasts[task][contrast]["test"]
            dx = stats["blocks_pp"]
            avg = stats["effect_pp"]
            if row == 0:
                ax.set_title(task if col else "ManiSkill mean", color=INK, pad=12, weight="bold")
            if col == 0:
                ax.set_facecolor("#F1F7F6")
            if col == 0:
                ax.set_ylabel(caption, rotation=0, ha="right", va="center", color=INK)
            ax.axvline(0, color=MUTED, lw=1.2, ls="--")
            ax.scatter(
                dx, range(len(dx)), color=TEAL, s=6 if len(dx) > 20 else 19, zorder=3, linewidths=0
            )
            ax.plot(
                stats["paired_95_pp"],
                [-2, -2],
                color=WARM,
                lw=2,
                ls=":" if stats["constant"] else "-",
                zorder=3,
            )
            ax.scatter([avg], [-2], marker="D", s=42, color=WARM, zorder=4)
            ax.set(
                xlim=(-105, 105),
                xticks=[-100, -50, 0, 50, 100],
                yticks=[],
                ylim=(-4, len(dx) + 0.4),
            )
            ax.set_xlabel(f"Mean {avg:+.2f} points     ·     n = {len(dx)}", color=INK)
    paired.text(
        0.01,
        0.03,
        "Orange bars show nominal 95% paired intervals. A dotted bar spans the full range when all differences are identical. These intervals can miss rare outcomes.",
        color=MUTED,
        fontsize=10,
    )
    _save(paired, folder / "paired.svg")
