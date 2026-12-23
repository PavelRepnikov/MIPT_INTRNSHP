"""Figures for the paired recommendation study, drawn from the published tables."""

from collections import defaultdict

from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Rectangle
from matplotlib.ticker import FixedLocator

from discovery.design import check
from wrist.figures import INK, LINE, SLATE, WIDTH

RECENT = "#9c491e"
HOLD = "#006c68"
ICE = "#e2f2ef"
PAPER = "#eef3f6"
OCHRE = "#faebdc"
ARMS = {
    "recent": ("Recent", RECENT, "s"),
    "hold": ("Hold", HOLD, "o"),
}


def pipeline():
    """Trace one unit. Both messages use the same archive, including failed programs."""
    fig = Figure(figsize=(WIDTH, 2.34))
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def node(x, y, w, heading, body, face=PAPER, text=INK):
        height = 0.166
        ax.add_patch(
            FancyBboxPatch(
                (x, y - height / 2),
                w,
                height,
                boxstyle="round,pad=.002,rounding_size=.012",
                fc=face,
                ec="none",
            )
        )
        for h, s, weight, size in [
            (0.034, heading, "bold", 7.6),
            (-0.036, body, "normal", 7.1),
        ]:
            ax.text(
                x + w / 2, y + h, s, size=size, color=text, weight=weight, ha="center", va="center"
            )

    def arrow(a, b, color=SLATE):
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
                "shrinkB": 1.6,
            },
        )

    def heading(y, text, count):
        ax.text(0.004, y, text, size=8.3, weight="bold", va="center")
        ax.text(0.996, y, count, size=7.6, color=SLATE, va="center", ha="right")

    heading(0.954, "A   Vary only the recommended parent", "3 rounds per search")
    node(0.004, 0.685, 0.194, "One archive", "Code + summaries")
    node(0.251, 0.786, 0.236, "Recent", "Prefer newer code", OCHRE, RECENT)
    node(0.251, 0.584, 0.236, "Hold", "Break ties using H", ICE, HOLD)
    node(0.54, 0.685, 0.201, "DeepSeek", "Save both answers")
    node(0.795, 0.685, 0.201, "Simulator", "6 shared scenes")
    for h, color in [(0.786, RECENT), (0.584, HOLD)]:
        arrow((0.199, 0.685), (0.249, h), color)
        arrow((0.488, h), (0.539, 0.685), color)
    arrow((0.742, 0.685), (0.794, 0.685))
    ax.plot([0.896, 0.896, 0.101], [0.595, 0.421, 0.421], color=HOLD, lw=0.95)
    arrow((0.101, 0.412), (0.101, 0.598), HOLD)
    ax.text(
        0.5,
        0.421,
        "   Return both outcomes, changes in H and model-defined flags   ",
        color=HOLD,
        size=7.35,
        ha="center",
        va="center",
        bbox={"fc": "white", "ec": "none", "pad": 0},
    )
    heading(0.295, "B   Freeze the candidates, then select and test", "5 cases × 2 repeats")
    for x, w, h, b in [
        (0.004, 0.194, "2 candidate pools", "New versions only"),
        (0.251, 0.236, "16 selection scenes", "Choose one per pool"),
        (0.54, 0.201, "128 test scenes", "Add both parents"),
        (0.795, 0.201, "Paired contrast", "Hold minus Recent"),
    ]:
        node(x, 0.123, w, h, b)
    for x in (0.199, 0.488, 0.742):
        arrow((x, 0.123), (x + 0.051, 0.123))
    return fig


def points(rows):
    by_arm = defaultdict(list)
    for row in rows:
        by_arm[row["arm"], int(row["generation"])].append(row)
    for i in range(4):
        panels = [by_arm[k, i] for k in ARMS]
        check(
            len({r["unit"] for r in panels[0]}) == len(panels[0]) == len(panels[1]) == 10
            and all(int(r["calls"]) == 2 * i for p in panels for r in p)
            and {r["unit"]: r["assignments"] for r in panels[0]}
            == {r["unit"]: r["assignments"] for r in panels[1]},
            "shared training cost",
        )
    return by_arm


def learning(rows):
    fig = Figure(figsize=(WIDTH, 3.19))
    groups = points(rows)
    ticks = [0, 2, 4, 6]
    for j, (field, name) in enumerate(
        [("success", "Task solved"), ("lift", "First part lifted"), ("next", "Next stage reached")]
    ):
        for k, (pool, label) in enumerate(
            [("best", "A   Include the initial parent"), ("descendant", "B   New versions only")]
        ):
            left = 0.066 + 0.324 * j
            bottom = [0.584, 0.147][k]
            ax = fig.add_axes((left, bottom, 0.266, 0.293))
            ax.set_xlim(-0.36, 6.36)
            ax.set_ylim(-6, 106)
            ax.set_xticks(ticks, [str(t) if k else "" for t in ticks])
            ax.yaxis.set_major_locator(FixedLocator([0, 50, 100]))
            ax.tick_params(length=0, pad=2, labelsize=7.2, colors=SLATE)
            if j:
                ax.tick_params(labelleft=False)
            ax.grid(axis="y", color=LINE, linewidth=0.6)
            ax.spines["bottom"].set_visible(False)
            if not j:
                ax.set_ylabel("Best rate (%)", labelpad=2)
                fig.text(left - 0.046, bottom + 0.373, label, size=8.2, weight="bold")
            ax.set_title(name, loc="left", size=7.6, pad=2.8)
            start = 1 if k else 0
            for arm, (_, color, marker) in ARMS.items():
                values = [
                    sum(int(r[f"{pool}_{field}"]) for r in groups[arm, i]) / 60 * 100
                    for i in range(start, 4)
                ]
                ax.plot(
                    ticks[start:],
                    values,
                    color=color,
                    ms=6.1 if arm == "recent" else 4.1,
                    marker=marker,
                    lw=1.35,
                    ls="--" if arm == "recent" else "-",
                    mec=color,
                    mfc="white" if arm == "recent" else color,
                )
            if field == "success":
                for arm in ARMS:
                    check(
                        all(
                            int(r[f"{pool}_success"]) == 0
                            for i in range(start, 4)
                            for r in groups[arm, i]
                        ),
                        "no training successes",
                    )
                ax.text(3, 35, "Both 0%", color=SLATE, ha="center", weight=700)
    fig.text(
        0.535,
        0.011,
        "Cumulative calls per search, counting both proposals",
        color=SLATE,
        size=7.6,
        ha="center",
    )
    legend = [
        Line2D(
            [0],
            [0],
            color=c,
            lw=1.3,
            ls=style,
            marker=m,
            label=label,
            ms=4.5,
            mfc="white" if m == "s" else c,
        )
        for (label, c, m), style in zip(ARMS.values(), ("--", "-"), strict=True)
    ]
    fig.legend(
        handles=legend,
        loc="upper right",
        ncol=2,
        frameon=False,
        borderaxespad=0,
        columnspacing=1.3,
        handletextpad=0.6,
    )
    return fig


def evidence(rows):
    """Use all 38 slots even when an answer could not be evaluated."""
    fig = Figure(figsize=(3.22, 1.65))
    diff = [r for r in rows if int(r["different"])]
    check(len(diff) == 38, "nineteen pairs with different sources")
    measures = [
        (
            "Declaration",
            [
                "recommended"
                if r["reported"] == r["recommended"]
                else "missing"
                if r["reported"] in {"none", "unknown"}
                else "other"
                for r in diff
            ],
        ),
        ("Code", [r["code_vote"] for r in diff]),
        ("Motion", [r["motion_vote"] for r in diff]),
    ]
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")
    key = [
        ("recommended", "Preferred", HOLD, "white"),
        ("other", "Other", RECENT, "white"),
        ("tie", "Tie", "#ccdfeb", INK),
        ("missing", "No vote", "#e7e8e8", INK),
    ]
    ax.text(0.005, 0.944, "Which source does the answer resemble?", weight=700, size=7.65)
    for i, (_, name, fc, _) in enumerate(key):
        x = [0.005, 0.326, 0.535, 0.698][i]
        ax.add_patch(Rectangle((x, 0.77), 0.036, 0.069, fc=fc, ec="none"))
        ax.text(x + 0.049, 0.805, name, size=7.15, va="center")
    for j, (name, votes) in enumerate(measures):
        y = 0.6 - 0.213 * j
        ax.text(0.005, y, name, va="center", size=7.2)
        x = 0.227
        for kind, _, color, text in key:
            n = votes.count(kind)
            if n:
                w = 0.77 * n / len(diff)
                ax.add_patch(Rectangle((x, y - 0.083), w, 0.166, fc=color, ec="white", lw=0.55))
                ax.text(
                    x + w / 2,
                    y,
                    str(n),
                    color=text,
                    ha="center",
                    va="center",
                    weight=700,
                    size=7.2,
                )
                x += w
        check(abs(x - 0.997) < 1e-5, "all votes accounted for")
    return fig


def heldout(pairs):
    """Both paired marginals, in counts per 128 fresh scenes.

    The single shared slope on each row has no temporal meaning. Distinct
    marker sizes keep ties visible and printed counts resolve small changes.
    """
    fig = Figure(figsize=(WIDTH, 3.08))
    panels = [
        ("anchors", "lift", "Initial lift"),
        ("new", "lift", "New lift"),
        ("anchors", "next", "Initial next stage"),
        ("new", "next", "New next stage"),
    ]
    rows = {(r["comparison"], r["metric"], int(r["case"]), int(r["repeat"])): r for r in pairs}
    names = [(k, i) for k in (1, 2, 4, 5, 3) for i in [1, 2]]
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 1), ylim=(-0.77, 12.22))
    ax.axis("off")
    ax.text(0.006, 11.57, "Paired test scenes", weight=700, size=8.15)
    for x, (label, color, marker) in zip([0.44, 0.603], ARMS.values(), strict=True):
        ax.plot(
            x,
            11.72,
            marker=marker,
            mfc="white" if marker == "s" else color,
            mec=color,
            mew=1.2,
            ms=5,
        )
        ax.text(x + 0.018, 11.72, label, color=color, va="center", size=7.65)
    ax.text(0.995, 11.72, "Counts out of 128", size=7.3, va="center", ha="right", color=SLATE)
    for j, (case, repeat) in enumerate(names):
        y = 9.18 - j
        if j // 2 % 2 == 0:
            ax.add_patch(Rectangle((0, y - 0.5), 1, 1, fc="#f2f6f7", ec="none"))
        if repeat == 1:
            ax.text(
                0.006,
                y - 0.5,
                "Peg " + str(case) if case != 3 else "D2  3",
                weight=700,
                size=7.25,
                va="center",
            )
        ax.text(0.09, y, str(repeat), color=SLATE, size=7.15, va="center")
    ax.text(0.006, 10.36, "Case", size=7.35, weight=700)
    ax.text(0.087, 10.36, "Run", size=7.35, weight=700)
    for idx, (which, metric, name) in enumerate(panels):
        left = 0.15 + 0.216 * idx
        ax.text(left, 10.36, name, weight=700, size=7.35)
        for t in (0, 64, 128):
            a = left + 0.106 * t / 128
            ax.plot([a, a], [-0.32, 9.66], lw=0.45, color=LINE, zorder=1)
        for j, (case, repeat) in enumerate(names):
            r = rows[which, metric, case, repeat]
            check(int(r["n"]) == 128, "full test panel")
            y = 9.18 - j
            a, b = int(r["base"]), int(r["candidate"])
            xs = [left + 0.106 * count / 128 for count in (a, b)]
            ax.plot(xs, [y, y], lw=1.1, color="#768e94")
            for x, n, offset, (_, c, m) in zip(
                xs, [a, b], [0.15, 0.193], ARMS.values(), strict=True
            ):
                ax.plot(
                    x,
                    y,
                    marker=m,
                    ms=5.3 if m == "s" else 3.6,
                    mfc="white" if m == "s" else c,
                    mec=c,
                    mew=1,
                )
                ax.text(left + offset, y, str(n), size=7.25, ha="right", va="center", color=c)
    return fig


def angle(manifest, directory):
    """One developmental scene. The film frames and hand readings share the same reset."""
    from lessons.figures import spectator

    pair = next(g for g in manifest["pairs"] if g["kind"] == "angle")
    check(
        pair["seed"] == 1748775368
        and pair["stage"] == "fork"
        and [t["version"] for t in pair["clips"]] == ["F.0", "F.1"],
        "specified assembly example",
    )
    items = {d["record"]: d for d in manifest["items"]}
    left, right = (items[c["record"]] for c in pair["clips"])
    split = next(
        i
        for i, (a, b) in enumerate(zip(left["actions"], right["actions"], strict=True))
        if max(abs(x - y) for x, y in zip(a, b, strict=True)) > 1e-5
    )
    check(
        all(
            c["milestones"]["first_piece_assembled"] == 117
            and c["milestones"]["piece_2_lifted"] == 207
            and c["steps"] == 1000
            for c in (left, right)
        )
        and split == 247
        and "lost_insert" not in left["milestones"]
        and right["milestones"]["lost_insert"] == 279,
        "verified event times",
    )
    fig = Figure(figsize=(WIDTH, 2.67))
    colors = ("#285191", "#8e3f78")
    frames = [207, 279, 450]
    pictures = fig.add_gridspec(
        2, 3, left=0.052, right=0.52, bottom=0.066, top=0.875, hspace=0.026, wspace=0.026
    )
    ax = fig.add_axes((0.614, 0.229, 0.368, 0.614))
    for j, (clip, c) in enumerate(zip((left, right), colors, strict=True)):
        for k, rgb in enumerate(spectator(clip, frames, directory)):
            cell = fig.add_subplot(pictures[j, k])
            cell.imshow(rgb)
            cell.set_axis_off()
            if j == 0:
                cell.set_title("Step " + str(frames[k]), pad=2, size=7.6)
            if k == 0:
                cell.text(
                    -0.075,
                    0.5,
                    "F." + str(j),
                    ha="right",
                    va="center",
                    size=7.5,
                    color=c,
                    weight=700,
                    transform=cell.transAxes,
                )
        xs = range(207, 1001)
        ax.plot(
            xs,
            [clip["hand"][x][2] for x in xs],
            color=c,
            lw=1.03,
            linestyle="-" if not j else "--",
            label="F." + str(j),
            zorder=4 - j,
        )
    ax.set_xlim(207, 1000)
    ax.set_xticks([250, 500, 750, 1000])
    ax.set_ylim(80, 305)
    ax.set_yticks([100, 150, 200, 250, 300])
    ax.set_xlabel("Step after reset", labelpad=3)
    ax.set_title("Tool height (mm)", loc="left", weight=700, size=7.75, pad=6)
    ax.tick_params(length=0, pad=2, labelsize=7.1, colors=SLATE)
    ax.grid(axis="y", color=LINE, lw=0.5)
    ax.axvspan(247, 279, fc=PAPER, ec="none")
    ax.axhspan(104, 110, fc="#eeb762", ec="none")
    ax.text(575, 123, "Retry band", size=7.05, color="#7b4700", ha="center")
    ax.legend(
        loc="upper right",
        ncol=2,
        frameon=False,
        borderaxespad=0,
        handletextpad=0.4,
        columnspacing=0.9,
        fontsize=7.0,
    )
    return fig


def differences(summary):
    """Denominators are within-program triples with a physical difference."""
    fig = Figure(figsize=(3.22, 1.92))
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")
    ax.text(0.005, 0.92, "Did H also change?", weight=700, size=8.1)
    ax.text(0.99, 0.92, "Scene triples", ha="right", color=SLATE, size=7.3)
    for k, (phase, panel) in enumerate([("fork", "Training"), ("validation", "Selection")]):
        rows = summary[phase]["all"]
        y = 0.738 - 0.408 * k
        ax.text(0.005, y, panel, va="center", weight=700, size=7.45)
        for j, (metric, label) in enumerate([("lift", "Lift"), ("next", "Next stage")]):
            n = rows[metric]["triples"]
            yes = rows[metric + "_and_H"]["triples"]
            check(0 <= yes <= n and n, "conditional change count")
            ypos = y - 0.116 * (j + 1)
            ax.text(0.005, ypos, label, va="center", size=7.15)
            ax.barh(ypos, 0.50, left=0.244, height=0.076, color="#e1e9ed")
            ax.barh(ypos, 0.50 * yes / n, left=0.244, height=0.076, color="#375e92")
            ax.text(0.99, ypos, f"{yes} / {n}", va="center", size=7.3, ha="right")
    return fig


def placement(trials):
    """Case 3, repeat 2. A cell describes one complete selection trajectory."""
    from . import analysis, plan

    path = plan.name(3, 2)
    entries = {
        (r["version"], int(r["index"])): analysis.events(dict(r))
        for r in trials
        if r["stage"] == "validation" and r["unit"] == path
    }
    names = sorted({label for label, _ in entries})
    check(len(entries) == 16 * len(names) == 272, "all assembly variants")
    fig = Figure(figsize=(WIDTH, 3.92))
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 25.8), ylim=(-1.1, 20.25))
    ax.axis("off")
    key = [
        ("No lift", "#e7edf1", 0.1),
        ("Lift only", "#abc8e0", 3.5),
        ("Placed, lost", "#eeaa79", 7.24),
        ("Placed, no loss", HOLD, 12.22),
    ]
    for name, color, start in key:
        ax.add_patch(Rectangle((start, 19.36), 0.63, 0.68, fc=color, ec="none"))
        ax.text(start + 0.84, 19.7, name, size=7.15, va="center")
    ax.plot(18.85, 19.7, marker="D", mec="white", mfc=INK, ms=4.4, mew=0.5)
    ax.text(19.3, 19.7, "Cap lift before loss", va="center", size=7.2)
    ax.text(0.06, 18.3, "Code", size=7.45, weight=700, va="center")
    for j in range(1, 17):
        ax.text(j + 1.55, 18.3, str(j), size=7.1, ha="center", va="center", color=SLATE)
    cols = [18.92, 20.72, 22.58, 24.78]
    for x, title in zip(cols, ("H", "Lift", "Seat", "Kept"), strict=True):
        ax.text(x, 18.3, title, ha="center", va="center", weight=700, size=7.45)
    for i, version in enumerate(names):
        y = 17.18 - i
        if version[0] in "EFGH" and version.endswith(".0"):
            ax.plot([0, 25.7], [y + 0.5] * 2, color=LINE, lw=0.55, zorder=0)
        important = version in ("E.0", "G.0", "H.0")
        weight = 700 if important else 400
        ax.text(0.06, y, version, size=7.15, weight=weight, va="center")
        rows = [entries[version, j] for j in range(1, 17)]
        for j, r in enumerate(rows, 1):
            check(r["outcome"] == "truncated", "complete comparison")
            level = (
                3 if r["placement_kept"] else 2 if r["placement_lost"] else 1 if r["lift"] else 0
            )
            ax.add_patch(Rectangle((j + 1.08, y - 0.436), 0.94, 0.872, fc=key[level][1], ec="none"))
            if r["ordered"]:
                ax.plot(j + 1.55, y, marker="D", ms=4.2, mfc=INK, mec="white", mew=0.6)
        for x, m in zip(cols, ("H", "lift", "next", "placement_kept"), strict=True):
            ax.text(
                x,
                y,
                str(sum(r[m] for r in rows)),
                ha="center",
                va="center",
                size=7.1,
                weight=weight,
            )
    ax.text(0.06, -0.65, "Assembly, second search", weight=700, size=7.35, va="center")
    ax.text(
        25.57,
        -0.65,
        "Columns 1–16 are the same selection scenes in every row",
        ha="right",
        color=SLATE,
        va="center",
        size=7.2,
    )
    return fig
