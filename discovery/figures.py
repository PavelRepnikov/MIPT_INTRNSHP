"""Figures for the autonomous discovery report, using only public evidence."""

import hashlib

import imageio_ffmpeg
import numpy as np
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Patch, Rectangle

from wrist.figures import INK, LINE, SLATE, WIDTH

from . import design as d

GREEN, BLUE, ORANGE = "#007862", "#3A5298", "#BC4B27"
DARK = "#23444F"
LABELS = {"peg": "Peg insertion", "kits": "Kits", "assembly": "Assembly D2", "hang": "ToolHang"}
MARKS = {"local": ("Local", BLUE, "s"), "transfer": ("Transfer", GREEN, "o")}
# Group by the first manipulated object. The last two columns have task-specific definitions.
FLAGS = {
    "peg": ("near", "grasped", "lifted", "entered", "Tip near opening"),
    "kits": ("near", "grasped", "lifted", "aligned", "Piece aligned"),
    "assembly": (
        "piece_1_near",
        "piece_1_grasped",
        "piece_1_lifted",
        "first_piece_assembled",
        "First insert fitted",
    ),
    "hang": ("frame_near", "frame_grasped", "frame_lifted", "assembled", "Frame assembled"),
}


def pipeline():
    fig = Figure(figsize=(WIDTH, 1.67))
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 1), ylim=(0, 1))
    ax.set_axis_off()

    def node(x, y, w, top, bottom, color=INK, face="#eef3f6"):
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                0.235,
                boxstyle="round,pad=0.005,rounding_size=0.018",
                edgecolor="none",
                facecolor=face,
            )
        )
        ax.text(x + w / 2, y + 0.155, top, color=color, ha="center", va="center", weight=700)
        ax.text(x + w / 2, y + 0.06, bottom, color=color, ha="center", va="center", size=6.9)

    def arrow(a, b, color=SLATE):
        ax.annotate(
            "",
            xy=b,
            xytext=a,
            arrowprops={
                "arrowstyle": "-|>",
                "color": color,
                "lw": 0.95,
                "shrinkA": 0,
                "shrinkB": 0,
                "mutation_scale": 7,
            },
        )

    ax.text(0.004, 0.925, "A   One experiment", weight=700)
    node(0.008, 0.6, 0.193, "DeepSeek", "Hypothesis + Python", GREEN, "#def2eb")
    node(0.244, 0.6, 0.204, "Isolated worker", "1–3 versions of act()")
    node(0.491, 0.6, 0.21, "Simulator", "6 matched starts")
    node(0.745, 0.6, 0.246, "Memory", "Trials, readings and code")
    for x, end in [(0.21, 0.236), (0.457, 0.482), (0.71, 0.736)]:
        arrow((x, 0.72), (end, 0.72))
    ax.plot([0.87, 0.87, 0.107], [0.595, 0.495, 0.495], color=GREEN, lw=0.9)
    arrow((0.107, 0.495), (0.107, 0.59), GREEN)
    ax.text(
        0.477,
        0.495,
        "Latest attempt, leader and public evidence for the next turn",
        ha="center",
        va="center",
        size=6.9,
        color=GREEN,
        backgroundcolor="white",
    )

    ax.text(0.004, 0.353, "B   Four tasks, each with a shared beginning", weight=700)
    node(0.008, 0.02, 0.193, "5 requests", "2 independent draws")
    ax.text(0.368, 0.202, "+5  Local history", ha="center", va="center", color=BLUE, weight=700)
    ax.text(
        0.368, 0.073, "+5  With peer reports", ha="center", va="center", color=GREEN, weight=700
    )
    for y, col in [(0.202, BLUE), (0.073, GREEN)]:
        arrow((0.212, 0.135), (0.254, y), col)
        arrow((0.486, y), (0.531, 0.135), col)
    node(0.541, 0.02, 0.216, "Select on 16 starts", "Freeze per pool")
    arrow((0.766, 0.135), (0.796, 0.135))
    node(0.804, 0.02, 0.187, "128 new starts", "Paired test")
    return fig


def curves(learning):
    fig = Figure(figsize=(WIDTH, 1.75))
    fig.subplots_adjust(left=0.055, right=0.989, top=0.78, bottom=0.31, wspace=0.24)
    axes = fig.subplots(1, 4)
    for i, (k, label) in enumerate(LABELS.items()):
        ax = axes[i]
        ax.axvspan(0.5, 5.5, color="#eaf0f3")
        ax.axvline(5.5, color=SLATE, lw=0.7, ls=":")
        ax.set(xlim=(0.5, 10.5), ylim=(-0.5, 6.5), yticks=[0, 2, 4, 6], xticks=[1, 3, 5, 7, 10])
        ax.set_title(label, fontsize=8, loc="left", weight=700)
        ax.grid(axis="y", color=LINE, linewidth=0.6)
        ax.tick_params(length=0, pad=2, labelleft=(i == 0))
        for arm, (_, color, marker) in MARKS.items():
            runs = [r for r in learning if r["task"] == k and r["arm"] == arm]
            x = [int(r["call"]) for r in runs]
            y = [int(r["best_training"]) for r in runs]
            d.check(x == list(range(1, 11)), "learning curve steps")
            ax.step(x, y, where="post", color=color, lw=1.6 if arm == "local" else 0.9)
            ax.plot(
                x,
                y,
                color=color,
                marker=marker,
                ls="",
                markersize=5 if arm == "local" else 2.4,
                mfc="white" if arm == "local" else color,
                mew=0.9,
            )
        lower = ax.secondary_xaxis(-0.2, functions=(lambda x: x * 18, lambda x: x / 18))
        lower.set_xticks([18, 90, 180])
        lower.spines["bottom"].set_visible(False)
        lower.tick_params(length=0, labelcolor=SLATE, labelsize=6.6, pad=1)
    axes[0].set_ylabel("Best wins out of 6", labelpad=3)
    fig.text(
        0.5,
        0.015,
        "Target requests (top) and allocated training trials (bottom)",
        size=7,
        ha="center",
        color=SLATE,
    )
    fig.legend(
        handles=[Patch(color="#eaf0f3", label="Shared history")]
        + [
            Line2D(
                [],
                [],
                color=col,
                marker=m,
                lw=1.2,
                label=name,
                markersize=4,
                mfc="white" if m == "s" else col,
            )
            for name, col, m in MARKS.values()
        ],
        loc="upper center",
        bbox_to_anchor=(0.5, 1.04),
        ncol=3,
        frameon=False,
        handlelength=1.5,
    )
    return fig


def lift(revisions, peg_history):
    """Full hand state and the sparse measurements in the first two running attempts."""
    fig = Figure(figsize=(WIDTH, 1.86))
    fig.subplots_adjust(left=0.067, right=0.983, top=0.72, bottom=0.22, wspace=0.31)
    axes = fig.subplots(1, 3)
    series = []
    for turn, color, line, name in [
        (2, "#7B4F95", "-", "C02.0 · First running program"),
        (3, "#AF4D17", "--", "C03.0 · Next program"),
    ]:
        family = f"peg-prefix-{turn:02d}"
        (clip,) = [c for c in revisions if c["version"] == family + ".0"]
        rows = np.asarray(clip["hand"])
        shown = np.array([s[:5] for s in peg_history[family]["versions"][0]["train"][0]["hand"]])
        d.check(clip["index"] == 0 and rows.shape == (101, 4), "paired hand trajectories")
        d.check(np.array_equal(rows[shown[:, 0]], shown[:, 1:]), "sampled hand states")
        series.append(Line2D([], [], color=color, ls=line, label=name))
        for ax, col in zip(axes, (2, 1, 3), strict=True):
            ax.plot(rows[:, col], color=color, lw=1.35, ls=line)
            ax.plot(
                shown[:, 0],
                shown[:, col + 1],
                ls="",
                marker="o",
                mec=color,
                mew=1,
                ms=5 if turn == 2 else 3,
                mfc="white" if turn == 2 else color,
                zorder=4,
            )
    series.append(
        Line2D([], [], ls="", marker="o", color=INK, mfc="white", ms=4, label="Hand samples")
    )
    for ax, title, bounds, ticks in zip(
        axes,
        ("Height Z", "Position Y", "Finger opening"),
        [(-20, 405), (-320, 70), (0, 92)],
        [[0, 100, 200, 300, 400], [-300, -200, -100, 0], [0, 20, 40, 60, 80]],
        strict=True,
    ):
        ax.set_title(title + " (mm)", fontsize=8, loc="left", weight=700)
        ax.set(xlim=(-3, 103), ylim=bounds, xticks=[0, 25, 50, 75, 100], yticks=ticks)
        ax.tick_params(length=0, pad=2)
        ax.grid(axis="y", color=LINE, linewidth=0.6)
    fig.text(0.5, 0.015, "Completed actions at 20 Hz", size=7, ha="center", color=SLATE)
    fig.legend(
        handles=series,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.02),
        frameon=False,
        ncol=3,
        handlelength=2,
    )
    return fig


def trials(programs):
    """Show every training assignment, including empty slots and failed calls."""
    colors = {"M": "#c0d0d6", "E": ORANGE, "S": GREEN, "I": "#e9ab44"}
    fig = Figure(figsize=(WIDTH, 2.24))
    ax = fig.add_axes((0.155, 0.127, 0.84, 0.78), xlim=(-0.5, 14.5), ylim=(-0.46, 3.78))
    ax.set_axis_off()
    names = {r["id"]: r for r in programs}
    for offset, title, tint in [(0, "Shared", INK), (5, "Local", BLUE), (10, "Transfer", GREEN)]:
        ax.text(offset + 2, 3.72, title, color=tint, ha="center", va="top", weight=700)
        ax.plot([offset - 0.37, offset + 4.37], [3.39] * 2, color=tint, lw=0.8)
        for t in range(5):
            ax.text(
                offset + t,
                3.29,
                str(t + (6 if offset else 1)),
                color=tint,
                ha="center",
                va="top",
                size=7,
            )
    for j, (task, title) in enumerate(LABELS.items()):
        y = 2.51 - 0.84 * j
        ax.text(-0.62, y, title, ha="right", va="center", weight=700)
        slots = [s for s in d.schedule() if s.key == task]
        slots.sort(key=lambda s: (("prefix", "local", "transfer").index(s.arm), s.turn))
        for x, slot in enumerate(slots):
            series = names[slot.name]["training"].split()
            if not series:
                ax.text(x, y, "×", color=SLATE, ha="center", va="center", size=10)
                continue
            for v, group in enumerate(series):
                d.check(len(group) == 6, "training panel")
                for i, code in enumerate(group):
                    ax.add_patch(
                        Rectangle(
                            (x - 0.404 + 0.138 * i, y + 0.095 - 0.188 * v),
                            0.124,
                            0.168,
                            facecolor=colors[code],
                            ec="none",
                        )
                    )
    used = set("".join(str(r["training"]) for r in programs))
    labels = {"M": "Miss", "S": "Success", "E": "Execution fault", "I": "Interrupted"}
    keys = [Patch(color=colors[k], label=v) for k, v in labels.items() if k in used]
    keys.append(Line2D([], [], marker="x", color=SLATE, lw=0, markersize=5, label="No program"))
    fig.legend(
        handles=keys,
        loc="lower center",
        bbox_to_anchor=(0.56, -0.02),
        frameon=False,
        ncol=5,
        handlelength=1.2,
        columnspacing=1.2,
    )
    return fig


def base_camera(record, steps):
    """Read the fixed public RGB view from a hash-checked lossily encoded film."""
    path = d.HERE / "movies" / "revisions" / record["file"]
    d.check(hashlib.sha256(path.read_bytes()).hexdigest() == record["sha256"], "film identity")
    frames = imageio_ffmpeg.read_frames(str(path), input_params=["-threads", "1"])
    size = next(frames)
    d.check(size["size"] == (768, 512) and size["fps"] == 20, "two cameras beside overview")
    views = {}
    count = 0
    for i, raw in enumerate(frames):
        if i in steps:
            views[i] = np.frombuffer(raw, dtype=np.uint8).reshape((512, 768, 3))[:256, 512:]
        count += 1
    d.check(count == record["commands"] + 1 and set(steps) == views.keys(), "requested frames")
    return [views[t] for t in steps]


def assembly(revisions):
    """Two recorded programs on the same initial state. Align columns by event."""
    pair = [r for r in revisions if r["task"] == "assembly"]
    d.check(
        [r["version"] for r in pair] == ["assembly-transfer-08.0", "assembly-transfer-09.0"]
        and pair[0]["seed"] == pair[1]["seed"]
        and pair[0]["outcome"] == "truncated"
        and pair[1]["outcome"] == "success",
        "matched assembly revision",
    )
    fig = Figure(figsize=(WIDTH, 3.65))
    for j, title in enumerate(["Insert lifted", "First placement", "Cap lifted", "Final frame"]):
        fig.text(0.167 + j * 0.238, 0.962, title, fontsize=8, ha="center", weight=700)
    for i, rec in enumerate(pair):
        events = rec["milestones"]
        steps = [
            events[k] for k in ("piece_1_lifted", "first_piece_assembled", "piece_2_lifted")
        ] + [rec["commands"]]
        d.check(steps == sorted(steps), "ordered example")
        y = 0.531 - i * 0.47
        fig.text(
            0.026,
            y + 0.2,
            ("T08.0    Leader", "T09.0    Revision")[i],
            va="center",
            ha="center",
            rotation=90,
            color=INK,
            weight=700,
            fontsize=8,
        )
        for j, (step, view) in enumerate(zip(steps, base_camera(rec, steps), strict=True)):
            x = 0.167 + 0.238 * j
            ax = fig.add_axes((x - 0.11, y, 0.22, 0.22 * WIDTH / 3.65))
            ax.set_axis_off()
            ax.imshow(view, interpolation="none")
            label = f"Step {step}" if j < 3 else ("Miss", "Success")[i] + f" at {step}"
            fig.text(
                x,
                y - 0.036,
                label,
                ha="center",
                fontsize=7.6,
                weight=700 if j == 3 else 400,
                color=SLATE if j < 3 else (ORANGE, GREEN)[i],
            )
    return fig


def events(records, scores):
    """Predefined diagnostic event counts alongside native held-out success."""
    fig = Figure(figsize=(WIDTH, 2.12))
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 1), ylim=(-0.95, 4.24))
    ax.set_axis_off()
    values = {(r["task"], r["arm"], r["ever"]): int(r["count"]) for r in records}
    completed = {(r["task"], r["arm"]): int(r["success"]) for r in scores}
    xs = np.linspace(0.191, 0.896, 5)
    for x, label in zip(xs, ["Near", "Grasp", "Lift", "Task event", "Success"], strict=True):
        ax.text(x + 0.042, 4.02, label, ha="center", va="center", weight=700)
    for i, (k, title) in enumerate(LABELS.items()):
        y = 3.33 - 0.99 * i
        ax.text(0.006, y + 0.12, title, weight=700, va="center")
        ax.text(0.006, y - 0.19, FLAGS[k][-1], color=SLATE, size=6.6, va="center")
        for arm, off in zip(d.ARMS, (0.159, -0.159), strict=True):
            z = y + off
            col = MARKS[arm][1]
            data = [values[k, arm, f] for f in FLAGS[k][:4]] + [completed[k, arm]]
            for x, n in zip(xs, data, strict=True):
                d.check(0 <= n <= 128, "held-out successes")
                ax.plot([x, x + 0.097], [z, z], color="#e9eef1", lw=4, solid_capstyle="butt")
                if n:
                    ax.plot(
                        [x, x + 0.097 * n / 128], [z, z], color=col, lw=4, solid_capstyle="butt"
                    )
                ax.text(x - 0.009, z, str(n), ha="right", va="center", size=6.7, color=col)
    fig.legend(
        handles=[Patch(color=col, label=name) for name, col, _ in MARKS.values()],
        loc="lower center",
        bbox_to_anchor=(0.5, -0.024),
        frameon=False,
        ncol=2,
        handlelength=1.2,
    )
    return fig


def measurements(stream, history, feedback):
    """What survived each stage of the logger for a single actual training episode."""
    entry = next(r for r in feedback if r["version"] == "peg-prefix-05.0" and r["index"] == 0)
    d.check({"peg-local-06", "peg-transfer-06"} == set(entry["own_details"].split()), "both forks")
    shown = history["peg-prefix-05"]["versions"][0]["train"][0]["readings"]
    d.check(len(stream) == 100 and len(shown) == 10, "example coverage")
    written, kept, sent = set(), set(), set()
    for i, (_, _, _, samples) in enumerate(stream):
        for _, tag, *_ in samples:
            d.check((i, tag) not in written, "one marker per captured tag per step")
            written.add((i, tag))
        if samples:
            kept.add((i, samples[-1][1]))
    for step, tag, *_ in shown:
        sent.add((step, tag))
    d.check(sent <= kept <= written, "observed delivery progression")
    labels = {
        1: "Peg center",
        2: "Hole position",
        3: "Phase",
        4: "Goal distance",
        10: "Finger gap",
        11: "Tool position",
        12: "Tip advance",
    }
    d.check({tag for _, tag in written} == labels.keys(), "illustrated telemetry")
    fig = Figure(figsize=(WIDTH, 2.45))
    ax = fig.add_axes((0, 0, 1, 1), xlim=(-36, 142), ylim=(-2.97, 7.88))
    ax.set_axis_off()
    ax.text(-35, 7.12, "Signal", weight=700, va="center")
    ax.text(49.5, 7.12, "Action number", weight=700, ha="center", va="center")
    for x, label in zip((108, 122, 136), ("Seen", "Kept", "Sent"), strict=True):
        ax.text(x, 7.12, label, weight=700, ha="center", va="center")
    for i, (tag, label) in enumerate(labels.items()):
        y = 6 - i
        ax.text(-35, y, str(tag), va="center", color=SLATE)
        ax.text(-28, y, label, va="center")
        ax.add_patch(Rectangle((-0.5, y - 0.33), 100, 0.66, facecolor="#edf2f2"))
        for t in range(100):
            key = t, tag
            if key in written:
                color = GREEN if key in kept else "#cd774d"
                ax.add_patch(Rectangle((t - 0.5, y - 0.33), 1.01, 0.66, facecolor=color, lw=0))
            if key in sent:
                ax.plot(t, y, "o", ms=4.0, color=INK, mec="white", mew=0.7)
        for x, events in zip((108, 122, 136), (written, kept, sent), strict=True):
            count = sum(code == tag for _, code in events)
            ax.text(x, y, str(count), ha="center", va="center", color=INK if count else SLATE)
    for t in (1, 20, 40, 60, 80, 100):
        ax.text(t - 1, -0.95, str(t), ha="center", va="center", color=SLATE, size=6.7)
    for t, (_, _, count, _) in enumerate(stream):
        if count > 4:
            ax.plot(t, 6.56, "v", ms=3.1, color=INK)
    fig.legend(
        handles=[
            Patch(color="#cd774d", label="Overwritten"),
            Patch(color=GREEN, label="Kept"),
            Line2D(
                [0], [0], marker="o", linestyle="none", color=INK, ms=4, label="In next request"
            ),
            Line2D(
                [0], [0], marker="v", linestyle="none", color=INK, ms=4, label="Partial capture"
            ),
        ],
        loc="lower center",
        bbox_to_anchor=(0.5, 0.008),
        ncol=4,
        frameon=False,
        handlelength=1.1,
    )
    return fig
