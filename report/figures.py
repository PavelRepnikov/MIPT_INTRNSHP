"""Vector figures for the development report. Read published summaries only."""

import csv
import json
from collections import Counter, defaultdict
from itertools import pairwise
from math import ceil
from statistics import mean

import matplotlib as mpl
from matplotlib.figure import Figure
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle
from matplotlib.ticker import PercentFormatter

INK = "#162e3e"
SLATE = "#455e6c"
TEAL = "#006e74"
BLUE = "#3058b6"
RUST = "#b95000"
METHODS = {
    "phase": ("Phase only", RUST, "^", "--"),
    "clearance": ("Clearance", TEAL, "o", "-"),
    "random": ("Random", BLUE, "D", ":"),
}
WIDTH = 6.72


def pipeline(path):
    fig = Figure(figsize=(WIDTH, 2.14))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 100), ylim=(0, 32))
    ax.set_axis_off()

    def node(x, y, title, first, second, *, public=True):
        color, paper = (TEAL, "#eff8f6") if public else (SLATE, "#f1f5f8")
        ax.add_patch(
            FancyBboxPatch(
                (x - 11.1, y - 4.65),
                22.2,
                9.3,
                boxstyle="round,pad=0.1,rounding_size=0.8",
                edgecolor=color,
                facecolor=paper,
                linewidth=0.65,
            )
        )
        ax.text(
            x, y + 2.1, title, fontsize=8.3, weight="bold", color=color, ha="center", va="center"
        )
        ax.text(
            x, y - 1.15, first + "\n" + second, fontsize=7.6, color=INK, ha="center", va="center"
        )

    def arrow(a, b):
        ax.add_patch(
            FancyArrowPatch(
                a,
                b,
                arrowstyle="-|>",
                mutation_scale=8,
                shrinkA=0,
                shrinkB=0,
                linewidth=0.9,
                color=SLATE,
            )
        )

    x = (11.7, 37.2, 62.7, 88.2)
    ax.text(0.5, 30, "PROGRAM SEARCH", fontsize=7.5, weight="bold", color=TEAL)
    ax.text(
        99.5, 30, "Public observations and native outcomes", fontsize=7.5, ha="right", color=SLATE
    )
    node(x[0], 24, "Select a parent", "Rank by successes,", "then sensor progress")
    node(x[1], 24, "Diagnose failure", "Find first repeated", "failure across scenes")
    node(x[2], 24, "Choose an edit", "Check the hold and", "alternative grasps")
    node(x[3], 24, "Propose code", "Validate the change", "to the allowed phase")
    node(x[3], 9, "Isolated worker", "Read RGB-D and", "joint measurements", public=False)
    node(x[2], 9, "Simulator", "Run the controller", "from matched resets", public=False)
    node(x[1], 9, "Observe the trial", "Use camera fits and", "the executed phases", public=False)
    node(x[0], 9, "Archive results", "Keep distinct action", "histories and scores", public=False)
    for left, right in pairwise(x):
        arrow((left + 11.5, 24), (right - 11.45, 24))
        arrow((right - 11.5, 9), (left + 11.45, 9))
    arrow((x[3], 19), (x[3], 14.1))
    arrow((x[0], 14.1), (x[0], 19))
    ax.plot([2, 8], [16.5, 16.5], color="#bbcbd2", lw=0.65)
    ax.plot([15, 84], [16.5, 16.5], color="#bbcbd2", lw=0.65)
    ax.plot([92, 98], [16.5, 16.5], color="#bbcbd2", lw=0.65)
    ax.text(0.5, 1.45, "EVALUATION", fontsize=7.5, color=SLATE, weight="bold")
    ax.text(
        99.5,
        1.45,
        "Private poses and contact records stay with the evaluator",
        fontsize=7.5,
        color=SLATE,
        ha="right",
    )
    fig.savefig(path)


def curves(data, path, starts=("forward", "short")):
    fig = Figure(figsize=(WIDTH, 2.34))
    axes = fig.subplots(1, len(starts), sharey=True, squeeze=False)[0]
    fig.subplots_adjust(left=0.078, right=0.975, top=0.765, bottom=0.23, wspace=0.14)
    titles = {"forward": "Forward grip", "short": "Short stroke"}
    for i, (start, ax) in enumerate(zip(starts, axes, strict=True)):
        with (data / f"peg-{start}-checkpoints.csv").open() as source:
            rows = list(csv.DictReader(source))
        ax.set_title(titles[start], fontsize=9, weight="bold", color=INK, pad=5, loc="left")
        ax.set(
            xlim=(-1, 50), ylim=(-0.05, 1.06), xticks=[0, 8, 24, 48], yticks=[0, 0.25, 0.5, 0.75, 1]
        )
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.set_axisbelow(True)
        ax.spines[:].set_visible(False)
        ax.grid(axis="y", color="#d5e0e5", linewidth=0.55)
        ax.tick_params(length=0, pad=3, labelsize=8, labelcolor=SLATE)
        for method, (title, color, marker, style) in METHODS.items():
            samples = defaultdict(dict)
            for row in rows:
                if row["method"] == method:
                    samples[int(row["charged"])][int(row["seed"])] = float(row["best"])
            if sorted(samples) != [8, 24, 48] or any(
                sorted(v) != list(range(801, 806)) for v in samples.values()
            ):
                raise ValueError(f"Incomplete checkpoints for {method} in {start}")
            x = [0, *sorted(samples)]
            y = [0, *[mean(samples[count].values()) for count in x[1:]]]
            ax.plot(
                x,
                y,
                linewidth=1.55,
                markersize=4.5,
                linestyle=style,
                color=color,
                marker=marker,
                label=title,
                markeredgecolor="white",
                markeredgewidth=0.45,
            )
        if i:
            ax.tick_params(labelleft=False)
    fig.text(0.5, 0.045, "Charged search episodes per run", ha="center", fontsize=8.2, color=INK)
    fig.legend(
        *axes[0].get_legend_handles_labels(),
        loc="upper center",
        ncol=3,
        frameon=False,
        bbox_to_anchor=(0.5, 1.034),
        labelcolor=INK,
        fontsize=8,
    )
    fig.savefig(path)


def edits(data, path):
    """Include the original controller in both panels, with a different border."""
    plan = json.loads((data / "peg-edits-plan.json").read_text())["plan"]
    cells = json.loads((data / "peg-edits.json").read_text())["cells"]
    if set(cells) != set(plan["menu"]) or any(
        c["episodes"] != 8 or c["policy"] != plan["menu"][k]["policy"] for k, c in cells.items()
    ):
        raise ValueError("The scored programs differ from the frozen single-edit menu")

    fig = Figure(figsize=(WIDTH, 1.48))
    axes = fig.subplots(1, 2)
    fig.subplots_adjust(left=0.11, right=0.98, top=0.772, bottom=0.396, wspace=0.12)
    for i, (ax, phase, title) in enumerate(
        zip(axes, ("grasp", "place"), ("Grip behind center", "Final shortfall"), strict=True)
    ):
        columns = sorted({v["value"] for v in plan["menu"].values() if v["phase"] == phase})
        if len(columns) != 9:
            raise ValueError("Unexpected parameter menu")
        ax.set(xlim=(0, 9), ylim=(2, 0), yticks=(0.5, 1.5))
        ax.set_title(
            title + " (% of half length)", fontsize=8.8, weight="bold", color=INK, loc="left"
        )
        ax.set_xticks([x + 0.5 for x in range(9)], [f"{100 * v:.0f}" for v in columns])
        ax.set_yticklabels(["Forward", "Short"] if not i else ["", ""])
        ax.spines[:].set_visible(False)
        ax.tick_params(pad=3, length=0, labelsize=8, labelcolor=INK)
        for y, start in enumerate(("forward", "short")):
            by_value = {
                v["value"]: k for k, v in plan["menu"].items() if k.startswith(f"{start}/{phase}/")
            }
            if len(by_value) != 8:
                raise ValueError("Expected eight alternatives")
            for x, value in enumerate(columns):
                key = by_value.get(value, f"{start}/parent")
                n = len(cells[key]["solved"])
                color = mpl.colors.to_hex(
                    [1 - (1 - c) * (0.055 + 0.945 * n / 8) for c in mpl.colors.to_rgb(TEAL)]
                )
                predicted = key == plan["predictions"][start]["program"]
                edge = RUST if predicted else INK if value not in by_value else "none"
                ax.add_patch(
                    Rectangle(
                        (x + 0.065, y + 0.075),
                        0.87,
                        0.85,
                        facecolor=color,
                        edgecolor=edge,
                        lw=1.55 if predicted else 0.72,
                    )
                )
                ax.text(
                    x + 0.5,
                    y + 0.5,
                    str(n),
                    ha="center",
                    va="center",
                    fontsize=8.5,
                    color="white" if n >= 5 else INK,
                    weight="bold" if predicted else "normal",
                )
    fig.legend(
        [
            Rectangle((0, 0), 1, 1, facecolor="white", edgecolor=c, lw=w)
            for c, w in [(INK, 0.8), (RUST, 1.55)]
        ],
        ["Unchanged parent", "Edit chosen before scoring"],
        loc="lower center",
        ncols=2,
        fontsize=8,
        labelcolor=INK,
        frameon=False,
        handlelength=1.3,
    )
    fig.savefig(path)


def differences(data, path, *, focal, controls):
    """Show every paired seed, including coincident points, and the reported intervals."""
    names = {m: style[0] for m, style in METHODS.items()}
    names["adaptive"] = "Adaptive"
    if data["method"] != focal or len(data["experiments"]) != 2:
        raise ValueError("Expected both starting conditions in the requested comparison")
    rows = [*data["experiments"].values(), data["overall"]]
    samples = [[r["differences"][m]["research_rate"] for r in rows] for m in controls]
    largest = max(abs(v) for group in samples for s in group for v in s["values"])
    limit = max(25, ceil(largest * 4) * 25)
    fig = Figure(figsize=(WIDTH, 2.40))
    axes = fig.subplots(1, len(controls), sharey=True)
    fig.subplots_adjust(left=0.11, right=0.985, top=0.85, bottom=0.22, wspace=0.13)
    for ax, other, group in zip(axes, controls, samples, strict=True):
        ax.set_title(
            f"{names[focal]} − {names[other].lower()}",
            fontsize=9,
            weight="bold",
            loc="left",
            color=INK,
            pad=5,
        )
        ax.set(
            xlim=(-1.12 * limit, 1.12 * limit),
            ylim=(-0.55, 2.55),
            yticks=[2, 1, 0],
            yticklabels=["Forward", "Short", "Mean"],
        )
        ax.set_xticks([-limit, -limit / 2, 0, limit / 2, limit])
        ax.xaxis.set_major_formatter("{x:g}")
        ax.tick_params(length=0, pad=3, labelsize=8, labelcolor=SLATE)
        ax.spines[:].set_visible(False)
        ax.grid(axis="x", color="#d5e0e5", linewidth=0.52)
        ax.axvline(0, color=SLATE, linewidth=0.7, linestyle="--")
        for y, stats in zip((2, 1, 0), group, strict=True):
            if len(stats["values"]) != len(data["seeds"]):
                raise ValueError("Incomplete paired sample")
            for value, n in Counter(stats["values"]).items():
                # Break ties vertically. The horizontal position is always exact.
                for i in range(n):
                    offset = (i - (n - 1) / 2) * min(0.13, 0.65 / max(1, n - 1))
                    ax.plot(
                        value * 100,
                        y + 0.12 + offset,
                        marker="o",
                        ms=3.10,
                        markeredgewidth=0.35,
                        markeredgecolor="white",
                        color=SLATE,
                    )
            lo, hi = stats["ci95"]
            ax.plot([lo * 100, hi * 100], [y - 0.35] * 2, color=TEAL, lw=1.35)
            ax.plot(
                stats["mean"] * 100,
                y - 0.35,
                marker="D",
                ms=4.35,
                color=TEAL,
                markeredgewidth=0.42,
                markeredgecolor="white",
            )
    fig.text(
        0.5,
        0.036,
        "Difference in research success (percentage points)",
        ha="center",
        color=INK,
        fontsize=8.2,
    )
    fig.savefig(path)


def show_opening(ax1, ax2, camera):
    """Show calibrated public evidence for layout 20, including points behind the face."""
    from .occlusions import projection

    inside, face, center, half = projection(camera)
    if center is None:
        raise ValueError("No inferred center for layout 20")
    ax1.imshow(camera.rgb)
    ax1.set(xlim=(44, 211), ylim=(172, 5))
    ax1.set_axis_off()
    ax1.set_title("Base camera", fontsize=8.6, weight="bold", color=INK, pad=5)
    ax2.set_facecolor("#f4f7f8")
    ax2.set(xlim=(-46, 46), ylim=(-46, 46), aspect="equal")
    ax2.set_xticks([])
    ax2.set_yticks([])
    for spine in ax2.spines.values():
        spine.set_visible(False)
    for points, color, size in ((face, "#8296a0", 3.2), (inside, TEAL, 4.8)):
        points = (points - center) * 1000
        points = points[(abs(points) < 46).all(axis=1)]
        ax2.scatter(*points.T, s=size, color=color, linewidths=0)
    half *= 1000
    ax2.add_patch(
        Rectangle(
            (-half, -half),
            2 * half,
            2 * half,
            edgecolor=RUST,
            linewidth=1.1,
            fill=False,
            linestyle=(0, (3, 1.5)),
        )
    )
    ax2.plot(0, 0, marker="+", color=RUST, ms=7.6, mew=1.3)
    ax2.plot([-40, -20], [39, 39], color=INK, lw=1.4, solid_capstyle="butt")
    ax2.text(-16, 39, "20 mm", color=INK, fontsize=7.0, va="center")
    ax2.set_title("Projected rays", fontsize=8.6, weight="bold", color=INK, pad=5)


def opening(data, output):
    """Pair the measurement with the final spectator frames from two verified replays."""
    from matplotlib.image import imread

    from .occlusions import read

    camera = read(data / "peg-occlusions.npz")[20]
    fig = Figure(figsize=(WIDTH, 1.88))
    axes = fig.subplots(1, 4)
    fig.subplots_adjust(left=0, right=1, top=0.88, bottom=0, wspace=0.04)
    show_opening(axes[0], axes[1], camera)
    for ax, name, title in zip(
        axes[2:], ("original", "retry"), ("Original controller", "Lower-edge estimate"), strict=True
    ):
        frame = imread(output / f"square-{name}-20.png")
        height, width = frame.shape[:2]
        if width * 2 != height * 3:
            raise ValueError("Expected overview with two stacked public camera feeds")
        ax.imshow(frame[:, :height])
        ax.set_axis_off()
        ax.set_title(title, fontsize=8.6, weight="bold", color=INK, pad=5)
    fig.savefig(output / "opening.pdf")


def draw(data, output):
    with mpl.rc_context({"pdf.fonttype": 42, "font.family": "DejaVu Sans"}):
        pipeline(output / "pipeline.pdf")
        curves(data, output / "curves.pdf")
        edits(data, output / "edits.pdf")
        opening(data, output)
        comparison = json.loads((data / "peg-adaptive-paired.json").read_text())
        differences(
            comparison,
            output / "differences.pdf",
            focal="adaptive",
            controls=("random", "clearance"),
        )
