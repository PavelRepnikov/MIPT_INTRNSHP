"""Paper figures for the paired searches. Each mark is computed from the released tables."""

from pathlib import Path

import imageio_ffmpeg
import numpy as np
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Patch, Rectangle

from discovery.design import check
from wrist.figures import INK, SLATE, WIDTH

from . import journal

REPORT = "#355ea9"
LESSON = "#007560"
PALE = "#e4ece9"
LINE = "#c8d6d3"
RUST = "#b84921"
ARMS = {"report": ("Facts", REPORT, "s"), "lesson": ("Hypotheses", LESSON, "o")}
TASKS = {"peg": "Peg insertion", "assembly": "Assembly D2"}


def pipeline():
    fig = Figure(figsize=(WIDTH, 2.0))
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 1), ylim=(0, 1))
    ax.set_axis_off()

    def node(x, y, w, title, body, color=INK, face="#ecf1f0"):
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                0.235,
                boxstyle="round,pad=0.005,rounding_size=0.018",
                linewidth=0.6,
                edgecolor=face,
                facecolor=face,
            )
        )
        ax.text(
            x + w / 2,
            y + 0.151,
            title,
            weight="bold",
            ha="center",
            va="center",
            color=color,
            size=7.6,
        )
        ax.text(x + w / 2, y + 0.058, body, ha="center", va="center", color=color, size=7.0)

    def arrow(a, b, color=SLATE):
        ax.annotate(
            "",
            xy=b,
            xytext=a,
            arrowprops={
                "arrowstyle": "-|>",
                "color": color,
                "lw": 0.9,
                "shrinkA": 1,
                "shrinkB": 0,
                "mutation_scale": 8,
            },
        )

    ax.text(0.005, 0.94, "A   Construct two views of the same evidence", size=8, weight=700)
    ax.text(0.995, 0.94, "6 editorial calls", ha="right", color=SLATE)
    node(0.008, 0.634, 0.203, "Kits archive", "10 training programs")
    node(0.256, 0.634, 0.209, "3 comparisons", "Win + limiting case")
    node(0.510, 0.634, 0.206, "DeepSeek × 2", "Propose, then review")
    node(0.761, 0.634, 0.229, "Equal tokens", "Same facts in both", INK, "#f7eddc")
    for x1, x2 in ((0.215, 0.25), (0.469, 0.504), (0.72, 0.755)):
        arrow((x1, 0.752), (x2, 0.752))
    ax.plot([0.005, 0.995], [0.574, 0.574], color=LINE, lw=0.7)
    ax.text(
        0.005,
        0.481,
        "B   Repeat the paired experiment on two tasks, three times",
        size=8,
        weight=700,
    )
    ax.text(0.995, 0.481, "54 coding calls", ha="right", color=SLATE)
    node(0.008, 0.116, 0.203, "Shared history", "3 coding calls")
    for y, arm in ((0.274, "report"), (0.074, "lesson")):
        label, color, _ = ARMS[arm]
        y += 0.05
        ax.add_patch(
            FancyBboxPatch(
                (0.29, y - 0.079),
                0.285,
                0.158,
                boxstyle="round,pad=0.005,rounding_size=.015",
                linewidth=0,
                facecolor="#e8eefb" if arm == "report" else "#e1f3ea",
            )
        )
        ax.text(
            0.432,
            y,
            label + "   /   3 more calls",
            va="center",
            ha="center",
            weight=700,
            color=color,
        )
        arrow((0.215, 0.224), (0.284, y), color)
        arrow((0.58, y), (0.638, 0.224), color)
    node(0.644, 0.116, 0.155, "Select", "16 starts")
    arrow((0.805, 0.233), (0.838, 0.233))
    node(0.845, 0.116, 0.146, "Test", "128 starts")
    return fig


def candidates(programs):
    """Two tasks with three searches each. A box contains all assigned versions."""
    fig = Figure(figsize=(WIDTH, 2.52))
    ax = fig.add_axes((0.015, 0.145, 0.97, 0.85), xlim=(-11.5, 65), ylim=(-0.24, 24.3))
    ax.set_axis_off()
    ids = {(int(r["repeat"]), r["id"]): r["training"].split() for r in programs}
    shades = {"S": LESSON, "E": RUST, "I": RUST, "M": PALE}
    for panel, (task, _label) in enumerate(TASKS.items()):
        for i in journal.REPEATS:
            y = 18.6 - 3.45 * (i - 1) - 10.85 * panel
            ax.text(
                -0.5,
                y + 1.31,
                ("Peg" if task == "peg" else "Assembly") + " " + str(i),
                ha="right",
                va="center",
                size=7.3,
            )
            for column in range(9):
                branch = ("prefix", "report", "lesson")[column // 3]
                turn = column + 1 if column < 3 else 4 + column % 3
                x = column * 7 + 0.9 * (column // 3)
                strings = ids[i, f"{task}-{branch}-{turn:02d}"]
                if not strings:
                    ax.plot([x + 0.35, x + 5.4], [y + 0.3, y + 2.35], lw=0.95, color=SLATE)
                    ax.plot([x + 0.35, x + 5.4], [y + 2.35, y + 0.3], lw=0.95, color=SLATE)
                for v, seq in enumerate(strings):
                    for j, token in enumerate(seq):
                        ax.add_patch(
                            Rectangle(
                                (x + j, y + 1.89 - 0.945 * v),
                                0.882,
                                0.82,
                                facecolor=shades[token],
                                linewidth=0,
                            )
                        )
    for j, (name, color) in enumerate(
        (("Three shared proposals", INK), ("Facts", REPORT), ("Hypotheses", LESSON))
    ):
        ax.text(9.9 + j * 21.9, 22.64, name, va="center", ha="center", weight=700, color=color)
    handles = [
        Patch(color=PALE, label="Miss"),
        Patch(color=LESSON, label="Completion"),
        Patch(color=RUST, label="Fault"),
        Line2D(
            [0],
            [0],
            color=SLATE,
            marker="x",
            markersize=6,
            linestyle="",
            label="No program admitted",
        ),
    ]
    fig.legend(
        handles=handles,
        ncol=4,
        frameon=False,
        loc="lower center",
        bbox_to_anchor=(0.5, -0.003),
        fontsize=7.25,
    )
    return fig


def curves(rows, key="call"):
    """Three separate searches per task. Never pool repeated scenes as independent tests."""
    check(key in ("call", "training_steps"), "search cost axis")
    fig = Figure(figsize=(WIDTH, 4.35))
    axes = fig.subplots(4, 3)
    fig.subplots_adjust(left=0.085, right=0.97, top=0.863, bottom=0.092, hspace=0.74, wspace=0.31)
    bank = {(int(r["repeat"]), r["task"], r["arm"], int(r["call"])): r for r in rows}
    for j, i in enumerate(journal.REPEATS):
        axes[0, j].set_title("Search " + str(i), weight=700, pad=7)
    for t, (task, _label) in enumerate(TASKS.items()):
        xmax = max(1, max(int(row[key]) for row in rows if row["task"] == task))
        for m, (metric, title) in enumerate(
            (("best_training", "Train / 6"), ("best_validation_posthoc", "Select / 16"))
        ):
            ymax = max(1, max(int(row[metric] or 0) for row in rows if row["task"] == task))
            for j, i in enumerate(journal.REPEATS):
                ax = axes[t * 2 + m, j]
                ax.set_ylim(-0.12 * ymax, 1.15 * ymax)
                ax.set_yticks(range(ymax + 1) if ymax <= 3 else sorted({0, round(ymax / 2), ymax}))
                ax.set_xlim((0.78 if key == "call" else -0.04 * xmax), xmax * 1.04)
                ax.tick_params(which="major", labelsize=6.9, length=0, pad=2.2, colors=SLATE)
                ax.grid(axis="y", color=LINE, linewidth=0.52)
                ax.spines["bottom"].set_visible(False)
                if key == "call":
                    ax.set_xticks(range(1, 7))
                else:
                    ax.set_xticks([0, xmax // 2, xmax], labels=["0", f"{xmax // 2:,}", f"{xmax:,}"])
                if not j:
                    prefix = "Peg" if task == "peg" else "Assembly"
                    ax.set_ylabel(prefix + "\n" + title, rotation=90, labelpad=4, fontsize=6.65)
                cut = int(bank[i, task, "report", 3][key])
                ax.axvline(cut, ls=(0, (2, 2)), lw=0.7, c=SLATE)
                for branch, (_name, color, mark) in {
                    **ARMS,
                    "prefix": ("Shared", INK, "o"),
                }.items():
                    group = [
                        bank[i, task, branch if branch != "prefix" else "report", k]
                        for k in (range(1, 4) if branch == "prefix" else range(3, 7))
                    ]
                    points = [(int(r[key]), int(r[metric])) for r in group if r[metric] != ""]
                    if not points:
                        continue
                    a, b = zip(*points, strict=True)
                    ax.step(
                        a,
                        b,
                        where="post",
                        color=color,
                        lw=1.6 if branch == "report" else 1.1,
                        ls="--" if branch == "lesson" else "-",
                    )
                    ax.scatter(
                        a,
                        b,
                        c=color,
                        marker=mark,
                        s=25 if branch == "report" else 12,
                        edgecolors="white",
                        linewidths=0.5,
                        zorder=4,
                    )
    handles = [
        Line2D(
            [], [], c=col, lw=1.45, ls="--" if arm == "lesson" else "-", marker=mk, ms=4, label=name
        )
        for arm, (name, col, mk) in {"shared": ("Shared", INK, "o"), **ARMS}.items()
    ]
    fig.legend(
        handles=handles,
        ncol=3,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.005),
        frameon=False,
        fontsize=7.8,
    )
    fig.text(
        0.53,
        0.008,
        "Coding calls along this branch"
        if key == "call"
        else "Training commands along this branch",
        ha="center",
        size=7.5,
        color=SLATE,
    )
    return fig


def landmarks(events, pairs):
    """Post-hoc native event flags. The rows are not mutually exclusive."""
    order = {
        "peg": [
            ("near", "Near peg"),
            ("grasped", "Grasped"),
            ("lifted", "Lifted"),
            ("entered", "Tip near entry"),
        ],
        "assembly": [
            ("piece_1_near", "Near insert"),
            ("piece_1_grasped", "Grasped"),
            ("piece_1_lifted", "Lifted"),
            ("first_piece_assembled", "Insert fitted"),
        ],
    }
    fig = Figure(figsize=(WIDTH, 2.38))
    axes = fig.subplots(1, 2)
    fig.subplots_adjust(left=0.128, right=0.965, top=0.75, bottom=0.158, wspace=0.50)
    for (task, label), ax in zip(TASKS.items(), axes, strict=True):
        ax.set_title(label, pad=6, weight=700)
        ax.set_xlim(0, 464)
        ax.set_ylim(-0.5, 4.52)
        ax.set_yticks(range(4, -1, -1), labels=[n for _, n in order[task]] + ["Completed"])
        ax.tick_params(length=0, pad=2, labelsize=7.1, colors=SLATE)
        ax.set_xticks([0, 96, 192, 288, 384])
        ax.spines["bottom"].set_visible(False)
        ax.grid(axis="x", c=LINE, lw=0.5)
        for side, (arm, (_, color, _mark)) in enumerate(ARMS.items()):
            selected = [r for r in events if r["task"] == task and r["arm"] == arm]
            counts = []
            for kind, _ in order[task]:
                group = [v for v in selected if v["event"] == kind]
                check(sum(int(v["n"]) for v in group) == 384, "three test panels")
                counts.append(sum(int(v["ever"]) for v in group))
            counts.append(sum(int(v[arm + "_wins"]) for v in pairs if v["task"] == task))
            for j, total in enumerate(counts):
                y = 4 - j + 0.18 - 0.36 * side
                ax.barh([y], [total], height=0.29, color=color)
                ax.text(total + 7, y, str(total), va="center", size=6.9, color=color)
    fig.legend(
        handles=[Patch(color=c, label=a) for a, c, _ in ARMS.values()],
        ncol=2,
        frameon=False,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.015),
    )
    fig.text(
        0.53,
        0.012,
        "Assignments with at least one observation, out of 384 per arm and task",
        size=7.2,
        color=SLATE,
        ha="center",
    )
    return fig


def spectator(case, ticks, folder):
    """Read verified spectator frames. The two robot cameras remain in the full video."""
    stream = imageio_ffmpeg.read_frames(
        str(Path(folder) / (case["name"] + ".mp4")), pix_fmt="rgb24"
    )
    header = next(stream)
    w, h = header["size"]
    check((w, h) == (768, 512), "movie resolution")
    images = {}
    count = 0
    for t, frame in enumerate(stream):
        if t in ticks:
            images[t] = np.frombuffer(frame, dtype=np.uint8).reshape((h, w, 3))[:, :h, :]
        count += 1
    check(count == case["steps"] + 1 and set(images) == set(ticks), "movie frame identity")
    return [images[t] for t in ticks]


def example(movies, folder):
    """The first recorded success and its matching first miss in the training panels."""
    cases = next(g["clips"] for g in movies["groups"] if g["kind"] == "training")
    check(
        len(cases) == 2
        and cases[0]["version"] == cases[1]["version"]
        and cases[0]["outcome"] == "success",
        "first success and one miss",
    )
    meta = {x["record"]: x for x in movies["movies"]}
    left = meta[cases[0]["record"]]
    ticks = [0, left["milestones"]["first_piece_assembled"], left["milestones"]["piece_2_lifted"]]
    fig = Figure(figsize=(WIDTH, 3.10))
    grid = fig.subplots(2, 4, gridspec_kw={"hspace": 0.12, "wspace": 0.045})
    fig.subplots_adjust(left=0.15, right=0.993, bottom=0.064, top=0.90)
    for j, (case, label) in enumerate(zip(cases, ("Success", "Miss"), strict=True)):
        ep = meta[case["record"]]
        moments = [min(t, ep["steps"]) for t in ticks] + [ep["steps"]]
        for k, img in enumerate(spectator(ep, moments, folder)):
            ax = grid[j, k]
            ax.imshow(img, interpolation="antialiased")
            ax.set_axis_off()
            if j == 0:
                ax.set_title(
                    ["Start", f"Step {ticks[1]}", f"Step {ticks[2]}", "Final frame"][k],
                    size=7.4,
                    weight=700,
                    pad=4,
                )
            if k == 0:
                ax.text(
                    -0.09,
                    0.57,
                    label,
                    transform=ax.transAxes,
                    size=8.2,
                    weight=700,
                    ha="right",
                    color=LESSON if not j else RUST,
                )
                ax.text(
                    -0.09,
                    0.41,
                    f"Scene {case['index']}",
                    transform=ax.transAxes,
                    size=7.3,
                    ha="right",
                    color=SLATE,
                )
            if k == 3:
                ax.text(
                    0.95,
                    0.06,
                    str(ep["steps"]),
                    transform=ax.transAxes,
                    size=7.1,
                    color="white",
                    ha="right",
                    bbox={"facecolor": INK, "edgecolor": "none", "pad": 1.8, "alpha": 0.86},
                )
    return fig


def movement(movies, audit):
    """A claim about grasp height, compared with what actually ran on the first shared change."""
    case = next(g for g in movies["groups"] if g["kind"] == "switch_changed")
    a, b = case["clips"]
    check(
        a["repeat"] == b["repeat"] == 2
        and a["version"] == "peg-lesson-04.0"
        and b["version"] == "peg-lesson-04.1",
        "first command contrast",
    )
    info = next(x for x in audit["paired"] if x["name"] == "peg-lesson-04" and x["repeat"] == 2)
    pair = info["pairs"][a["index"]]
    check(
        pair["records"] == [a["record"], b["record"]] and pair["same_commands_through_close"],
        "chosen two records",
    )
    meta = {x["record"]: x for x in movies["movies"]}
    close = pair["closes"][0]["step"]
    different = pair["first_difference"]
    fig = Figure(figsize=(WIDTH, 1.97))
    axes = fig.subplots(1, 2)
    fig.subplots_adjust(left=0.079, right=0.965, top=0.76, bottom=0.24, wspace=0.31)
    for ax, idx, label in zip(axes, (2, 1), ("Tool height (mm)", "Tool y (mm)"), strict=True):
        ax.set_ylabel(label)
        ax.set_xticks([0, 25, 50, 75, 100])
        ax.set_xlim(0, 100)
        ax.set_xlabel("Commands executed")
        ax.tick_params(length=0, labelsize=7, colors=SLATE, pad=2)
        ax.grid(axis="y", color=LINE, lw=0.45)
        for t, color in ((close, SLATE), (different, RUST)):
            ax.axvline(t, c=color, ls=(0, (2, 1.5)), lw=1)
        for k, c in enumerate((a, b)):
            data = np.array(meta[c["record"]]["hand"])
            ax.plot(data[:, idx], color=(REPORT, LESSON)[k], ls=("-", "--")[k], lw=(1.75, 1.25)[k])
    fig.legend(
        handles=[
            Line2D([], [], color=REPORT, label="V=0", lw=1.5),
            Line2D([], [], color=LESSON, label="V=1", lw=1.5, ls="--"),
            Line2D([], [], color=SLATE, label=f"Close signal, command {close}", lw=1, ls=":"),
            Line2D(
                [], [], color=RUST, label=f"First difference, command {different}", lw=1, ls=":"
            ),
        ],
        ncol=4,
        frameon=False,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.035),
        fontsize=7.2,
        handlelength=1.7,
    )
    return fig
