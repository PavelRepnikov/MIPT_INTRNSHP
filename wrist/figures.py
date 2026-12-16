"""Vector figures for the peg pilot. Only use the printed table inputs."""

from statistics import mean

import matplotlib as mpl
import numpy as np
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch
from matplotlib.ticker import MaxNLocator

ARMS = {
    "phase": ("B  Phase", "#7742a4", "^", "--"),
    "wrist": ("W  Wrist", "#006952", "o", "-"),
    "fresh": ("E  Fresh", "#a44616", "s", ":"),
}
WIDTH, INK, SLATE, LINE = 6.72, "#132e35", "#425d63", "#d0dcd9"
STYLE = {
    "font.family": "DejaVu Sans",
    "font.size": 7.5,
    "axes.labelsize": 7.2,
    "text.color": INK,
    "axes.labelcolor": SLATE,
    "pdf.fonttype": 42,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.spines.left": False,
    "axes.edgecolor": LINE,
    "axes.axisbelow": True,
}


def pipeline():
    fig = Figure(figsize=(WIDTH, 1.52))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.axis("off")
    ax.set(xlim=(0, 1), ylim=(0, 1))

    def box(x, y, w, h, label, caption=None, c=INK, face="#f0f3f1"):
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle="round,pad=0.002,rounding_size=0.016",
                mutation_aspect=3,
                facecolor=face,
                edgecolor="none",
            )
        )
        mid = y + h / 2
        ax.text(
            x + w / 2,
            mid + (0.092 if caption else 0),
            label,
            ha="center",
            va="center",
            weight="bold",
            color=c,
            fontsize=7.6,
        )
        if caption:
            ax.text(
                x + w / 2,
                mid - 0.073,
                caption,
                ha="center",
                va="center",
                fontsize=7.1,
                color=SLATE,
                linespacing=1.35,
            )

    def arrow(a, b):
        ax.annotate(
            "",
            xy=b,
            xytext=a,
            arrowprops={
                "arrowstyle": "-|>",
                "lw": 0.9,
                "color": SLATE,
                "shrinkA": 0,
                "shrinkB": 0,
                "mutation_scale": 7.5,
            },
        )

    for x, label in (
        (0.096, "Initialize"),
        (0.401, "Seven more slots per arm"),
        (0.714, "Validate per arm"),
        (0.925, "Assess"),
    ):
        ax.text(x, 0.921, label, ha="center", va="center", fontsize=7.5, weight="bold", color=SLATE)
    box(0.003, 0.277, 0.187, 0.435, "3 shared replies", "DeepSeek writes\nrobot programs")
    box(0.612, 0.277, 0.198, 0.435, "2 leaders", "Slots 5 and 10\n20 starts each")
    box(0.851, 0.277, 0.146, 0.435, "1 program", "45 unseen\nstarts")
    for name, y, text, face in (
        ("phase", 0.755, "B   Phase edits", "#f1eafa"),
        ("wrist", 0.495, "W   Phase edits + wrist ΔY, ΔZ", "#dff3ea"),
        ("fresh", 0.235, "E   Independent draws", "#faede4"),
    ):
        box(0.246, y - 0.097, 0.31, 0.194, text, c=ARMS[name][1], face=face)
        arrow((0.192, 0.495), (0.241, y))
        arrow((0.561, y), (0.607, 0.495 + 0.52 * (y - 0.495)))
    arrow((0.814, 0.495), (0.847, 0.495))
    ax.text(
        0.5,
        0.041,
        "40 matched repetitions   •   8 search layouts per proposal   •   Commit all choices before assessment",
        ha="center",
        va="center",
        color=SLATE,
        fontsize=7.35,
    )
    return fig


def grid(ax, title):
    ax.tick_params(length=0, pad=3, labelsize=7, labelcolor=SLATE)
    ax.grid(axis="y", color=LINE, lw=0.6)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=4, integer=True))
    ax.set_title(title, fontsize=8.2, loc="left", weight="bold", pad=6)


def legend(fig):
    artists = [
        Line2D(
            [],
            [],
            label=label,
            color=color,
            marker=marker,
            ms=4.2,
            lw=1.4,
            ls=ls,
            markerfacecolor="white",
            markeredgewidth=0.9,
        )
        for label, color, marker, ls in ARMS.values()
    ]
    fig.legend(
        handles=artists,
        loc="lower center",
        bbox_to_anchor=(0.5, -0.001),
        frameon=False,
        fontsize=7.5,
        ncols=3,
        handlelength=2.2,
        columnspacing=2.6,
    )


def curves(checkpoints):
    """Mean of the best score per repetition, including zeros and repeated leaders."""
    result = {}
    for key in ARMS:
        scores = {}
        for r in checkpoints:
            if r["arm"] != key:
                continue
            rep, n = int(r["rep"]), int(r["charged"])
            if (rep, n) in scores:
                raise ValueError("Repeated checkpoint")
            scores[rep, n] = int(r["validation_wins"]) * 5
        if set(scores) != {(i, n) for i in range(1, 41) for n in (40, 80)}:
            raise ValueError("Expected 40 complete runs at 40 and 80 charged assignments")
        result[key] = [
            0,
            mean(scores[i, 40] for i in range(1, 41)),
            mean(max(scores[i, 40], scores[i, 80]) for i in range(1, 41)),
        ]
    return result


def line(ax, key, x, y):
    _, color, marker, style = ARMS[key]
    ax.plot(
        x,
        y,
        color=color,
        lw=1.35,
        ls=style,
        marker=marker,
        ms=4.2,
        markerfacecolor="white",
        markeredgewidth=0.9,
        clip_on=False,
    )


def discovery(checkpoints, runs):
    fig = Figure(figsize=(WIDTH, 2.1))
    left = fig.add_axes((0.052, 0.32, 0.305, 0.522))
    right = fig.add_axes((0.453, 0.32, 0.54, 0.522))
    legend(fig)
    grid(left, "A    Best validation success (%)")
    grid(right, "B    Assessment wins gained or lost (W − B)")
    rates = curves(checkpoints)
    for k in ARMS:
        line(left, k, [0, 40, 80], rates[k])
    ceiling = max(1, max(v[-1] for v in rates.values()) * 1.16)
    # A zero baseline is an observed outcome. Leave room for complete marker symbols.
    left.set(xticks=[0, 40, 80], xlim=(-3, 83), ylim=(-0.065 * ceiling, ceiling))
    left.spines["bottom"].set_visible(False)
    if ceiling <= 1.1:
        left.set_yticks([0, 0.5, 1], labels=["0", "0.5", "1"])
    left.set_xlabel("Search assignments", labelpad=3)
    scores = {(r["arm"], int(r["rep"])): int(r["wins"]) for r in runs}
    deltas = [scores["wrist", i] - scores["phase", i] for i in range(1, 41)]
    x = np.arange(1, 41)
    below = min(-5, min(deltas) - 3)
    above = max(5, max(deltas) + 3)
    right.axhline(0, color=SLATE, lw=0.65)
    right.bar(x, deltas, color=[ARMS["wrist" if d > 0 else "phase"][1] for d in deltas], width=0.76)
    ties = x[np.asarray(deltas) == 0]
    right.scatter(ties, np.zeros_like(ties), s=4, marker="o", color=SLATE, zorder=3)
    right.set(xticks=[1, 10, 20, 30, 40], xlim=(0, 41), ylim=(below, above))
    right.yaxis.set_major_locator(MaxNLocator(nbins=5, steps=[1, 2, 5, 10], integer=True))
    if len(ties) >= 37:
        for i, d in enumerate(deltas, 1):
            if d:
                right.annotate(
                    f"{i} ({d:+d})".replace("-", "−"),
                    xy=(i, d),
                    xytext=(0, 3 if d > 0 else -2),
                    textcoords="offset points",
                    va="bottom" if d > 0 else "top",
                    ha="center",
                    color=ARMS["wrist" if d > 0 else "phase"][1],
                    fontsize=6.9,
                )
    right.set_xlabel("Matched repetition", labelpad=3)
    return fig


def evidence(readings, archive):
    """Display the common calibration subset and count search-level tracker effects."""
    fig = Figure(figsize=(WIDTH, 2.12))
    left = fig.add_axes((0.061, 0.31, 0.38, 0.525))
    right = fig.add_axes((0.555, 0.31, 0.431, 0.525))
    grid(left, "A    Tip errors within tolerance (%)")
    grid(right, "B    Searches reaching each step")
    usable = [r for r in readings if r["anchor_shown"] == "True" and r["constant_mm"] != ""]
    if usable:
        for tag, label, color, ls in (
            ("wrist_mm", "Wrist", "#006952", "-"),
            ("rigid_mm", "Rigid", SLATE, "--"),
            ("constant_mm", "Constant", "#906619", ":"),
        ):
            values = np.sort([float(r[tag]) for r in usable])
            left.step(
                [0, *values, max(12, values[-1])],
                [0, *np.arange(1, len(values) + 1) * 100 / len(values), 100],
                where="post",
                color=color,
                lw=1.25,
                ls=ls,
                label=label,
            )
        left.legend(
            loc="upper center",
            bbox_to_anchor=(0.50, -0.36),
            ncols=3,
            fontsize=6.9,
            frameon=False,
            handlelength=1.5,
            columnspacing=1.3,
            handletextpad=0.45,
        )
    else:
        left.text(0.5, 0.5, "No comparable readings", ha="center", transform=left.transAxes)
    left.set(xticks=[0, 3, 6, 9, 12], xlim=(0, 12), yticks=[0, 25, 50, 75, 100], ylim=(0, 104))
    left.set_xlabel("Tolerance in the opening plane (mm)", labelpad=3)
    groups = ["archive_direct", "archive_motion", "archive_useful", "selected_useful"]
    for i, k in enumerate(ARMS):
        v = [archive[k]["counts"][tag] for tag in groups]
        x = np.arange(4) + (i - 1) * 0.242
        label, color, _, _ = ARMS[k]
        right.bar(x, v, width=0.203, color=color, alpha=0.88, label=label)
        for a, b in zip(x, v, strict=True):
            right.text(a, b + 0.55, str(b), ha="center", va="bottom", fontsize=6.9, color=color)
    right.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.36),
        ncols=3,
        fontsize=6.9,
        frameon=False,
        handlelength=1,
        columnspacing=1.3,
        handletextpad=0.45,
    )
    right.set(
        ylim=(0, 46),
        yticks=[0, 10, 20, 30, 40],
        xticks=np.arange(4),
        xticklabels=["Call", "Motion", "Gain", "Selected"],
    )
    return fig


def budgets(summary):
    fig = Figure(figsize=(WIDTH, 2.13))
    legend(fig)
    left = fig.add_axes((0.062, 0.314, 0.375, 0.52))
    right = fig.add_axes((0.566, 0.314, 0.414, 0.52))
    grid(left, "A    Diagnostic success (%)")
    grid(right, "B    Chosen program wins ≥5 times (%)")
    for k in ARMS:
        points = summary[k]["budgets"]
        x = [r["proposals"] for r in points]
        line(left, k, x, [r["rate"] for r in points])
        line(right, k, x, [100 * r["chosen_five"] for r in points])
    for ax in (left, right):
        ax.set_ylim(0, max(ax.get_ylim()[1] * 1.09, 1))
        ax.set(xticks=[10, 20, 40, 80], xlim=(7, 83))
        ax.set_xlabel("Proposal slots across searches", labelpad=3)
    return fig


def save(folder, jobs):
    with mpl.rc_context(STYLE):
        for name, (make, inputs) in jobs.items():
            figure = make(*inputs)
            figure.savefig(
                folder / (name + ".pdf"), metadata={"CreationDate": None, "ModDate": None}
            )
