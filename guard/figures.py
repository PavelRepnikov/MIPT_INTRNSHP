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
    text(42, 119, "Win and an error\non a missing fit")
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
    fig.legend(
        handles=legend,
        loc="upper center",
        ncol=3,
        frameon=False,
        bbox_to_anchor=(0.5, 1.06),
        columnspacing=2,
        fontsize=7.5,
    )
    return fig
