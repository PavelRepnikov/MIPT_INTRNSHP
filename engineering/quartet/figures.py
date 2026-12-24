"""Vector figures for the replication. Draw directly from the released tables."""

from math import ceil

import numpy as np
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch
from matplotlib.ticker import MaxNLocator

from wrist.figures import INK, LINE, SLATE, WIDTH

TEAL = "#006952"
RUST = "#a14418"
LIGHT = "#e4f0eb"
WARM = "#f6e8df"
GREY = "#536c7d"


def example(records, assignments):
    """Show the actual founder evidence and both continuation scores for one group."""
    if len(records) != 4 or len(assignments) != 6:
        raise ValueError("Illustrate a group with two W decisions")
    rule = "".join(r["branch"] for r in records)
    if rule not in assignments or sum(r["deployed"] for r in records) != 1:
        raise ValueError("Illustrate a unique winner and its matched assignments")
    fig = Figure(figsize=(WIDTH, 1.56))
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 480), ylim=(0, 111))
    ax.axis("off")

    def label(x, y, s, c=INK, size=7, **kw):
        ax.text(x, y, s, ha="center", va="center", color=c, fontsize=size, **kw)

    def box(x, y, w, h, bg):
        ax.add_patch(
            FancyBboxPatch(
                (x - w / 2, y - h / 2),
                w,
                h,
                boxstyle="round,pad=0,rounding_size=2",
                facecolor=bg,
                edgecolor="none",
            )
        )

    def letter(x, y, arm):
        box(x, y, 14, 13, LIGHT if arm == "W" else WARM)
        label(x, y, arm, TEAL if arm == "W" else RUST, 7, weight="bold")

    def arrow(x, y, z):
        ax.annotate(
            "",
            xy=(z, y),
            xytext=(x, y),
            arrowprops={
                "arrowstyle": "-|>",
                "color": GREY,
                "linewidth": 0.7,
                "shrinkA": 0,
                "shrinkB": 0,
            },
        )

    for x, title, sub in (
        (53, "1. Observe founders", "Arrivals in 8 starts"),
        (161, "2. Run both", "Validation wins in 20"),
        (284, "3. Keep the quota", "All six assignments"),
        (416, "4. Select once", "Validation → test wins"),
    ):
        label(x, 104, title, size=7.6, weight="bold")
        label(x, 91, sub, SLATE)
    for x in (108, 214, 349):
        ax.plot([x, x], [10, 107], color=LINE, lw=0.6)
    for i, record in enumerate(records):
        y = 76 - 17 * i
        label(8, y, record["rep"], SLATE, weight="bold")
        for j, k in enumerate(record["counts"]):
            reached = bool(k) and int(k) >= 2
            box(25 + 16 * j, y, 14, 13, LIGHT if reached else "#eef1f1")
            label(
                25 + 16 * j,
                y,
                k or "–",
                TEAL if reached else SLATE,
                weight="bold" if reached else "normal",
            )
        arrow(70, y, 81)
        letter(94, y, record["branch"])
        for x, key in ((127, "W"), (177, "E")):
            letter(x, y, key)
            label(x + 16, y, record[key], size=7.6, weight="bold")
        if record["deployed"]:
            box(415, y, 116, 16, LIGHT)
        label(366, y, record["rep"], SLATE, weight="bold")
        letter(387, y, record["branch"])
        label(415, y, record[record["branch"]], size=7.6, weight="bold")
        arrow(426, y, 442)
        label(457, y, record["wins"], size=7.6, weight="bold")
    for j, bits in enumerate(assignments):
        x, y = 227 + 67 * (j // 3), 71 - 21 * (j % 3)
        if bits == rule:
            box(x + 21.75, y, 61, 17, TEAL)
        for k, b in enumerate(bits):
            letter(x + 14.5 * k, y, b)
    winner = next(r["rep"] for r in records if r["deployed"])
    for x, s in (
        (53, "Any one count ≥ 2"),
        (161, "W edits · E draws"),
        (285, "The rule picks " + rule),
        (417, f"Deploy set {winner}"),
    ):
        label(x, 7, s, SLATE, 6.8)
    return fig


def effects(groups, contrasts):
    fig = Figure(figsize=(WIDTH, 2.77))
    fig.subplots_adjust(left=0.085, right=0.985, bottom=0.15, top=0.88, wspace=0.16)
    n = len(groups)
    y = np.arange(n, 0, -1)
    bound = 1.5
    for name in ("primary", "secondary"):
        x = contrasts[name]
        bound = max(bound, max(map(abs, x["group_pp"])), max(map(abs, x["student_95_pp"] or [0])))
    bound = max(2, ceil(1.02 * bound))
    for index, (name, title) in enumerate(
        (
            ("primary", "A   Rule minus matched assignments"),
            ("secondary", "B   Rule minus always fresh"),
        )
    ):
        ax = fig.add_subplot(1, 2, index + 1)
        ax.set_title(title, loc="left", weight="bold", fontsize=8.2, pad=7)
        ax.set_xlim(-bound * 1.04, bound * 1.04)
        ax.set_ylim(-0.86, n + 0.7)
        ax.set_xticks(np.linspace(-bound, bound, 5))
        ax.tick_params(length=0, pad=3, labelsize=7, labelcolor=SLATE)
        ax.set_xlabel("Difference in percentage points", labelpad=3)
        if index == 0:
            labs = [f"{int(g['group']):02}    {int(g['edits'])}" for g in groups]
            ax.set_yticks([*y, -0.18], [*labs, "Mean"])
            ax.text(
                -0.016,
                1.011,
                "ID    W",
                transform=ax.transAxes,
                ha="right",
                color=SLATE,
                fontsize=6.4,
            )
        else:
            ax.set_yticks([])
        for yi in y[1::2]:
            ax.axhspan(yi - 0.48, yi + 0.48, color="#f2f5f4", linewidth=0, zorder=-2)
        ax.axvspan(
            -bound * 1.04, bound * 1.04, ymin=0, ymax=1.25 / (n + 1.56), color=LIGHT, linewidth=0
        )
        ax.axvline(0, color=SLATE, lw=0.7)
        ax.axvline(1, color=GREY, lw=0.8, ls=(0, (2, 2)))
        result = contrasts[name]
        for yi, x in zip(y, result["group_pp"], strict=True):
            c = TEAL if x > 0 else RUST if x < 0 else GREY
            ax.plot([0, x], [yi, yi], lw=1.25, color=c)
            ax.plot(x, yi, marker="o" if x else "s", color=c, markersize=3.9 if x else 3.1)
            if x:
                left = (x > 0) == (abs(x) > 0.69 * bound)
                ax.annotate(
                    f"{x:+.2f}".replace("-", "−"),
                    (x, yi),
                    xytext=(-5 if left else 5, 0),
                    textcoords="offset points",
                    va="center",
                    ha="right" if left else "left",
                    fontsize=6.7,
                    color=c,
                    bbox={
                        "facecolor": "#f2f5f4" if yi % 2 else "white",
                        "pad": 0.35,
                        "edgecolor": "none",
                    },
                )
        interval = result["student_95_pp"]
        if interval:
            ax.plot(interval, [-0.18, -0.18], "|-", lw=1.25, color=INK, markersize=5)
        ax.plot(result["effect_pp"], -0.18, "D", markersize=4.5, color=INK)
    return fig


def discovery(curves, methods):
    fig = Figure(figsize=(WIDTH, 2.03))
    fig.subplots_adjust(left=0.075, right=0.975, bottom=0.22, top=0.78, wspace=0.56)
    a = fig.add_subplot(1, 2, 1)
    b = fig.add_subplot(1, 2, 2)
    a.set_title("A   Best search success (%)", loc="left", weight="bold", fontsize=8.2, pad=13)
    for side, color, marker, style, label in (
        ("wrist", TEAL, "o", "-", "W  Edit"),
        ("fresh", RUST, "s", "--", "E  Fresh"),
    ):
        series = [r for r in curves if r["arm"] == side]
        x = [r["charged_per_search"] for r in series]
        values = [r["best_percent"] for r in series]
        a.plot(
            x,
            values,
            marker=marker,
            lw=1.45,
            ls=style,
            ms=3.5,
            mfc="white" if side == "fresh" else color,
            mew=1,
            color=color,
            label=label,
        )
    a.axvspan(0, 24, color="#eaf0ed", lw=0)
    a.set_xlim(0, 82)
    a.set_xticks([0, 8, 24, 40, 56, 72, 80])
    a.set_ylim(0, max(1, a.get_ylim()[1] * 1.23))
    a.yaxis.set_major_locator(MaxNLocator(nbins=4, min_n_ticks=3, steps=(1, 2, 5, 10)))
    a.legend(
        loc="upper left",
        ncol=2,
        frameon=True,
        edgecolor="none",
        facecolor="white",
        framealpha=1,
        borderaxespad=0.1,
        borderpad=0.28,
        fontsize=6.8,
        columnspacing=1.2,
    )
    a.set_xlabel("Charged search positions per branch", labelpad=4)
    a.grid(axis="y", lw=0.5, color=LINE)
    b.set_title("B   Assessment success (%)", loc="left", weight="bold", fontsize=8.2, pad=13)
    keys = ("rule", "matched", "fresh", "wrist")
    b.set_yticks([3, 2, 1, 0], ["Founder rule", "Same count", "Always fresh", "Always edit"])
    b.set_ylim(-0.55, 4)
    b.set_xlabel("Mean across groups and layouts", labelpad=4)
    b.grid(axis="x", lw=0.5, color=LINE)
    handles = []
    for y, name in enumerate(reversed(keys)):
        result = methods[name]
        values = [result[k] for k in ("single_percent", "rate_percent", "hindsight_percent")]
        b.plot([min(values), max(values)], [y, y], color=LINE, lw=2, zorder=1)
        for j, (label, marker, color) in enumerate(
            (("Single", "s", GREY), ("Selected", "o", TEAL), ("Hindsight", "|", RUST))
        ):
            b.plot(
                values[j],
                y,
                marker=marker,
                color=color,
                ms=(6.3, 3.8, 8)[j],
                mfc="white" if not j else color,
                mew=(0.9, 1, 1.2)[j],
                zorder=2 + j,
            )
            if not y:
                handles.append(
                    Line2D(
                        [],
                        [],
                        marker=marker,
                        ms=5,
                        lw=0,
                        mew=1,
                        label=label,
                        color=color,
                        mfc="white" if not j else color,
                    )
                )
    b.legend(
        handles=handles,
        ncol=3,
        loc="upper left",
        frameon=True,
        edgecolor="none",
        facecolor="white",
        framealpha=1,
        borderaxespad=0.1,
        borderpad=0.28,
        columnspacing=0.7,
        handletextpad=0.1,
        fontsize=6.7,
    )
    high = max(m["hindsight_percent"] for m in methods.values())
    b.set_xlim(-max(high, 1) * 0.04, max(1, high * 1.08))
    b.xaxis.set_major_locator(MaxNLocator(nbins=5, min_n_ticks=3))
    for ax in (a, b):
        ax.tick_params(length=0, pad=3, labelsize=7, labelcolor=SLATE)
    return fig
