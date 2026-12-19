"""Print figures for the branch study. Each numeric value comes from a saved comparison."""

from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch
from matplotlib.ticker import MaxNLocator

from wrist.figures import INK, LINE, SLATE, WIDTH

from . import planning

GREEN, RUST, BLUE = "#006858", "#a13e1d", "#25558b"
PALETTE = {
    "open": (RUST, "s", "--"),
    "wrapped": (BLUE, "^", ":"),
    "focused": (GREEN, "o", "-"),
}


def pipeline(budget):
    fig = Figure(figsize=(WIDTH, 1.96))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 484), ylim=(141, 0))
    ax.axis("off")

    def box(x, y, w, h, tint="#edf1f0"):
        ax.add_patch(
            FancyBboxPatch(
                (x, y), w, h, boxstyle="round,pad=0,rounding_size=2", linewidth=0, facecolor=tint
            )
        )

    def text(x, y, label, *, bold=False, color=SLATE, left=False, sz=7.4):
        ax.text(
            x,
            y,
            label,
            ha="left" if left else "center",
            va="center",
            fontsize=sz,
            weight="bold" if bold else "regular",
            color=color,
            linespacing=1.38,
        )

    def arrow(x, y, x1, y1):
        ax.annotate(
            "",
            xy=(x1, y1),
            xytext=(x, y),
            arrowprops={
                "arrowstyle": "-|>",
                "shrinkA": 0,
                "shrinkB": 0,
                "lw": 0.8,
                "color": SLATE,
            },
        )

    for x, label in [
        (42, "1   Screen"),
        (142, "2   Request"),
        (283, "3   Select"),
        (439, "4   Evaluate"),
    ]:
        text(x, 6, label, bold=True, color=INK, sz=8.1)
    box(1, 17, 82, 121)
    text(42, 33, "123 programs", bold=True, color=INK)
    text(42, 63, "Repeat a win\nand try seven\nnew challenges")
    text(42, 98, f"{budget['selected']} selected", bold=True, color=INK)
    text(42, 119, "Win plus error\nwhen fit absent")
    for y, h, shade, ink, name, note in [
        (17, 76, "#f8e9df", RUST, "4 Open calls", "Propose an edit\nfor all starts"),
        (100, 38, "#dff1ea", GREEN, "4 Focused calls", "Missing only"),
    ]:
        arrow(84, y + h / 2, 98, y + h / 2)
        box(100, y, 85, h, shade)
        text(142.5, y + h / 2 - 7, name, bold=True, color=ink)
        text(142.5, y + h / 2 + (9 if h == 38 else 12), note)
    rows = [
        ("Open", "Select without a guard", RUST, "#f8e9df", 17),
        ("Post", "Guard the Open choice", INK, "#eef1f1", 44),
        ("Wrapped", "Guard, then select", BLUE, "#e6eef7", 71),
        ("Focused", "Guard, then select", GREEN, "#dff1ea", 100),
    ]
    for name, note, ink, shade, y in rows:
        h = 38 if y == 100 else 22
        centre = y + h / 2
        arrow(186, centre, 200, centre)
        box(202, y, 173, h, shade)
        text(208, centre, name, bold=True, color=ink, left=True)
        text(255, centre, note, left=True)
        arrow(376, centre, 390, centre)
    box(392, 17, 91, 121)
    text(437.5, 33, "Add original", bold=True, color=INK)
    text(437.5, 62, "Five policies\nshare the same\nnew layouts")
    text(437.5, 98, f"{budget['layouts']:,} layouts", bold=True, color=INK)
    text(437.5, 119, "Count native\ninsertions")
    return fig


def progress(curve):
    fig = Figure(figsize=(WIDTH, 1.95))
    axes = fig.subplots(1, 2)
    fig.subplots_adjust(left=0.085, right=0.974, bottom=0.228, top=0.75, wspace=0.31)
    legend = []
    for i, (ax, item, title) in enumerate(
        zip(axes, ("wins", "faults"), ("Diagnostic insertions", "Diagnostic faults"), strict=True)
    ):
        for name in planning.RULES:
            rows = [r for r in curve if r["rule"] == name]
            x = [r["opportunities"] for r in rows]
            y = [r[item] for r in rows]
            col, point, line = PALETTE[name]
            size = 5.0 if name == "open" else 4.1 if name == "wrapped" else 3.2
            ax.plot(
                x,
                y,
                color=col,
                marker=point,
                linestyle=line,
                ms=size,
                lw=1.25,
                markerfacecolor=col if name == "focused" else "white",
                markeredgewidth=0.9,
            )
            if i == 0:
                legend.append(
                    Line2D(
                        [],
                        [],
                        label=name.title(),
                        color=col,
                        lw=1.2,
                        marker=point,
                        ms=size,
                        linestyle=line,
                    )
                )
        ax.set_xticks(range(5))
        ax.set_xlabel("Requests per parent")
        ax.set_title(title, loc="left", fontsize=8, fontweight="bold", pad=5)
        ax.tick_params(length=0, pad=3, labelsize=7, labelcolor=SLATE)
        ax.yaxis.set_major_locator(MaxNLocator(integer=True, nbins=5, min_n_ticks=2))
        ax.grid(axis="y", color=LINE, lw=0.6)
        ax.margins(y=0.16)
        if item == "wins":
            ax.set_ylim(0, 1.18 * max([1, *(r[item] for r in curve)]))
            wins = {r[item] for r in curve}
            if len(wins) == 1 and not any(r["newly_inserted"] for r in curve):
                ax.text(
                    0.5,
                    0.52,
                    f"All three rules kept the same {wins.pop()} wins",
                    transform=ax.transAxes,
                    ha="center",
                    va="center",
                    color=INK,
                    fontsize=7.6,
                    bbox={"facecolor": "white", "lw": 0, "pad": 2.5},
                )
    fig.legend(
        handles=legend,
        loc="upper center",
        ncol=3,
        frameon=False,
        bbox_to_anchor=(0.5, 1.008),
        columnspacing=2,
        fontsize=7.5,
    )
    return fig


def contrasts(estimates):
    """The three component rows add to the first. Each endpoint has its own units."""
    fig = Figure(figsize=(WIDTH, 1.83))
    axes = fig.subplots(1, 2)
    fig.subplots_adjust(left=0.246, right=0.907, bottom=0.26, top=0.79, wspace=0.49)
    labels = [
        ("focused-open", "Focused − Open"),
        ("post-open", "Post − Open"),
        ("wrapped-post", "Wrapped − Post"),
        ("focused-wrapped", "Focused − Wrapped"),
    ]
    for ax, kind, title in zip(
        axes, ("success", "faults"), ("Insertions  ·  pp", "Controller faults  ·  pp"), strict=True
    ):
        ax.set_title(title, fontsize=8.6, fontweight="bold", loc="left", pad=6)
        ax.set_ylim(len(labels) - 0.51, -0.51)
        ax.set_yticks(range(len(labels)), [label for _, label in labels] if ax is axes[0] else [])
        if ax is axes[0]:
            ax.get_yticklabels()[0].set_fontweight("bold")
        ax.tick_params(length=0, pad=5, labelsize=7.4)
        ax.tick_params(axis="x", labelcolor=SLATE)
        ax.tick_params(axis="y", labelcolor=INK)
        ax.axvline(0, color=SLATE, lw=0.7)
        if kind == "success":
            ax.axvline(0.50, color=BLUE, lw=0.85, ls=(0, (3, 2)))
        ax.axhline(0.5, color=LINE, lw=0.8)
        ax.grid(axis="x", color=LINE, lw=0.5)
        for i, (key, _) in enumerate(labels):
            item = estimates[kind][key]
            mid = item["effect_pp"]
            shade = GREEN if not i else SLATE
            if (limits := item["crossed_95_pp"]) is not None:
                ax.plot(limits, [i, i], color=shade, lw=1.3, solid_capstyle="round")
            ax.plot(
                mid,
                i,
                marker="D" if not i else "o",
                ms=4.4 if not i else 3.6,
                mew=0,
                color=shade,
                ls="none",
            )
            label = f"{mid:+.3f}" if mid else "0"
            ax.text(
                1.05,
                i,
                label.replace("-", "−"),
                transform=ax.get_yaxis_transform(),
                fontsize=7.4,
                ha="left",
                va="center",
                color=shade,
                weight="bold" if not i else "regular",
            )
        ax.margins(x=0.105)
        if kind == "success":
            ax.set_xticks([0, 0.25, 0.50])
        else:
            ax.xaxis.set_major_locator(MaxNLocator(nbins=5, min_n_ticks=3))
    fig.text(0.246, 0.04, "Higher favors first method", fontsize=7.4, color=SLATE)
    fig.text(
        axes[1].get_position().x0, 0.04, "Lower favors first method", fontsize=7.4, color=SLATE
    )
    return fig


def paths(examples):
    """Draw the two distinct recorded peg-head histories at each registered address."""
    import numpy as np

    fig = Figure(figsize=(WIDTH, 2.24))
    axes = fig.subplots(1, len(examples), sharey=True)
    fig.subplots_adjust(left=0.095, right=0.984, bottom=0.2, top=0.68, wspace=0.16)
    levels = [0, 1, 10, 100, 500]
    for ax, (title, branch, original, edit) in zip(axes, examples, strict=True):
        ax.set_title(title, fontsize=8, loc="left", weight="bold", pad=16)
        ax.text(0, 1.05, branch, transform=ax.transAxes, color=SLATE, fontsize=7.1)
        ax.set_yscale("function", functions=(np.log1p, np.expm1))
        ax.set_yticks(levels, labels=list(map(str, levels)))
        ax.set_ylim(-0.19, 900)
        ax.set_xticks([0, 25, 50, 75, 100])
        ax.set_xlim(-1, 103)
        ax.set_xlabel("Command", labelpad=3)
        ax.grid(axis="y", color=LINE, lw=0.6)
        ax.tick_params(length=0, pad=3, labelsize=7, labelcolor=SLATE)
        for values, name, c, ls, marker in (
            (edit, "Open", RUST, "-", "s"),
            (original, "Original", BLUE, "--", "o"),
        ):
            ax.plot(range(1, len(values) + 1), values, color=c, label=name, ls=ls, lw=1.22)
            ax.plot(len(values), values[-1], color=c, marker=marker, ms=3, mew=0)
    axes[0].set_ylabel("Distance (mm)", labelpad=4)
    handles = [
        Line2D([], [], color=BLUE, ls="--", marker="o", ms=3.1, lw=1.2, label="Original"),
        Line2D([], [], color=RUST, ls="-", marker="s", ms=3.1, lw=1.2, label="Open"),
    ]
    fig.legend(
        handles=handles,
        ncol=2,
        loc="upper center",
        frameon=False,
        bbox_to_anchor=(0.5, 1.01),
        fontsize=7.5,
        columnspacing=2,
    )
    return fig
