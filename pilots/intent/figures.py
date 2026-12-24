"""ICML figures from the sealed assignments, with recordings shown only after verification."""

from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Patch, Rectangle
from matplotlib.ticker import MaxNLocator

from discovery.design import check
from lessons.figures import spectator
from wrist.figures import INK, LINE, SLATE, WIDTH

RUST, TEAL, BLUE = "#a74b29", "#007354", "#2c5993"
NEUTRAL, SAGE, SKY, SAND = "#edf2f2", "#dbf4e9", "#dae8f8", "#f7e9d8"
ARMS = {"record": ("Record", BLUE, "s"), "audit": ("Audit", TEAL, "o")}
TASKS = {"peg": "Peg insertion", "assembly": "Assembly D2"}
STATUSES = {
    "met": ("Met", TEAL, "M"),
    "short": ("Short", "#c5e1fc", "S"),
    "flat": ("Zero mean", "#e7eeed", "0"),
    "opposite": ("Opposite", "#f6caad", "O"),
    "unknown": ("Undefined", "#d0d5d9", "?"),
    "absent": ("No comparison", "#ffffff", "–"),
}


def pipeline():
    fig = Figure(figsize=(WIDTH, 2.26))
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 1), ylim=(0, 1))
    ax.set_axis_off()

    def node(x, y, w, heading, body, face=NEUTRAL, color=INK):
        height = 0.202
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                height,
                boxstyle="round,pad=.003,rounding_size=.013",
                facecolor=face,
                edgecolor="none",
            )
        )
        ax.text(
            x + w / 2,
            y + 0.136,
            heading,
            weight="bold",
            color=color,
            size=7.6,
            ha="center",
            va="center",
        )
        ax.text(x + w / 2, y + 0.056, body, size=7.1, color=color, ha="center", va="center")

    def arrow(a, b, color=SLATE, join="arc3"):
        ax.annotate(
            "",
            xy=b,
            xytext=a,
            arrowprops={
                "arrowstyle": "-|>",
                "lw": 0.94,
                "color": color,
                "mutation_scale": 8,
                "shrinkA": 1.6,
                "shrinkB": 1.8,
                "connectionstyle": join,
            },
        )

    ax.text(0.005, 0.939, "A   Follow one prediction through a new proposal", weight=700, size=8)
    ax.text(0.995, 0.939, "Repeated within each branch", color=SLATE, ha="right")
    for x, w, head, body, face in [
        (0.005, 0.219, "DeepSeek", "Python + prediction", SKY),
        (0.263, 0.220, "Sandbox", "Up to 3 versions", NEUTRAL),
        (0.522, 0.227, "Simulator", "6 matched starts", NEUTRAL),
        (0.788, 0.207, "Measure", "V1 minus V0", SAND),
    ]:
        node(x, 0.647, w, head, body, face)
    for x in (0.224, 0.483, 0.749):
        arrow((x, 0.75), (x + 0.039, 0.75))
    ax.plot([0.895, 0.895, 0.114], [0.639, 0.569, 0.569], color=TEAL, lw=1)
    arrow((0.114, 0.557), (0.114, 0.655), TEAL)
    ax.text(
        0.5,
        0.568,
        "  Send only the assigned feedback  ",
        color=TEAL,
        ha="center",
        va="center",
        size=7.15,
        bbox={"fc": "white", "ec": "none", "pad": 0.0},
    )
    ax.text(0.005, 0.458, "B   Complete both searches before selection", weight=700, size=8)
    ax.text(0.995, 0.458, "2 tasks × 3 repeats × 10 calls", color=SLATE, ha="right")
    node(0.005, 0.096, 0.182, "Shared start", "2 proposals")
    node(0.243, 0.217, 0.324, "Record    /    4 proposals", "Outcomes restated", SKY, BLUE)
    node(
        0.243, 0.001, 0.324, "Audit    /    4 proposals", "Commands and forecast check", SAGE, TEAL
    )
    node(0.620, 0.096, 0.158, "Choose", "16 starts")
    node(0.828, 0.096, 0.167, "Test", "128 starts")
    for y, c in [(0.313, BLUE), (0.103, TEAL)]:
        arrow((0.187, 0.201), (0.243, y), c)
        arrow((0.567, y), (0.620, 0.201), c)
    arrow((0.778, 0.195), (0.828, 0.195))
    return fig


def forecast_map(rows, programs):
    """Letter and fill show the forecast. A cross means the code failed admission."""
    fig = Figure(figsize=(WIDTH, 2.52))
    ax = fig.add_axes((0.01, 0.148, 0.98, 0.85), xlim=(-2.95, 10.48), ylim=(-0.31, 7.63))
    ax.set_axis_off()
    predictions = {
        (row["repeat"], row["id"]): row["verdict"] for row in rows if row["panel"] == "train"
    }
    admitted = {(r["repeat"], r["id"]): int(r["versions"]) > 0 for r in programs}
    check(
        len(admitted) == len(predictions) == 60 and set(admitted) == set(predictions),
        "all programs",
    )
    for s, off, length, label, c in (
        ("prefix", 0, 2, "Shared", INK),
        ("record", 2.18, 4, "Record", BLUE),
        ("audit", 6.36, 4, "Audit", TEAL),
    ):
        ax.text(off + length / 2, 7.17, label, ha="center", weight=700, color=c, size=8)
        ax.plot([off + 0.05, off + length - 0.06], [6.95] * 2, lw=0.9, color=c)
        for k in range(length):
            turn = k + (1 if s == "prefix" else 3)
            x = off + k + 0.5
            ax.text(x, 6.52, str(turn), ha="center", va="center", size=7.2, color=SLATE)
            for m, (task, title) in enumerate(TASKS.items()):
                for i in range(1, 4):
                    y = 6.45 - i - 3.28 * m
                    if not k and s == "prefix":
                        if i == 1:
                            ax.text(-2.87, y, title, va="center", size=7.8, weight=700)
                        ax.text(-0.16, y, f"R{i}", ha="right", va="center", size=7, color=SLATE)
                    key = str(i), f"{task}-{s}-{turn:02d}"
                    status = predictions[key]
                    if not admitted[key]:
                        fill, text, ink = "#fff", "×", RUST
                    else:
                        _, fill, text = STATUSES.get(status, STATUSES["absent"])
                        ink = "white" if status == "met" else INK
                    ax.add_patch(
                        Rectangle((x - 0.465, y - 0.435), 0.93, 0.87, fc=fill, ec="#c8d3d5", lw=0.4)
                    )
                    ax.text(x, y, text, color=ink, weight=700, va="center", ha="center", size=8.5)
    handles = [
        Patch(label=f"{symbol}  {label}", fc=fill, ec=LINE, lw=0.55)
        for label, fill, symbol in STATUSES.values()
    ]
    handles.append(Line2D([], [], ls="", color=RUST, marker="x", label="Rejected"))
    fig.legend(
        handles=handles,
        ncol=7,
        loc="lower center",
        frameon=False,
        bbox_to_anchor=(0.5, 0.008),
        fontsize=6.9,
        columnspacing=1.04,
        handlelength=1,
        handletextpad=0.48,
    )
    return fig


def curves(rows, axis="call"):
    """Show the two identical native curves once, with nested markers for tied arms."""
    fig = Figure(figsize=(WIDTH, 2.3))
    axes = fig.subplots(2, 3, squeeze=False)
    fig.subplots_adjust(left=0.074, right=0.975, bottom=0.165, top=0.767, hspace=0.89, wspace=0.24)
    calls = axis == "call"
    for m, (task, caption) in enumerate(TASKS.items()):
        group = [r for r in rows if r["task"] == task]
        max_x = max([int(r[axis]) for r in group] + [1])
        factor = 1 if calls or max_x < 1000 else 1000
        # Both registered maxima are zero on exactly the same proposals in this pilot.
        field = "best_training"
        check(
            all(r[field] == r["best_validation_posthoc"] and r[field] in ("", "0") for r in group),
            "the two plotted success series must coincide",
        )
        top = 1
        for j in range(3):
            ax = axes[m, j]
            ax.set_title(
                f"{caption}   /   R{j + 1}",
                fontsize=7.45,
                fontweight="bold",
                loc="left",
                pad=4,
            )
            if j == 0:
                ax.set_ylabel("Wins", fontsize=7.1, labelpad=4)
            limit = max_x / factor
            ax.set_xlim((0.70, 6.3) if calls else (-0.03 * limit, limit * 1.04))
            ax.set_ylim(-0.19 * top, 1.18 * top)
            if calls:
                ax.set_xticks(range(1, 7))
                ax.axvspan(0.70, 2.5, color="#eef2f1", lw=0)
            else:
                ax.xaxis.set_major_locator(MaxNLocator(nbins=4, steps=[1, 2, 2.5, 5, 10]))
            ax.yaxis.set_major_locator(MaxNLocator(integer=True, nbins=3))
            ax.tick_params(length=0, pad=2, labelsize=6.7, colors=SLATE)
            ax.grid(axis="y", color=LINE, lw=0.48)
            for k, (_, color, shape) in ARMS.items():
                data = [
                    r
                    for r in group
                    if int(r["repeat"]) == j + 1 and r["arm"] == k and r[field] != ""
                ]
                xs = [int(r[axis]) / factor for r in data]
                ys = [int(r[field]) for r in data]
                if xs:
                    ax.step(
                        xs,
                        ys,
                        where="post",
                        color=color,
                        lw=1.05,
                        ls="--" if k == "audit" else "-",
                    )
                    ax.plot(
                        xs,
                        ys,
                        ls="",
                        marker=shape,
                        ms=5.75 if k == "record" else 2.9,
                        mec=color,
                        mfc="white" if k == "record" else color,
                        mew=0.86,
                    )
            if factor > 1:
                ax.xaxis.set_major_formatter("{x:g}k")
    handles = [
        Line2D(
            [],
            [],
            lw=1,
            ls="-" if key == "record" else "--",
            marker=shape,
            ms=5 if key == "record" else 3.5,
            mfc="white" if key == "record" else col,
            color=col,
            label=name,
        )
        for key, (name, col, shape) in ARMS.items()
    ]
    fig.legend(
        handles=handles, ncol=2, loc="upper center", frameon=False, bbox_to_anchor=(0.5, 0.999)
    )
    fig.text(
        0.53,
        0.006,
        "Proposals along each branch" if calls else "Training commands along each branch",
        ha="center",
        color=SLATE,
    )
    return fig


def lift_grid(trials, programs):
    """Count target lifts separately for each variant and panel, with no ranking or test data."""
    counts = {}
    for trial in trials:
        if trial["stage"] == "test":
            continue
        phase = "selection" if trial["stage"] == "validation" else "train"
        key = trial["repeat"], trial["version"], phase
        mark = "lifted" if trial["task"] == "peg" else "piece_1_lifted"
        events = {item.split("=")[0] for item in trial["milestones"].split()}
        n, lifts = counts.get(key, (0, 0))
        counts[key] = n + 1, lifts + int(mark in events)
    expected = {
        (r["repeat"], f"{r['id']}.{v}", phase): size
        for r in programs
        for v in range(int(r["versions"]))
        for phase, size in (("train", 6), ("selection", 16))
    }
    check({k: n for k, (n, _) in counts.items()} == expected, "all matching lift panels")
    return counts


def lift_history(trials, programs):
    """Use one column per version in the same order as the prediction map."""
    data = lift_grid(trials, programs)
    admitted = {(r["repeat"], r["id"]): int(r["versions"]) for r in programs}
    fig = Figure(figsize=(WIDTH, 3.92))
    ax = fig.add_axes((0.002, 0.073, 0.996, 0.92), xlim=(-2.18, 10.51), ylim=(-0.26, 13.93))
    ax.set_axis_off()
    for arm, off, count, label, color in (
        ("prefix", 0, 2, "Shared", INK),
        ("record", 2.2, 4, "Record", BLUE),
        ("audit", 6.4, 4, "Audit", TEAL),
    ):
        ax.text(off + count / 2, 13.43, label, ha="center", weight=700, color=color, size=8.2)
        ax.plot([off + 0.05, off + count - 0.05], [13.17] * 2, lw=0.86, color=color)
        for k in range(count):
            turn = k + (1 if arm == "prefix" else 3)
            x = off + k + 0.5
            ax.text(x, 12.67, turn, ha="center", va="center", size=7.6, weight=700, color=SLATE)
            for m, (task, title) in enumerate(TASKS.items()):
                for i in range(1, 4):
                    center = 11.15 - (i - 1) * 2.02 - m * 6.37
                    name = f"{task}-{arm}-{turn:02d}"
                    versions = admitted[str(i), name]
                    if not k and arm == "prefix":
                        if i == 1:
                            ax.text(-2.10, center + 1.23, title, va="center", size=8, weight=700)
                        ax.text(-2.10, center, f"R{i}", weight=700, va="center", size=7.3)
                    for panel, phase in enumerate(("train", "selection")):
                        y = center + 0.42 - panel * 0.84
                        if not k and arm == "prefix":
                            ax.text(
                                -0.16,
                                y,
                                ("Train", "Select")[panel],
                                ha="right",
                                va="center",
                                size=6.9,
                                color=SLATE,
                            )
                        if not versions:
                            if panel == 0:
                                ax.text(
                                    x, center, "×", ha="center", va="center", size=9, color=RUST
                                )
                            continue
                        for v in range(3):
                            at = x + (v - 1) * 0.31
                            if v >= versions:
                                ax.text(at, y, "–", size=6.5, color=SLATE, ha="center", va="center")
                                continue
                            total, lifted = data[str(i), f"{name}.{v}", phase]
                            pct = lifted / total
                            tint = tuple(
                                (a + (b - a) * pct) / 255
                                for a, b in zip((240, 244, 244), (7, 42, 76), strict=True)
                            )
                            ax.add_patch(
                                Rectangle((at - 0.15, y - 0.389), 0.30, 0.778, fc=tint, lw=0)
                            )
                            ax.text(
                                at,
                                y,
                                str(lifted),
                                size=6.6,
                                color="white" if pct >= 0.6 else "#071829",
                                va="center",
                                ha="center",
                            )
    fig.text(
        0.5,
        0.015,
        "Target lifts per variant     /     V0   V1   V2     /     Train out of 6     /     Select out of 16",
        ha="center",
        color=SLATE,
        size=7.4,
    )
    return fig


def landmarks(rows, pairs):
    """Two independent count displays with explicit labels even for rare events."""
    groups = {
        "peg": [
            ("near", "Approach"),
            ("grasped", "Grasp"),
            ("lifted", "Lift"),
            ("entered", "Tip near opening"),
            ("success", "Task solved"),
        ],
        "assembly": [
            ("piece_1_grasped", "Grasp insert"),
            ("piece_1_lifted", "Lift insert"),
            ("first_piece_assembled", "Seat insert"),
            ("piece_2_grasped", "Grasp cap"),
            ("piece_2_lifted", "Lift cap"),
            ("success", "Task solved"),
        ],
    }
    fig = Figure(figsize=(WIDTH, 2.38))
    for j, (task, labels) in enumerate(groups.items()):
        ax = fig.add_axes((0.148 + 0.49 * j, 0.115, 0.287, 0.766), xlim=(0, 384), ylim=(-0.6, 5.6))
        ax.set_title(TASKS[task], loc="left", weight=700, size=8, pad=6)
        ax.tick_params(length=0, labelsize=7.1, colors=SLATE)
        ax.set_xticks([0, 128, 256, 384])
        ax.set_yticks([5 - i for i in range(len(labels))], [name for _, name in labels])
        ax.grid(axis="x", lw=0.5, color=LINE)
        for k, (arm, (_, color, _)) in enumerate(ARMS.items()):
            for i, (event, _) in enumerate(labels):
                part = (
                    [int(r[arm + "_wins"]) for r in pairs if r["task"] == task]
                    if event == "success"
                    else [
                        int(r["ever"])
                        for r in rows
                        if r["task"] == task and r["arm"] == arm and r["event"] == event
                    ]
                )
                check(len(part) == 3, "one event count per repeat")
                total = sum(part)
                y = 5 - i + (0.173 if not k else -0.173)
                ax.barh(y, total, height=0.26, color=color)
                ax.text(
                    total + 8, y, total, ha="left", va="center", color=color, size=6.9, weight=700
                )
    return fig


def accuracy(rows):
    """Count all true and false positives and missed lifts. Empty denominators have no markers."""
    fig = Figure(figsize=(WIDTH, 3.46))
    names = {"close": "Close", "rise": "Rise", "hold": "Steady"}
    for j, (task, caption) in enumerate(TASKS.items()):
        ax = fig.add_axes(
            (0.094 + 0.498 * j, 0.089, 0.375, 0.803), xlim=(0, 134), ylim=(-0.3, 10.5)
        )
        ax.set_title(caption, weight=700, loc="left", size=8, pad=4)
        ax.set_axis_off()
        for i, (group, name) in enumerate(
            [("train", "Training"), ("validation", "Selection"), ("test", "Test")]
        ):
            y = 10 - 3.68 * i
            part = {r["marker"]: r for r in rows if (r["task"], r["panel"]) == (task, group)}
            n = int(part["close"]["seen"])
            actual = int(part["close"]["tp"]) + int(part["close"]["fn"])
            ax.text(
                -29,
                y,
                f"{name}   /   Target lifts in {actual} of {n} records",
                size=7.4,
                weight=700,
                va="center",
            )
            for h, (field, label) in enumerate(names.items()):
                r = part[field]
                tp, fp, fn = (int(r[k]) for k in ("tp", "fp", "fn"))
                check(actual == tp + fn, "all target lifts")
                height = y - 0.91 - 0.76 * h
                ax.text(-3, height, label, size=7, ha="right", va="center")
                ax.plot([0, 100], [height] * 2, lw=2.4, color=NEUTRAL, solid_capstyle="butt")
                for off, den, color, symbol in [
                    (+0.061, tp + fp, TEAL, "o"),
                    (-0.061, tp + fn, BLUE, "s"),
                ]:
                    if den:
                        value = 100 * tp / den
                        ax.plot(
                            [value],
                            [height + off],
                            marker=symbol,
                            ls="",
                            mfc=color if symbol == "o" else "white",
                            mec=color,
                            ms=4.5 if symbol == "s" else 3.3,
                            mew=0.86,
                            clip_on=False,
                            zorder=3 if symbol == "o" else 2,
                        )
                ax.text(
                    106, height, f"{tp}/{tp + fp}", size=6.7, color=SLATE, ha="left", va="center"
                )
        for value in (0, 50, 100):
            ax.text(value, 10.13 - 3.68 * 2 - 3.41, f"{value}%", size=6.6, color=SLATE, ha="center")
    handles = [
        Line2D([], [], marker="o", color=TEAL, ms=4.3, ls="", label="Precision"),
        Line2D([], [], marker="s", ms=4.6, mfc="white", mec=BLUE, ls="", label="Recall"),
    ]
    fig.legend(
        handles=handles, ncol=2, loc="lower center", frameon=False, bbox_to_anchor=(0.5, -0.008)
    )
    return fig


def close_case(index, folder, versions):
    """Contrast the same three timestamps immediately around two closing commands."""
    a, b = versions
    movies = {r["record"]: r for r in index["movies"]}
    left, right = movies[a["record"]], movies[b["record"]]
    check(
        a["seed"] == b["seed"] and a["version"].endswith(".0") and b["version"].endswith(".1"),
        "paired camera example",
    )

    def first(item):
        return next(t for t, x in enumerate(item["actions"]) if x[6] < 0)

    early, late = sorted([first(left), first(right)])
    check(
        early < late < min(left["steps"], right["steps"]),
        "two observable closing commands",
    )
    ticks = [early, late, min(late + 8, left["steps"], right["steps"])]
    fig = Figure(figsize=(WIDTH, 3.08))
    images = fig.add_gridspec(
        2, 3, left=0.052, right=0.496, bottom=0.065, top=0.88, hspace=0.027, wspace=0.028
    )
    for i, clip in enumerate([left, right]):
        for j, im in enumerate(spectator(clip, ticks, folder)):
            ax = fig.add_subplot(images[i, j])
            ax.imshow(im)
            ax.set_axis_off()
            if i == 0:
                ax.set_title("Step " + str(ticks[j]), size=7.2, pad=2)
            if j == 0:
                ax.text(
                    -0.09,
                    0.5,
                    "V" + str(i),
                    va="center",
                    ha="right",
                    weight=700,
                    size=7.8,
                    color=BLUE if not i else TEAL,
                    transform=ax.transAxes,
                )
            if ticks[j] == first(clip):
                ax.add_patch(
                    Rectangle(
                        (0.02, 0.02),
                        0.96,
                        0.96,
                        ec="#ffca59",
                        lw=1.5,
                        fc="none",
                        transform=ax.transAxes,
                    )
                )
    width = max(25, ticks[-1] + 4)
    for k, (quantity, label) in enumerate([(2, "Tool height (mm)"), (3, "Finger gap (mm)")]):
        ax = fig.add_axes((0.594, 0.603 - 0.43 * k, 0.374, 0.28))
        ax.set_title(label, loc="left", weight=700, size=7.6, pad=4)
        ax.set_xlim(0, width)
        ax.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=5))
        ax.tick_params(length=0, colors=SLATE, labelsize=6.8, pad=2)
        ax.grid(axis="y", color=LINE, lw=0.5)
        for i, (m, col) in enumerate([(left, BLUE), (right, TEAL)]):
            y = [p[quantity] for p in m["hand"][: width + 1]]
            t = first(m)
            ax.plot(y, c=col, lw=1.1, ls="--" if i else "-")
            ax.axvline(t, c=col, lw=0.65, ls=":")
            ax.plot(t, y[t], marker="o" if i else "s", color=col, ms=4)
        if k:
            ax.set_xlabel("Command index", labelpad=2)
    return fig
