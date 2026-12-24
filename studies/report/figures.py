"""Vector figures for the development report. Read published summaries only."""

import csv
import json
from collections import Counter, defaultdict
from itertools import pairwise
from math import ceil
from statistics import mean, median

import matplotlib as mpl
from matplotlib.figure import Figure
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle
from matplotlib.ticker import PercentFormatter

from .live import LABELS, distances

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


def autonomous(data, path):
    """Best public arrival per independent search and the first actual edit opportunity."""
    searches, curves = defaultdict(dict), defaultdict(list)
    with (data / "searches.csv").open() as stream:
        for r in csv.DictReader(stream):
            if r["task"] == "PegInsertionSide-v1":
                searches[r["study"]][r["seed"]] = r["first_flag"]
    with (data / "curves.csv").open() as stream:
        for r in csv.DictReader(stream):
            if r["task"] == "PegInsertionSide-v1":
                curves[r["study"], int(r["slot"])].append(float(r["best_place"]))
    size = len(searches)
    fig = Figure(figsize=(WIDTH, 0.63 + 0.243 * size))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 100), ylim=(-0.1, size + 2.35))
    ax.set_axis_off()

    def label(x, y, t, *, color=INK, align="center", bold=False, points=8):
        ax.text(
            x,
            y,
            t,
            color=color,
            ha=align,
            va="center",
            fontsize=points,
            weight="bold" if bold else "normal",
        )

    label(0, size + 1.85, "Peg search", align="left", bold=True)
    label(49.5, size + 1.85, "Best arrival rate (%) by proposal", bold=True)
    label(87.95, size + 1.85, "First parent (counts)", bold=True)
    label(0, size + 0.93, "Version", align="left", color=SLATE)
    label(20, size + 0.93, "Runs", color=SLATE)
    for k in range(10):
        label(27 + 5 * k, size + 0.93, str(k + 1), color=SLATE)
    for k, t in enumerate(("None", "Place", "Grasp")):
        label(80 + 8 * k, size + 0.93, t, color=SLATE, points=7.6)
    cmap = mpl.colors.LinearSegmentedColormap.from_list(
        "arrival", ["#f1f5f8", "#8fcfc7", TEAL, "#043f48"]
    )
    for i, (name, entries) in enumerate(searches.items()):
        y = size - i - 0.42
        if name == "peg-mechanism":
            ax.plot([0, 100], [y + 0.50] * 2, color=SLATE, lw=0.7)
        label(0, y, LABELS[name], align="left", bold=name == "peg-mechanism")
        label(20, y, str(len(entries)), color=SLATE)
        for k in range(10):
            group = curves[name, k + 1]
            if len(group) != len(entries):
                raise ValueError(f"Incomplete search curve for {name} at slot {k + 1}")
            value = mean(group)
            x = 27 + 5 * k
            ax.add_patch(Rectangle((x - 2.436, y - 0.452), 4.872, 0.904, facecolor=cmap(value)))
            label(
                x, y, str(round(100 * value)), color="white" if value >= 0.58 else INK, points=7.8
            )
        counted = Counter(entries.values())
        for k, key in enumerate(("", "0", "1")):
            label(80 + 8 * k, y, str(counted[key]), color=(SLATE, TEAL, RUST)[k], bold=True)
    fig.savefig(path)


def discoveries(data, path):
    """Show every search in the mean, including searches with no admissible success."""
    traces = defaultdict(list)
    with (data / "curves.csv").open() as stream:
        for r in csv.DictReader(stream):
            if r["study"] == "peg-mechanism":
                traces[int(r["seed"])].append((int(r["assigned"]), float(r["best_success"])))
    budget = list(range(8, 81, 8))
    if sorted(traces) != list(range(1100, 1124)) or any(
        [x for x, _ in items] != budget for items in traces.values()
    ):
        raise ValueError("Missing or repeated proposal in the peg collection")
    fig = Figure(figsize=(WIDTH, 2.26))
    left = fig.add_axes((0.068, 0.205, 0.392, 0.59))
    left.set_title(
        "Native success over 24 searches", fontsize=9, weight="bold", color=INK, pad=5, loc="left"
    )
    samples = [[items[i][1] for items in traces.values()] for i in range(len(budget))]
    solved = [mean(y > 0 for y in group) for group in samples]
    averages = [mean(group) for group in samples]
    ticks = [i / 20 for i in range(ceil(20 * max(solved)) + 1)]
    left.set(xlim=(6, 82), ylim=(-0.007, ticks[-1] + 0.007), xticks=budget, yticks=ticks)
    left.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    left.set_axisbelow(True)
    left.spines[:].set_visible(False)
    left.grid(axis="y", color="#d5e0e5", linewidth=0.55)
    left.tick_params(length=0, pad=3, labelsize=7.6, labelcolor=SLATE)
    left.set_xlabel("Assigned search episodes", fontsize=8.2, color=INK)
    for label, values, color, marker in (
        ("Runs with a win", solved, BLUE, "s"),
        ("Mean best rate", averages, TEAL, "o"),
    ):
        left.plot(
            budget,
            values,
            color=color,
            marker=marker,
            markersize=4.5,
            markeredgecolor="white",
            markeredgewidth=0.35,
            linewidth=1.35,
            drawstyle="steps-post",
            label=label,
        )
    left.legend(
        loc="lower center",
        bbox_to_anchor=(0.5, 1.16),
        frameon=False,
        labelcolor=INK,
        fontsize=7.5,
        ncol=2,
        borderaxespad=0,
        handlelength=1,
        columnspacing=1.0,
        handletextpad=0.35,
    )
    right = fig.add_axes((0.555, 0.205, 0.437, 0.59))
    right.set_title(
        "Search 1116 by layout", fontsize=9, weight="bold", color=INK, pad=5, loc="left"
    )
    scenes = [0, 1, 2, 3, 17, 23, 42, 43]
    right.set(xlim=(0.5, 10.5), ylim=(7.5, -0.5), xticks=range(1, 11), yticks=range(8))
    right.set_yticklabels([str(s) for s in scenes])
    right.tick_params(length=0, pad=3, labelsize=7.6, labelcolor=SLATE)
    right.spines[:].set_visible(False)
    right.set_xlabel("DeepSeek proposal", fontsize=8.2, color=INK)
    seen = set()
    with (data / "episodes.csv").open() as stream:
        for r in csv.DictReader(stream):
            if (r["study"], r["seed"], r["panel"]) != ("peg-mechanism", "1116", "search"):
                continue
            x, y = int(r["slot"]), scenes.index(int(r["scene"]))
            if (x, y) in seen or int(r["executed"]) != 1:
                raise ValueError("Invalid 1116 trace")
            seen.add((x, y))
            win = r["success"] == "1"
            right.add_patch(
                Rectangle((x - 0.48, y - 0.47), 0.96, 0.94, fc=TEAL if win else "#e8eef2")
            )
            if not win and r["entered_step"]:
                right.plot(x, y, marker="o", markersize=4.5, color=RUST)
    if len(seen) != 80:
        raise ValueError("Search 1116 is incomplete")
    for marker, color, text in [
        ("s", TEAL, "Success"),
        ("o", RUST, "Entry only"),
        ("s", "#e8eef2", "No entry"),
    ]:
        right.plot([], [], marker=marker, color=color, markersize=6, linestyle="", label=text)
    right.legend(
        loc="lower center",
        bbox_to_anchor=(0.5, 1.16),
        frameon=False,
        labelcolor=INK,
        fontsize=7.5,
        ncol=3,
        borderaxespad=0,
        handlelength=1,
        columnspacing=1,
        handletextpad=0.3,
    )
    fig.savefig(path)


def assembly(data, path):
    """Choose public RGB frames by the first time each private milestone occurred."""
    import imageio_ffmpeg
    import numpy as np

    identity = ["object-discovery", "ThreePieceAssembly_D2", "801", "search", "5", "23"]
    keys = ("study", "task", "seed", "panel", "slot", "scene")
    with (data / "episodes.csv").open() as stream:
        (row,) = [r for r in csv.DictReader(stream) if [r[k] for k in keys] == identity]
    steps = [
        int(row[k])
        for k in (
            "piece_1_lifted_step",
            "first_piece_assembled_step",
            "piece_2_lifted_step",
            "steps",
        )
    ]
    if sorted(set(steps)) != steps or row["success"] != "0":
        raise ValueError("Check the recorded D2 episode")
    frames = imageio_ffmpeg.read_frames(str(data / "assembly-801-5-23.mp4"))
    meta = next(frames)
    if meta["size"] != (768, 512) or meta["fps"] != 20:
        raise ValueError("Expected the two standard 256-pixel camera views at 20 Hz")
    fig = Figure(figsize=(WIDTH, 3.30))
    labels = ["Insert lifted", "First check", "Cap lifted", "Time limit"]
    n = 0
    for step, raw in enumerate(frames):
        n += 1
        if step not in steps:
            continue
        col = steps.index(step)
        views = np.frombuffer(raw, dtype=np.uint8).reshape((512, 768, 3))[:, 512:]
        ax = fig.add_axes((0.245 * col + 0.02, 0.001, 0.229, 0.91))
        ax.imshow(views)
        ax.set_axis_off()
        ax.set_title(f"{labels[col]} · {step}", fontsize=8.4, weight="bold", color=INK, pad=5)
        ax.axhline(255.5, color="white", lw=1.5)
    if n != steps[-1] + 1:
        raise ValueError("Expected a reset frame and one frame per command")
    fig.savefig(path)


def assembly_fit(data, path):
    """Align the foot's vertical extent to each native first-piece event."""
    cases = defaultdict(list)
    with (data / "assembly-fit.csv").open() as stream:
        for record in csv.DictReader(stream):
            cases[record["panel"], record["slot"], record["scene"]].append(record)
    if len(cases) != 4:
        raise ValueError("Check coverage of D2 placements")
    fig = Figure(figsize=(WIDTH, 3.96))
    for index, ((panel, slot, scene), rows) in enumerate(cases.items()):
        row, col = divmod(index, 2)
        first = next(i for i, t in enumerate(rows) if t["native_first"] == "1")
        subset = rows[first - 3 : first + 21]
        start = int(rows[first]["action"])
        x = [int(t["action"]) - start for t in subset]
        high = [float(t["top_above_rim_mm"]) for t in subset]
        low = [float(t["bottom_above_rim_mm"]) for t in subset]
        if x != list(range(-3, 21)) or max(high) > 115 or min(low) < -50:
            raise ValueError("Recorded placement extends beyond the D2 chart")
        ax = fig.add_axes((0.083 + 0.473 * col, 0.551 - 0.432 * row, 0.424, 0.306))
        ax.set_title(
            f"{panel.capitalize()} {scene}  ·  Proposal {slot}",
            fontsize=8.6,
            color=INK,
            loc="left",
            weight="bold",
            pad=4,
        )
        ax.set_title(f"First at {start}", fontsize=7.6, color=SLATE, loc="right", pad=4)
        ax.axhspan(-38, 0, color="#ddf2ef", lw=0, label="Ring height")
        ax.axhline(0, color=TEAL, lw=0.85)
        ax.axhline(-38, color=TEAL, ls="--", lw=0.58)
        ax.axvline(0, color=SLATE, lw=0.8, ls=":")
        ax.fill_between(x, low, high, color=INK, alpha=0.09, lw=0)
        ax.plot(x, high, lw=1.35, color=RUST, label="Highest corner")
        ax.plot(x, low, lw=1.35, color=BLUE, ls="--", label="Lowest corner")
        active = [t for t, r in zip(x, subset, strict=True) if r["native_first"] == "1"]
        ax.scatter(active, [126] * len(active), s=11, marker="s", color=INK, label="Check passes")
        ax.set(
            xlim=(-3, 20.5), ylim=(-52, 136), xticks=[0, 5, 10, 15, 20], yticks=[-38, 0, 50, 100]
        )
        ax.tick_params(length=0, pad=3, labelsize=7.6, labelcolor=SLATE)
        ax.spines[:].set_visible(False)
        if not index:
            handles, labels = ax.get_legend_handles_labels()
            fig.legend(
                handles,
                labels,
                loc="upper center",
                bbox_to_anchor=(0.51, 1.01),
                ncol=4,
                frameon=False,
                labelcolor=INK,
                fontsize=8,
                columnspacing=1.6,
                handlelength=2.1,
                handletextpad=0.6,
            )
    fig.text(
        0.012,
        0.493,
        "Height above rim (mm)",
        fontsize=8.2,
        color=INK,
        ha="center",
        va="center",
        rotation=90,
    )
    fig.text(
        0.526,
        0.017,
        "Commands relative to first passing check",
        fontsize=8.2,
        ha="center",
        color=INK,
    )
    fig.savefig(path)


def same_layout(data, path):
    """For each placement recovery, compare the two wrists at the child's stopping time."""
    import imageio_ffmpeg
    import numpy as np

    index = json.loads((data / "index.json").read_text())["clips"]
    gaps = defaultdict(dict)
    with (data / "trajectory.csv").open() as stream:
        for row in csv.DictReader(stream):
            gaps[row["clip"]][int(row["action"])] = float(row["gap_mm"])
    examples = ("1112-6-43", "1116-9-43", "1122-10-43")
    fig = Figure(figsize=(WIDTH, 3.24))
    for i, key in enumerate(examples):
        child = index[key]
        parent = child["parent"]
        step = child["actions"]
        if (
            index[parent]["outcome"] != "truncated"
            or child["outcome"] != "success"
            or gaps[key][step] != 0
            or min(gaps[parent].values()) <= 0
        ):
            raise ValueError(f"Expected recovery on layout 43 for {key}")
        x = i * 0.317 + 0.052
        fig.text(
            x + 0.148,
            0.956,
            f"Search {key.split('-')[0]} · action {step}",
            fontsize=9,
            weight="bold",
            color=INK,
            ha="center",
        )
        plot = fig.add_axes((x + 0.009, 0.147, 0.277, 0.35))
        for j, (name, label, style, color) in enumerate(
            ((parent, "Parent", (0, (3, 2)), RUST), (key, "Child", "solid", TEAL))
        ):
            frames = imageio_ffmpeg.read_frames(str(data / f"{name}.mp4"))
            try:
                meta = next(frames)
                if meta["size"] != (768, 512) or meta["fps"] != 20:
                    raise ValueError("Unexpected peg recording format")
                raw = next(frame for t, frame in enumerate(frames) if t == step)
            finally:
                frames.close()
            wrist = np.frombuffer(raw, dtype=np.uint8).reshape((512, 768, 3))[256:, 512:]
            camera = fig.add_axes((x + 0.15 * j, 0.582, 0.146, 0.303))
            camera.set_axis_off()
            camera.imshow(wrist)
            camera.set_title(
                f"{label} {name.split('-')[1]}",
                loc="center",
                color=color,
                fontsize=8.1,
                weight="bold",
                pad=3,
            )
            shown = {t: d for t, d in gaps[name].items() if t >= 60}
            if max(shown.values()) > 215:
                raise ValueError("Trajectory outside the distance axis")
            plot.plot(
                list(shown), list(shown.values()), lw=1.6, color=color, ls=style, zorder=3 - j
            )
        plot.scatter([step], [0], s=17, edgecolors="white", linewidths=0.4, color=TEAL, zorder=4)
        plot.axvline(child["first_changed_action"], color=SLATE, ls=":", lw=1, zorder=1)
        plot.set(
            xlim=(59, 101),
            ylim=(-10, 215),
            xticks=[60, 70, 80, 90, 100],
            yticks=[0, 50, 100, 150, 200],
        )
        plot.tick_params(length=0, pad=3, labelsize=7.6, labelcolor=SLATE, labelleft=not i)
        plot.spines[:].set_visible(False)
        plot.set_axisbelow(True)
        plot.grid(axis="y", lw=0.55, color="#d5e0e5")
    fig.text(0.52, 0.02, "Action number", fontsize=8.2, ha="center", color=INK)
    fig.text(0.015, 0.522, "Distance to native success (mm)", fontsize=8.2, color=INK)
    fig.savefig(path)


def paired_progress(data, path):
    """Display every assignment, including unscored and faulted comparisons."""
    groups = distances(data)
    colors = {
        "closer": TEAL,
        "unchanged": "#dae4eb",
        "farther": RUST,
        "unavailable": "#fafbfc",
    }
    units = len(groups) + 3.25
    fig = Figure(figsize=(WIDTH, 0.192 * units))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 100), ylim=(-0.5, units - 0.5))
    ax.set_axis_off()

    def label(x, y, t, *, left=False, color=INK, bold=False):
        ax.text(
            x,
            y,
            t,
            fontsize=8.2,
            weight="bold" if bold else "normal",
            color=color,
            ha="left" if left else "center",
            va="center",
        )

    def bar(x, y, w, kind):
        ax.add_patch(
            Rectangle(
                (x, y - 0.37),
                w,
                0.74,
                facecolor=colors[kind],
                edgecolor="#c5cfd7" if kind == "unavailable" else "white",
                linewidth=0.5,
                hatch="////" if kind == "unavailable" else None,
            )
        )

    for x, name in [
        (7, "Prediction"),
        (18, "Seed"),
        (26, "Votes"),
        (47, "Grasp edit"),
        (83, "Placement edit"),
    ]:
        label(x, units - 2.44, name, bold=True)
    for x, kind in zip((3, 21, 48, 69), colors, strict=True):
        bar(x, units - 1.05, 2.75, kind)
        name = "No complete pair" if kind == "unavailable" else kind.capitalize()
        label(x + 4, units - 1.05, name, left=True)
    previous = None
    for i, row in enumerate(groups):
        y = len(groups) - i - 0.6
        if row["group"] != previous:
            if previous:
                ax.plot((0, 100), (y + 0.5,) * 2, lw=0.6, color=SLATE)
            label(0, y, row["group"].capitalize(), left=True, bold=True)
            previous = row["group"]
        label(18, y, row["seed"])
        label(26, y, row["votes"], color=SLATE)
        for x, phase in [(30, "grasp"), (66, "place")]:
            counts = row[phase]
            for kind in colors:
                n = counts[kind]
                if not n:
                    continue
                w = 34 * n / sum(counts.values())
                bar(x, y, w, kind)
                label(x + w / 2, y, str(n), color="white" if kind in ("closer", "farther") else INK)
                x += w
    fig.savefig(path)


def grip_positions(data, path):
    """Show one row per flagged parent or runnable grasp proposal at first lift."""
    with (data / "programs.csv").open() as stream:
        programs = [
            p
            for p in csv.DictReader(stream)
            if p["flagged"] == "1" and p["phase"] in ("parent", "grasp")
        ]
    positions = defaultdict(list)
    with (data / "trials.csv").open() as stream:
        for t in csv.DictReader(stream):
            if t["fraction"]:
                positions[t["job"], t["index"]].append(float(t["fraction"]))
    height = len(programs) + 2.65
    fig = Figure(figsize=(WIDTH, 0.245 * height))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 100), ylim=(-0.7, height - 0.7))
    ax.set_axis_off()

    def label(x, y, t, *, color=INK, bold=False, align="center"):
        ax.text(
            x,
            y,
            t,
            fontsize=8.2,
            weight="bold" if bold else "normal",
            ha=align,
            va="center",
            color=color,
        )

    def scale(p):
        return 44 + 21 * p

    for a, b, color in ((-1, -0.4, "#e9effb"), (-0.4, 0.4, "#f1f5f7"), (0.4, 1, "#fdeade")):
        ax.add_patch(
            Rectangle(
                (scale(a), -0.46),
                scale(b) - scale(a),
                len(programs),
                facecolor=color,
                edgecolor="none",
            )
        )

    for x, name in (
        (4, "Search"),
        (13.5, "Program"),
        (73, "Median"),
        (84.5, "Contact"),
        (95.5, "Closer"),
    ):
        label(x, height - 2.23, name, bold=True)
    label(28.5, height - 1.11, "White end", color=BLUE, bold=True)
    label(44, height - 1.11, "Tool position", bold=True)
    label(59.5, height - 1.11, "Orange tip", color=RUST, bold=True)
    for p in (-0.75, -0.4, 0, 0.4, 0.75):
        x = scale(p)
        label(
            x,
            height - 2.23,
            f"{p:+.0%}".replace("-", "−") if p else "0",
            color=BLUE if p == -0.75 else SLATE,
            bold=p == -0.75,
        )
        ax.plot(
            [x, x],
            [-0.46, len(programs) - 0.46],
            lw=0.85 if p == -0.75 else 0.5,
            color=BLUE if p == -0.75 else "#9babb4",
            linestyle="-" if p == 0 else (0, (2, 3)),
        )

    ordinals = Counter()
    for i, r in enumerate(programs):
        job = r["job"]
        y = len(programs) - i - 1
        if r["phase"] == "parent":
            if i:
                ax.plot((0, 100), (y + 0.5,) * 2, color="#c4d2da", lw=0.8)
            label(4, y, job.split("/")[1], bold=True)
            label(13.5, y, "Original")
        else:
            ordinals[job] += 1
            label(13.5, y, f"Grasp {ordinals[job]}", color=SLATE)
            label(84.5, y, f"+{r['camera_added']} / −{r['camera_removed']}")
            label(95.5, y, f"{r['closer']}/{r['complete_pairs']}")
        values = positions[job, r["index"]]
        if len(values) != int(r["lifts"]) or any(abs(v) > 1 for v in values):
            raise ValueError(f"Inconsistent recorded grip coordinates for {job}")
        if not values:
            label(43, y, "No lift")
            continue
        mid = float(r["fraction"])
        if mid != median(values):
            raise ValueError("Median grip position differs from recorded lifts")
        color = {"white": BLUE, "orange": RUST, "middle": INK}[r["region"]]
        ax.plot(
            [scale(min(values)), scale(max(values))],
            [y, y],
            color=color,
            lw=1.6,
            marker="|",
            ms=5,
            solid_capstyle="round",
        )
        ax.scatter(
            [scale(mid)],
            [y],
            s=22,
            marker="D",
            edgecolors="white",
            linewidths=0.55,
            color=color,
            zorder=4,
        )
        label(73, y, f"{mid:+.1%}".replace("-", "−"), color=color, bold=True)
    fig.savefig(path)


def transfer_results(data, path):
    """Show every frozen source choice and its paired gain or loss per layout."""
    with (data / "leaders.csv").open() as stream:
        leaders = {(int(r["seed"]), r["role"]): r for r in csv.DictReader(stream)}
    with (data / "episodes.csv").open() as stream:
        trials = {(r["program"], int(r["scene"])): r["success"] for r in csv.DictReader(stream)}
    scenes = sorted({scene for _, scene in trials})
    seeds = sorted({s for s, _ in leaders})
    if len(scenes) != 104 or len(seeds) != 24 or len(leaders) != 72:
        raise ValueError("Check transfer design")
    fig = Figure(figsize=(WIDTH, 5.25))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(-68, 106), ylim=(-2, 27))
    ax.set_axis_off()

    def label(x, y, t, *, color=INK, bold=False, size=8.2):
        ax.text(
            x,
            y,
            t,
            color=color,
            fontsize=size,
            ha="center",
            va="center",
            weight="bold" if bold else "normal",
        )

    colors = {
        "Gained": TEAL,
        "Lost": RUST,
        "Retained": BLUE,
        "Neither": "#e7edf1",
        "Missing": "#7d7589",
    }
    for x, name in zip(
        (-60, -46, -31, -18, -6), ("Search", "Founder", "Selected", "Final", "Net"), strict=True
    ):
        label(x, 24.4, name, bold=True, size=7.8)
    label(51, 26.24, "Layout outcomes for final versus founder", bold=True)
    legend = list(colors)
    if all(t for t in trials.values()):
        legend.remove("Missing")
    dx = 104 / len(legend)
    for i, name in enumerate(legend):
        x = (i + 0.5) * dx
        ax.add_patch(
            Rectangle((x - 9.4, 24.67), 2.6, 0.57, facecolor=colors[name], edgecolor="none")
        )
        label(x + 1.6, 24.95, name, size=7.65)
    for i, seed in enumerate(seeds):
        y = 23 - i
        if not i % 2:
            ax.add_patch(Rectangle((-66, y - 0.47), 65, 0.94, fc="#f1f5f7", ec="none"))
        label(-60, y, seed, bold=True)
        a, b, c = (leaders[seed, r] for r in ("founder", "selected", "final"))
        for x, r in zip((-46, -31, -18), (a, b, c), strict=True):
            n = int(r["successes"])
            suffix = "*" if r["assigned"] != r["executed"] else ""
            label(x, y, f"{n}{suffix}", bold=n != 0, color=INK if n else SLATE)
        net = int(c["successes"]) - int(a["successes"])
        label(
            -6,
            y,
            f"{net:+}".replace("-", "−") if net else "0",
            color=TEAL if net > 0 else RUST if net < 0 else SLATE,
            bold=net != 0,
        )
        for j, s in enumerate(scenes):
            pair = trials[a["program"], s], trials[c["program"], s]
            name = {
                ("0", "0"): "Neither",
                ("1", "0"): "Lost",
                ("0", "1"): "Gained",
                ("1", "1"): "Retained",
            }.get(pair, "Missing")
            ax.add_patch(
                Rectangle((j, y - 0.405), 0.954, 0.81, facecolor=colors[name], edgecolor="none")
            )
    for s in (16, 32, 48, 64, 80, 96, 112, 127):
        x = scenes.index(s) + 0.45
        ax.plot([x, x], [-0.65, -0.45], color=SLATE, lw=0.6)
        label(x, -1.23, s, size=7.6, color=SLATE)
    fig.savefig(path)


def draw(data, output):
    with mpl.rc_context({"pdf.fonttype": 42, "font.family": "DejaVu Sans"}):
        pipeline(output / "pipeline.pdf")
        curves(data, output / "curves.pdf")
        edits(data, output / "edits.pdf")
        opening(data, output)
        autonomous(data / "discovery", output / "autonomous.pdf")
        discoveries(data / "discovery", output / "discoveries.pdf")
        same_layout(data / "discovery" / "insertions", output / "recoveries.pdf")
        assembly(data / "discovery", output / "assembly.pdf")
        assembly_fit(data / "discovery", output / "assembly-fit.pdf")
        paired_progress(data / "discovery" / "paired", output / "paired-progress.pdf")
        grip_positions(data / "discovery" / "grips", output / "grips.pdf")
        transfer_results(data / "transfer", output / "transfer.pdf")
        comparison = json.loads((data / "peg-adaptive-paired.json").read_text())
        differences(
            comparison,
            output / "differences.pdf",
            focal="adaptive",
            controls=("random", "clearance"),
        )
