"""Figures for the joint search report. No smoothing or fitted trajectories."""

from hashlib import sha256

import imageio_ffmpeg
import numpy as np
from matplotlib.figure import Figure
from matplotlib.patches import FancyBboxPatch, Rectangle
from matplotlib.ticker import PercentFormatter

from wrist.figures import INK, LINE, SLATE, WIDTH

from . import summary
from .policy import require

TEAL, RUST, BLUE = "#006858", "#a13e1d", "#25558b"
PALE, MINT, SAND = "#edf2f1", "#def2e9", "#fff1df"
METHODS = [
    ("joint", "Joint", TEAL, "o", "-"),
    ("staged", "One stage", RUST, "s", "--"),
    ("blind", "Numerical", BLUE, "^", ":"),
]


def pipeline():
    """Separate the two experimental endpoints and show the shared choices."""
    fig = Figure(figsize=(WIDTH, 2.14))
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 484), ylim=(154, 0))
    ax.axis("off")

    def box(x, y, w, h, top, second, face=PALE, ink=INK):
        ax.add_patch(
            FancyBboxPatch(
                (x, y), w, h, boxstyle="round,pad=0,rounding_size=2", facecolor=face, linewidth=0
            )
        )
        ax.text(
            x + w / 2, y + h / 2 - 5, top, ha="center", va="center", fontweight="bold", color=ink
        )
        ax.text(x + w / 2, y + h / 2 + 5, second, ha="center", va="center", fontsize=7.1)

    def arrow(a, b, y):
        ax.annotate(
            "",
            xy=(b - 1, y),
            xytext=(a + 1, y),
            arrowprops={"arrowstyle": "-|>", "shrinkA": 0, "shrinkB": 0, "lw": 0.9, "color": SLATE},
        )

    ax.text(0, 8, "A   Compare search methods", fontweight="bold", fontsize=8.3)
    ax.text(484, 8, "10 groups  ×  3 methods  ×  400 attempts", ha="right", color=SLATE)
    box(0, 16, 96, 32, "DeepSeek", "3 shared proposals", MINT, TEAL)
    box(0, 52, 96, 28, "Numerical prior", "3 random samples")
    box(114, 16, 113, 32, "Joint or one stage", "Same 3 full strategies", MINT, TEAL)
    box(114, 52, 113, 28, "Numerical only", "Joint mutations")
    arrow(96, 114, 32)
    arrow(96, 114, 66)
    ax.plot([227, 234, 234, 227], [32, 32, 66, 66], lw=0.9, color=SLATE)
    arrow(233, 247, 49)
    box(247, 24, 109, 50, "Choose one per run", "19 × 16, then 3 × 32")
    arrow(356, 373, 49)
    box(373, 24, 111, 50, "30 test programs", "128 shared layouts", SAND, RUST)
    ax.axhline(89, color=LINE, lw=0.8)
    ax.text(
        0, 103, "B   Select one controller with extra attempts", fontweight="bold", fontsize=8.3
    )
    ax.text(484, 103, "Lock the choice before either test", ha="right", color=SLATE)
    box(0, 112, 96, 39, "10 joint choices", "Plus the prior policy", MINT, TEAL)
    box(114, 112, 113, 39, "4 new proposals", "51 policies × 32 layouts")
    box(247, 112, 109, 39, "9 challengers + prior", "64 new layouts each")
    box(373, 112, 111, 39, "1 test challenger", "512 paired layouts", SAND, RUST)
    for a, b in [(96, 114), (227, 247), (356, 373)]:
        arrow(a, b, 131)
    return fig


def grid(ax):
    ax.tick_params(axis="both", length=0, labelsize=7.1, pad=4, colors=SLATE)
    ax.grid(axis="y", lw=0.58, color=LINE)
    ax.set_ylim(-0.023, 1.03)
    ax.set_yticks(np.arange(5) / 4)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))


def search(methods):
    fig = Figure(figsize=(WIDTH, 2.64))
    a = fig.add_axes((0.069, 0.26, 0.4, 0.59))
    b = fig.add_axes((0.57, 0.26, 0.417, 0.59))
    for ax, title in [
        (a, "A   Best so far on screening layouts"),
        (b, "B   Winners on 128 new layouts"),
    ]:
        grid(ax)
        ax.set_title(title, loc="left", fontsize=8.1, fontweight="bold", pad=8)
    budget = 16 * np.arange(1, 20)
    a.set_xlim(budget[0] - 7, budget[-1] + 7)
    a.set_xticks(budget[::3])
    a.set_xlabel("Assigned screening attempts per search")
    b.set_xlim(0.43, 10.57)
    b.set_xticks(range(1, 11))
    b.set_xlabel("Search group")
    b.spines["bottom"].set_visible(False)
    a.spines["bottom"].set_visible(False)
    for i in (3, 6, 9):
        a.axvline(budget[i] + 8, color=LINE, ls="--", lw=0.62)
    series = []
    for i, (m, label, color, marker, style) in enumerate(METHODS):
        info = methods[m]
        (line,) = a.plot(
            budget,
            np.array(info["screen_front"]) / 160,
            color=color,
            linestyle=style,
            linewidth=1.35,
            marker=marker,
            ms=3.0,
            markevery=3,
            label=label,
            alpha=0.94,
        )
        series.append(line)
        b.scatter(
            np.arange(1, 11) + (i - 1) * 0.201,
            np.array(info["per_group"]) / 128,
            s=17,
            marker=marker,
            c=color,
            linewidths=0.35,
            edgecolors="white",
            zorder=4,
        )
    fig.legend(
        handles=series,
        loc="lower center",
        frameon=False,
        ncol=3,
        fontsize=7.5,
        bbox_to_anchor=(0.5, -0.001),
    )
    return fig


def ablations(data):
    fig = Figure(figsize=(WIDTH, 2.78))
    ax = fig.add_axes((0.328, 0.155, 0.486, 0.713))
    labels = [
        ("incumbent", "Prior controller"),
        ("incumbent_rescue", "Prior with recovery"),
        ("start_approach", "Initial approach"),
        ("start_grasp", "Initial grasp"),
        ("no_refit", "No wrist refit"),
        ("start_grasp_no_refit", "Initial grasp, no fit"),
        ("no_rescue", "No recovery"),
    ]
    delta = data["contrasts"]["selected_minus"]
    ax.set_ylim(len(labels) - 0.5, -0.5)
    ax.set_yticks([])
    ax.tick_params(length=0, pad=4, labelsize=6.9, colors=SLATE)
    ax.grid(axis="x", lw=0.48, color=LINE)
    ax.axvline(0, color=SLATE, lw=0.95, ls=(0, (2, 2)))
    ax.set_xlabel("Selected minus reference (percentage points)", fontsize=7, labelpad=1.7)
    ax.spines["bottom"].set_visible(False)
    lower = 100 * min(delta[k]["interval"][0] for k, _ in labels)
    upper = 100 * max(delta[k]["interval"][1] for k, _ in labels)
    ax.set_xlim(min(-6, lower - 3), max(6, upper + 3))

    def title(x, text, align):
        fig.text(x, 0.921, text, ha=align, va="center", fontweight="bold", fontsize=7.45)

    title(0.003, "Reference", "left")
    title(0.296, "Wins", "right")
    title(0.57, "Paired change and 95% interval", "center")
    title(0.895, "Gain", "right")
    title(0.998, "Loss", "right")
    for j, (k, label) in enumerate(labels):
        y = 0.155 + 0.713 * (1 - (j + 0.5) / len(labels))
        r = delta[k]
        value = r["delta"] / r["n"] * 100
        low, high = np.asarray(r["interval"]) * 100
        color = TEAL if low > 0 else RUST if high < 0 else INK
        if j % 2 == 0:
            ax.axhspan(j - 0.5, j + 0.5, facecolor="#f4f6f5", zorder=-1)
        fig.text(0.003, y, label, va="center", fontsize=7.1)
        fig.text(0.296, y, str(data["policies"][k]["wins"]), ha="right", va="center")
        ax.plot([low, high], [j, j], lw=1.6, color=color, solid_capstyle="round")
        ax.plot(value, j, marker="o", ms=4.2, mec="white", mew=0.35, mfc=color)
        fig.text(0.895, y, str(r["gains"]), ha="right", va="center", color=TEAL)
        fig.text(0.998, y, str(r["losses"]), ha="right", va="center", color=RUST)
    return fig


def examples(videos):
    pairs = videos["pairs"]
    # Prefer opposite changes relative to the prior policy, in panel order.
    lookup = {p["tag"]: p for p in pairs}
    return [lookup[t] for t in ("gain", "loss", "miss", "agree", "refit", "grasp") if t in lookup][
        :2
    ]


def traces(videos):
    choices = examples(videos)
    selected = len(choices)
    fig = Figure(figsize=(WIDTH, 2.48))
    for i, item in enumerate(choices):
        ax = fig.add_axes((0.083 + 0.493 * i, 0.25, 0.399 if selected > 1 else 0.82, 0.58))
        ax.set_title(
            f"{'AB'[i]}   Layout {item['layout']}",
            loc="left",
            fontsize=8.2,
            fontweight="bold",
            pad=9,
        )
        ax.tick_params(length=0, pad=4, labelsize=6.9, colors=SLATE)
        ax.grid(axis="y", lw=0.5, color=LINE)
        if i == 0:
            ax.set_ylabel("Remaining distance (mm)")
        ax.set(xlim=(0, 103), xlabel="Command")
        ax.set_xticks([0, 20, 40, 60, 80, 100])
        if item["first_change"]:
            ax.axvline(item["first_change"], lw=0.85, color=SLATE, linestyle=(0, (3, 3)))
        for j, key in enumerate(item["files"]):
            trial = videos["videos"][key]
            label = summary.LABEL[trial["name"]].replace("Selected challenger", "Selected")
            gap = trial["gap_mm"]
            color = [RUST, TEAL][j]
            ax.plot(range(1, len(gap) + 1), gap, color=color, lw=1.4, ls=["-", "--"][j])
            ax.plot(len(gap), gap[-1], marker=["s", "o"][j], ms=3.8, mfc=color, mew=0)
            fig.text(
                0.083 + 0.493 * i + 0.202 * j,
                0.949,
                label,
                fontsize=7.0,
                fontweight="bold",
                color=color,
            )
        ax.set_ylim(bottom=-12)
    return fig


def decisions(videos, timing):
    """First paired gain and loss. Keep sensor estimates apart from physical distance."""
    examples = {p["tag"]: p for p in videos["pairs"]}
    columns = []
    for kind in ("gain", "loss"):
        case = examples[f"pace-drive-{kind}"]
        row = timing["decisions"][case["seed"]]
        clips = [videos["videos"][key] for key in case["files"]]
        require(
            [v["name"] for v in clips] == ["pace_parent", "pace_learned"]
            and clips[1]["episode"] == row["episode"]
            and row["drive"] == row["readings"][-1]["command"],
            "timing figure replays",
        )
        readings = [row["before_mm"]] + [item["error_mm"] for item in row["readings"]]
        columns.append((case["layout"], row["drive"], clips, [max(map(abs, v)) for v in readings]))
    fig = Figure(figsize=(WIDTH, 3.74))
    for j, (layout, drive, clips, offsets) in enumerate(columns):
        x = 0.081 + j * 0.493
        top = fig.add_axes((x, 0.59, 0.407, 0.294))
        ax = fig.add_axes((x, 0.12, 0.407, 0.304))
        title = "Gain" if j == 0 else "Loss"
        fig.text(
            x, 0.948, f"{'AB'[j]}   {title} on layout {layout}", fontsize=8.2, fontweight="bold"
        )
        for area in (top, ax):
            area.tick_params(length=0, pad=4, labelsize=6.9, colors=SLATE)
            area.set_axisbelow(True)
            area.grid(axis="y", lw=0.5, color=LINE)
        if j == 0:
            top.set_ylabel("Estimated offset (mm)")
            ax.set_ylabel("Remaining distance (mm)")
        top.set(ylim=(0, 31), yticks=(0, 10, 20, 30))
        at = np.arange(len(offsets))
        top.set_xlim(-0.56, len(at) - 0.44)
        top.set_xticks(at, ["Initial", *[str(n) for n in range(82, drive)], f"{drive} push"])
        top.bar(at, offsets, color=[BLUE] + [SLATE] * (len(at) - 2) + [TEAL], width=0.53)
        for k, value in enumerate(offsets):
            top.text(
                k,
                max(value, 8.1) + 0.9,
                f"{value:.1f}",
                va="bottom",
                ha="center",
                color=INK,
                fontsize=7,
            )
        # The initial trigger and subsequent stop tolerance use different targets.
        spec = timing["report"]["choice"]["learned"]["pace"]
        top.hlines(spec["trigger"], -0.5, 0.5, color=RUST, lw=1.2, ls="--")
        top.hlines(spec["tolerance10"] / 10, 0.5, len(at) - 0.5, color=RUST, lw=1.2, ls="--")
        ax.set(xlim=(80.5, 100.6), ylim=(-8, 168), xlabel="Command")
        ax.set_xticks((81, 85, 90, 95, 100))
        ax.set_yticks((0, 50, 100, 150))
        ax.axvline(drive, color=SLATE, lw=0.9, ls=":")
        for k, trial in enumerate(clips):
            gap = trial["gap_mm"][80:]
            color = (RUST, TEAL)[k]
            ax.plot(range(81, trial["steps"] + 1), gap, color=color, lw=1.4, ls=("-", "--")[k])
            ax.plot(trial["steps"], gap[-1], color=color, marker=("s", "o")[k], ms=4, mew=0)
            label = ("Parent", "Learned")[k]
            end = "win" if trial["outcome"] == "success" else "miss"
            fig.text(
                x + k * 0.195,
                0.46,
                f"{label}  ·  {end} at {trial['steps']}",
                fontsize=6.9,
                fontweight="bold",
                color=color,
            )
    return fig


def endpoint(path, record):
    """Decode the actual final frame and check the movie length and identity."""
    require(sha256(path.read_bytes()).hexdigest() == record["sha256"], "frame source")
    frames = imageio_ffmpeg.read_frames(str(path), input_params=["-threads", "1"])
    w, h = next(frames)["size"]
    total = 0
    last = None
    for frame in frames:
        total += 1
        last = frame
    require(last is not None and total == record["steps"] + 1, "ending frame")
    return np.frombuffer(last, dtype=np.uint8).reshape((h, w, 3))


def endings(videos, folder):
    fig = Figure(figsize=(WIDTH, 4.99))
    for i, pair in enumerate(examples(videos)):
        for j, key in enumerate(pair["files"]):
            trial = videos["videos"][key]
            x = 0.002 + i * 0.509
            y = 0.505 - j * 0.5
            ax = fig.add_axes((x, y, 0.489, 0.44))
            ax.axis("off")
            ax.imshow(endpoint(folder / key, trial), interpolation="none")
            title = summary.LABEL[trial["name"]].replace("Selected challenger", "Selected")
            text = f"{'AB'[i]}   {title}"
            outcome = "Inserted" if trial["outcome"] == "success" else "Missed"
            fig.text(x, y + 0.462, text, fontsize=8, fontweight="bold", color=[RUST, TEAL][j])
            fig.text(
                x + 0.487, y + 0.462, f"{outcome} at {trial['steps']}", fontsize=7.6, ha="right"
            )
    return fig


def opening_examples(rays):
    """Take the first win by each kind of estimator and the first miss."""
    examples = {}
    for row in rays:
        category = "miss"
        if row["repaired"] == "W":
            category = "retry" if row["method"] in ("full", "square") else "geometry"
        examples.setdefault(category, row)
    return [examples[k] for k in ("retry", "geometry", "miss") if k in examples]


def opening(rays):
    """Plot the camera rays available to the estimator in the plane of the fixture."""
    methods = {
        "full": "Four edges",
        "square": "Lower edge",
        "center": "Visible center",
        "edges": "Edge transitions",
        "bounds": "Center bounds",
        "votes": "Square votes",
        "none": "No target",
    }
    fig = Figure(figsize=(WIDTH, 2.15))
    cases = opening_examples(rays)
    if not cases:
        fig.text(0.5, 0.5, "No test layout required a repair.", ha="center")
    for i, row in enumerate(cases):
        x = 0.02 + (i + (3 - len(cases)) / 2) / 3
        ax = fig.add_axes((x, 0.098, 0.292, 0.751))
        ax.set_aspect("equal", adjustable="box")
        ax.axis("off")
        single = row["method"] in ("square", "full")
        frames = row["frames"][-1:] if single else row["frames"]
        label = f"Frame {frames[0]['step']}" if single else f"{len(frames)} images"
        center = np.asarray(row["center"])
        limit = row["half_view"]
        ax.set(xlim=(-limit, limit), ylim=(-limit, limit))
        ax.add_patch(Rectangle((-limit, -limit), 2 * limit, 2 * limit, color="#f4f6f5"))
        for key, color, size in (("surface", "#84949a", 0.9), ("passing", "#ae400d", 1.6)):
            observed = [v for frame in frames for v in frame[key]]
            points = np.reshape(observed, (-1, 2)) / 10 - center
            ax.scatter(*points.T, s=size, marker="o", c=color, linewidths=0)
        if row["aim"] is not None:
            target = np.asarray(row["aim"]) - center
            radius = row["radius"]
            ax.add_patch(
                Rectangle(target - radius, 2 * radius, 2 * radius, fill=False, lw=1.1, ec=TEAL)
            )
            ax.plot(*target, "+", markersize=7, markeredgewidth=1.3, color=TEAL)
        win = row["repaired"] == "W"
        fig.text(x, 0.913, f"Layout {row['layout']}", fontsize=8.2, fontweight="bold")
        fig.text(
            x + 0.29,
            0.913,
            "Inserted" if win else "Missed",
            ha="right",
            fontsize=7.6,
            color=TEAL if win else RUST,
        )
        fig.text(
            x + 0.146,
            0.017,
            f"{methods[row['method']]}   /   {label}",
            ha="center",
            fontsize=7.25,
        )
        left, low = -0.94 * limit, -0.92 * limit
        ax.plot([left, left + 20], [low, low], lw=3, color="white", solid_capstyle="butt")
        ax.plot([left, left + 20], [low, low], lw=1.4, color=INK, solid_capstyle="butt")
    return fig


def alignment(bands):
    """Keep the sizes of the error groups and both directions of change visible."""
    require(len(bands) > 0 and all(b["layouts"] > 0 for b in bands), "alignment groups")
    fig = Figure(figsize=(WIDTH, 0.6 + 0.25 * len(bands)))
    left, width, bottom, height = 0.327, 0.373, 0.18, 0.648
    ax = fig.add_axes((left, bottom, width, height))
    ax.set(xlim=(-0.035, 1.035), ylim=(len(bands) - 0.5, -0.5))
    ax.set_yticks([])
    ax.set_xticks(np.arange(5) / 4)
    ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.grid(axis="x", lw=0.52, color=LINE)
    ax.tick_params(length=0, pad=3, labelsize=7.1, colors=SLATE)
    ax.spines["bottom"].set_visible(False)
    columns = [
        (0.003, "Tip offset", INK),
        (0.255, "Layouts", INK),
        (0.78, "Parent", BLUE),
        (0.873, "Learned", TEAL),
        (0.935, "Gain", TEAL),
        (0.998, "Loss", RUST),
    ]
    for i, (x, label, color) in enumerate(columns):
        fig.text(
            x,
            0.923,
            label,
            va="center",
            ha="right" if i else "left",
            fontsize=7.2,
            fontweight="bold",
            color=color,
        )
    fig.text(
        left + width / 2,
        0.923,
        "Insertion rate",
        ha="center",
        va="center",
        fontsize=7.2,
        fontweight="bold",
    )
    for j, b in enumerate(bands):
        require(b["learned"] - b["parent"] == b["gains"] - b["losses"], "timing changes")
        n = b["layouts"]
        y = bottom + height * (1 - (j + 0.5) / len(bands))
        for i, (x, _, color) in enumerate(columns):
            name = ("band", "layouts", "parent", "learned", "gains", "losses")[i]
            fig.text(
                x,
                y,
                str(b[name]),
                ha="right" if i else "left",
                va="center",
                fontsize=7.1,
                color=color,
            )
        if j % 2 == 0:
            ax.axhspan(j - 0.5, j + 0.5, facecolor="#f4f6f5", zorder=-1)
        a, c = b["parent"] / n, b["learned"] / n
        ax.plot([a, c], [j, j], lw=1.55, color=SLATE)
        ax.plot(a, j, marker="s", ms=5.1, mfc="white", mec=BLUE, mew=0.95)
        ax.plot(c, j, marker="o", ms=3.7, mfc=TEAL, mec="white", mew=0.36)
    return fig
