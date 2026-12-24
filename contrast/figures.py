"""Static figures for the registered comparison. All counts come from the audit tables."""

from collections import Counter
from statistics import mean

from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Rectangle

from discovery.design import check
from wrist.figures import INK, LINE, SLATE, WIDTH

from . import stats

TEAL, RUST, BLUE = "#007467", "#aa4719", "#3a5774"
MINT, SAND, LIGHT = "#ddf2eb", "#fbe9d8", "#eef3f6"
ARMS = {"standard": ("Standard", RUST, "s"), "paired": ("Paired", TEAL, "o")}
TASKS = {"peg": "Insertion", "assembly": "Assembly"}


def pipeline():
    fig = Figure(figsize=(WIDTH, 2.52))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 100), ylim=(0, 100))
    ax.axis("off")

    def box(x, y, w, h, top, lines, fill=LIGHT, col=INK):
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle="round,pad=.22,rounding_size=1.6",
                edgecolor="none",
                facecolor=fill,
            )
        )
        ax.text(x + w / 2, y + h - 5, top, ha="center", va="top", size=8, weight="bold", color=col)
        ax.text(x + w / 2, y + 5, lines, ha="center", va="bottom", fontsize=7.1, linespacing=1.31)

    def arrow(x, y, x2, y2, c=SLATE):
        ax.annotate(
            "",
            xy=(x2, y2),
            xytext=(x, y),
            arrowprops={"arrowstyle": "-|>", "lw": 1.1, "color": c, "shrinkA": 0, "shrinkB": 0},
        )

    ax.text(0.6, 95, "1    One archive", weight="bold", size=8.3)
    ax.text(24, 95, "2    Two independent histories", weight="bold", size=8.3)
    ax.text(78.5, 95, "3    Freeze and test", weight="bold", size=8.3)
    ax.text(
        24, 86, "Three rounds per history, the same six starts each time", color=SLATE, size=7.2
    )
    box(0.6, 31, 18.3, 45, "Archive A + B", "Parent + 3 variants\n6 fresh starts\nCross-task X")
    for y, k, desc, fill in (
        (51, "standard", "Within-version\nhand samples", SAND),
        (16, "paired", "Parent + variants\non a shared scene", MINT),
    ):
        label, color, _ = ARMS[k]
        box(24, y, 20.5, 31, label, desc, fill, color)
        box(
            48.5,
            y,
            26,
            31,
            "DeepSeek + simulation",
            "Program and alternatives\nAction and effect reports",
            fill,
            color,
        )
        arrow(19.25, 54, 23.5, y + 15, color)
        arrow(45.1, y + 18, 47.9, y + 18, color)
        arrow(47.9, y + 10, 45.1, y + 10, color)
        arrow(75, y + 15, 78, 54, color)
    box(
        78.5,
        31,
        20.7,
        45,
        "Select per arm",
        "12 starts per version\nOne new winner each\n128 test starts",
    )
    ax.text(
        50,
        5.2,
        "5 searches × 2 tasks × 2 arms × 3 calls = 60 requests    /    Only native completion counts",
        ha="center",
        color=SLATE,
        size=7.3,
    )
    return fig


def grid(ax):
    ax.tick_params(length=0, pad=3, labelsize=7.2, colors=SLATE)
    ax.spines["bottom"].set_visible(False)
    ax.set_axisbelow(True)


def legend(fig, x=0.77, y=0.98, archive=False):
    markers = [
        Line2D([], [], color=c, linestyle="", marker=m, markersize=5, label=t)
        for t, c, m in ARMS.values()
    ]
    if archive:
        markers.append(
            Line2D([], [], color=BLUE, linestyle="", marker="|", markersize=7, label="Archive B.0")
        )
    fig.legend(
        handles=markers,
        loc="center",
        bbox_to_anchor=(x, y),
        frameon=False,
        ncol=len(markers),
        fontsize=7.4,
        handletextpad=0.1,
        columnspacing=1.2,
    )


def learning(rows):
    fig = Figure(figsize=(WIDTH, 3.54))
    fig.text(0.017, 0.954, "Best per-metric rate on six training starts", size=8.3, weight="bold")
    legend(fig, 0.825, 0.963)
    for j, (field, title) in enumerate(
        (("best", "Task solved"), ("best_lift", "Target lifted"), ("best_next", "Next event"))
    ):
        for k, (task, label) in enumerate(TASKS.items()):
            left = 0.074 + j * 0.318
            bottom = 0.56 - k * 0.425
            ax = fig.add_axes((left, bottom, 0.27, 0.273))
            grid(ax)
            ax.set_xlim(-0.21, 3.24)
            ax.set_ylim(-10, 110)
            ax.grid(axis="y", color=LINE, lw=0.6)
            ax.set_yticks([0, 50, 100])
            ax.set_xticks(range(4))
            if j:
                ax.tick_params(labelleft=False)
            else:
                ax.set_ylabel(label + " (%)", labelpad=1.5)
            if k == 0:
                ax.set_title(title, pad=4, loc="left", weight="bold", size=7.7)
            for arm, (_, col, shape) in ARMS.items():
                sample = [r for r in rows if r["task"] == task and r["arm"] == arm]
                check(
                    Counter(x["calls"] for x in sample) == Counter(dict.fromkeys(range(4), 5)),
                    "five searches per point",
                )
                y = [100 * mean(r[field] for r in sample if r["calls"] == i) / 6 for i in range(4)]
                check(y == sorted(y), "best so far")
                ax.plot(
                    range(4),
                    y,
                    marker=shape,
                    lw=1.45 if arm == "standard" else 1.15,
                    ms=6 if arm == "standard" else 3.8,
                    ls="--" if arm == "paired" else "-",
                    color=col,
                    markeredgewidth=0.55,
                    markeredgecolor="white",
                    clip_on=False,
                )
                # The zero-height baseline is an observed value, not a missing curve.
                if k == 1 and j == 1:
                    ax.set_xlabel("DeepSeek requests per arm", labelpad=3)
    return fig


def heldout(pairs):
    fig = Figure(figsize=(WIDTH, 3.63))
    fig.text(0.012, 0.954, "Each row is one matched search", weight="bold", size=8.5)
    legend(fig, 0.71, 0.961, True)
    fields = (
        ("success", "Solved"),
        ("fault", "Faults"),
        ("lift", "Lifted"),
        ("next", "Next event"),
    )
    for j, (metric, title) in enumerate(fields):
        rows = {
            r["case"]: r for r in pairs if r["comparison"] == stats.BOTH and r["metric"] == metric
        }
        archive = {
            r["case"]: r["base"]
            for r in pairs
            if r["comparison"] == "paired_minus_B" and r["metric"] == metric
        }
        check(len(rows) == len(archive) == 10, "all search pairs")
        ax = fig.add_axes((0.10 + 0.225 * j, 0.132, 0.197, 0.72))
        ax.set_title(title, loc="left", size=7.8, weight="bold", pad=5)
        grid(ax)
        ax.set_xlim(-6, 106)
        ax.set_ylim(10.65, 0.35)
        ax.set_xticks([0, 50, 100])
        ax.set_yticks(range(1, 11))
        ax.tick_params(labelleft=j == 0)
        ax.grid(axis="x", lw=0.6, color=LINE)
        ax.axhline(5.5, color=SLATE, lw=0.65)
        for i, row in sorted(rows.items()):
            x = 100 * row["base"] / 128
            y = 100 * row["candidate"] / 128
            ax.plot([x, y], [i, i], color="#8c9ea0", lw=1.1)
            ax.plot(100 * archive[i] / 128, i, marker="|", ms=9, mew=1.1, color=BLUE)
            ax.plot(x, i, marker="s", ms=6.6, color=RUST, mec="white", mew=0.45)
            ax.plot(y, i, marker="o", ms=3.9, color=TEAL, mec="white", mew=0.42)
    for y, label in ((0.673, "Insertion"), (0.316, "Assembly")):
        fig.text(0.023, y, label, rotation=90, ha="center", va="center", weight="bold", size=7.4)
    fig.text(0.54, 0.023, "Fraction of 128 held-out starts (%)", ha="center", size=7.3, color=SLATE)
    return fig


def exposure(rows):
    fig = Figure(figsize=(WIDTH, 2.67))
    fig.text(0.013, 0.935, "Hand samples on both sides of a comparison", weight="bold", size=8.35)
    legend(fig, 0.827, 0.946)
    labels = (
        "Parent vs child",
        "Both lifted, one advanced",
        "Only one lifted",
        "Two sibling variants",
    )
    types = (
        ("parent", "any"),
        ("parent", "different_next"),
        ("parent", "different_lift"),
        ("sibling", "any"),
    )
    for j, (phase, title) in enumerate((("first", "First round"), ("later", "Later histories"))):
        ax = fig.add_axes((0.32 + j * 0.351, 0.16, 0.241, 0.624))
        ax.set_title(title, loc="left", size=7.8, pad=6, weight="bold")
        ax.set_xlim(0, 100)
        ax.set_ylim(3.55, -0.55)
        grid(ax)
        ax.set_yticks(range(4), labels)
        ax.tick_params(labelleft=j == 0, pad=5)
        ax.set_xticks([0, 50, 100])
        ax.grid(axis="x", lw=0.5, color=LINE)
        ax.axhline(0.5, lw=0.6, color=LINE)
        for y, (kind, group) in enumerate(types):
            choice = next(
                (
                    r
                    for r in rows
                    if r["kind"] == kind
                    and r["group"] == group
                    and r["phase"] == phase
                    and r["task"] == "all"
                    and r["arm"] == "all"
                ),
                None,
            )
            for offset, arm in ((-0.17, "standard"), (0.17, "paired")):
                total = choice["pairs" if not j else "rows"] if choice else 0
                count = choice[arm + ("_pairs" if not j else "_rows")] if choice else 0
                tone = ARMS[arm][1]
                ax.barh(y + offset, 100 * count / total if total else 0, height=0.26, color=tone)
                ax.text(
                    102,
                    y + offset,
                    f"{count}/{total}" if total else "n/a",
                    ha="left",
                    va="center",
                    size=6.8,
                    color=tone,
                    clip_on=False,
                )
    fig.text(0.58, 0.018, "Comparisons with samples (%)", ha="center", size=7.4, color=SLATE)
    return fig


def reporting(rows):
    fig = Figure(figsize=(WIDTH, 2.69))
    fig.text(0.018, 0.934, "What did the self-check record?", size=8.35, weight="bold")
    fig.text(0.99, 0.934, "Validation  /  new programs", size=7.3, ha="right", color=SLATE)
    groups = (
        ("fault", "Fault", "#ab5021"),
        ("missing", "No usable R", "#c5ced5"),
        ("inactive", "R observed, never 1", "#728696"),
        ("no_later_check", "No later check", "#e6bd77"),
        ("negative", "Later negatives", "#81b5a7"),
        ("positive", "Later positive", "#00665c"),
    )
    ax = fig.add_axes((0.283, 0.32, 0.615, 0.54))
    grid(ax)
    ax.set(xlim=(0, 100), ylim=(3.6, -0.6))
    ax.set_xticks([0, 25, 50, 75, 100], [str(v) + "%" for v in (0, 25, 50, 75, 100)])
    labels = []
    for i, (task, arm) in enumerate((t, a) for t in TASKS for a in ARMS):
        row = next(
            r for r in rows if r["stage"] == "validation" and r["task"] == task and r["arm"] == arm
        )
        labels.append(TASKS[task] + " · " + ARMS[arm][0])
        left = 0
        for key, _, color in groups:
            n = row["unknown"] + row["no_record"] if key == "missing" else row[key]
            width = n * 100 / row["n"] if row["n"] else 0
            ax.barh(i, width, left=left, color=color, height=0.65)
            left += width
        ax.text(101.6, i, f"n={row['n']}", color=SLATE, size=6.9, va="center")
    ax.set_yticks(range(4), labels)
    ax.axhline(1.5, color=LINE, lw=0.6)
    for i, (_, name, color) in enumerate(groups):
        x = 0.045 + (i % 3) * 0.318
        y = 0.139 - (i // 3) * 0.083
        fig.add_artist(Rectangle((x, y), 0.021, 0.044, transform=fig.transFigure, facecolor=color))
        fig.text(x + 0.03, y + 0.019, name, va="center", size=7.05)
    return fig


def aperture(movies, directory, rows, snapshots):
    """Align the first reported effect in case 7 D.0 with the changing finger gap."""
    from lessons.figures import spectator

    pair = next(g for g in movies["pairs"] if "aperture" in g["reasons"])
    trial = pair["clips"][0]
    check(
        (pair["case"], pair["index"], pair["stage"], trial["version"]) == (7, 3, "fork", "D.0")
        and trial["effect_at"] == 45,
        "case 7 training illustration",
    )
    film = next(f for f in movies["items"] if f["record"] == trial["record"])
    check(
        all(film["hand"][i][2:] == entry[:2] for i, entry in snapshots[trial["record"]].items()),
        "same replay and hand window",
    )
    fig = Figure(figsize=(WIDTH, 2.52))
    fig.text(0.012, 0.936, "Assembly  /  D.0, case 7", weight="bold", size=8.1)
    fig.text(0.574, 0.936, "Finger gap around the report", weight="bold", size=8.1)
    images = spectator(film, [45, 55], directory)
    for k, pic in enumerate(images):
        left = 0.012 + k * 0.247
        ax = fig.add_axes((left, 0.19, 0.24, 0.653))
        ax.imshow(pic)
        ax.set_axis_off()
        fig.text(
            left,
            0.109,
            ("Step 45   /   first L", "Step 55   /   L + 10")[k],
            size=7.6,
            weight="bold",
        )
        fig.text(left, 0.034, ("53 mm opening", "3 mm opening")[k], size=7.4, color=SLATE)
    ax = fig.add_axes((0.585, 0.226, 0.399, 0.538))
    ax.set(xlim=(-5.25, 10.25), ylim=(-3, 86), xticks=(-5, 0, 5, 10), yticks=(0, 20, 40, 60, 80))
    ax.tick_params(length=0, pad=3, labelsize=7)
    ax.spines[:].set_visible(False)
    ax.grid(axis="y", color=LINE, lw=0.6)
    ax.set_axisbelow(True)
    ax.axvline(0, color=SLATE, lw=0.95, ls=(0, (2, 2)))
    ax.axhline(5, color=SLATE, lw=0.7)
    handles = []
    for j, (stage, title, col) in enumerate(
        (("fork", "Training", BLUE), ("validation", "Validation", RUST))
    ):
        series = [r for r in rows if r["stage"] == stage and r["positive"]]
        for r in series:
            s = snapshots[r["record"]]
            times = [k - r["effect_at"] for k in s]
            ax.plot(
                times,
                [v[1] for v in s.values()],
                color=col,
                alpha=0.68,
                lw=1,
                ls="--" if j else "-",
            )
        handles.append(
            Line2D(
                [], [], color=col, lw=1.3, ls="--" if j else "-", label=f"{title} ({len(series)})"
            )
        )
    ax.legend(
        handles=handles,
        ncol=2,
        loc="lower center",
        bbox_to_anchor=(0.5, 1.008),
        frameon=False,
        fontsize=6.9,
        handlelength=1.5,
        handletextpad=0.4,
        columnspacing=1.2,
    )
    lifted = sum(int(r["lift"]) for r in rows if r["positive"])
    missed = sum(r["positive"] for r in rows) - lifted
    check((lifted, missed) == (2, 16), "lift groups")
    for height, label, col in ((39, f"{lifted} lifts", RUST), (11, f"{missed} without lift", INK)):
        ax.text(10, height, label, va="bottom", ha="right", fontsize=7, weight="bold", color=col)
    ax.set_xlabel("Actions relative to first L", fontsize=7.5, labelpad=5)
    ax.set_ylabel("mm", fontsize=7.3, labelpad=1.5)
    return fig


def transfer(scores, controls):
    """Report the preselected control (diamond) and all timing checks (dots)."""
    means = {(r["source"], r["target"]): r for r in scores if r["unit"] == "mean"}
    means["both", "both"] = next(
        r for r in controls if r["source"] == "both" and int(r["draw"]) == 0
    )
    cases = (
        ("peg", "assembly", "Insertion → Assembly"),
        ("assembly", "peg", "Assembly → Insertion"),
        ("both", "both", "Mean transfer"),
        ("peg", "peg", "Insertion → Insertion"),
        ("assembly", "assembly", "Assembly → Assembly"),
    )
    fig = Figure(figsize=(WIDTH, 2.38))
    fig.text(0.014, 0.93, "Can hand observations identify a lift?", size=8.35, weight="bold")
    fig.text(0.99, 0.93, "Validation  /  new programs with R", ha="right", color=SLATE, size=7.3)
    fig.text(0.014, 0.802, "Fit → Evaluate", weight="bold", size=7.2)
    for x, label in zip(
        (0.304, 0.404, 0.502, 0.622), ("Base", "Random", "Event", "Difference"), strict=True
    ):
        fig.text(x, 0.802, label, ha="right", size=7.2, weight="bold")
    ax = fig.add_axes((0.654, 0.224, 0.325, 0.532))
    grid(ax)
    ax.set(xlim=(-0.150, 0.057), ylim=(4.5, -0.5))
    ax.set_yticks([])
    ax.set_xticks([-0.14, -0.07, 0, 0.05], ["−0.14", "−0.07", "0", "+0.05"])
    ax.axvline(0, color=SLATE, linewidth=0.7)
    ax.set_title("Random − event Brier score", size=7.2, weight="bold", pad=8)
    for y, (a, b, lab) in enumerate(cases):
        row = means[a, b]
        row_y = 0.224 + 0.532 * (4.5 - y) / 5
        if a == "both":
            fig.add_artist(
                Rectangle(
                    (0.005, row_y - 0.05),
                    0.63,
                    0.10,
                    transform=fig.transFigure,
                    facecolor=LIGHT,
                    zorder=-1,
                )
            )
            ax.axhspan(y - 0.47, y + 0.47, color=LIGHT, zorder=-1)
        fig.text(
            0.014, row_y, lab, va="center", size=7.3, weight="bold" if a == "both" else "normal"
        )
        for x, m in zip((0.304, 0.404, 0.502), ("base", "control", "event"), strict=True):
            fig.text(x, row_y, f"{float(row[m]):.4f}", ha="right", va="center", size=7.3)
        delta = float(row["control_minus_event"])
        color = TEAL if delta > 0 else RUST
        fig.text(
            0.622,
            row_y,
            f"{delta:+.4f}".replace("-", "−"),
            ha="right",
            va="center",
            size=7.3,
            color=color,
            weight="bold",
        )
        dots = [
            float(r["control_minus_event"])
            for r in controls
            if r["source"] == a and r["target"] == b and int(r["draw"])
        ]
        check(len(dots) == (16 if a != b or a == "both" else 0), "timing sensitivity rows")
        ax.scatter(
            dots,
            [y + ((k * 7) % 16 - 7.5) * 0.045 for k in range(len(dots))],
            s=7,
            lw=0,
            color=BLUE,
            alpha=0.72,
        )
        ax.plot([0, delta], [y, y], color=color, lw=1.2)
        ax.scatter(
            [delta], [y], s=27, marker="D", edgecolor="white", linewidth=0.65, color=color, zorder=3
        )
    fig.text(
        0.014,
        0.118,
        "A lower Brier score is better. Positive differences favor event timing.",
        color=SLATE,
        size=7.1,
    )
    fig.text(
        0.014,
        0.038,
        "Diamonds show the planned comparison. Dots use 16 additional draws of random times on the same records.",
        color=SLATE,
        size=7.1,
    )
    return fig
