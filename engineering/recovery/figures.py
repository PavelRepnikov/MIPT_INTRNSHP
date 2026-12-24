"""Scientific figures for the repair report, generated solely from the exported tables."""

from collections import defaultdict

from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Patch
from matplotlib.ticker import MaxNLocator

from wrist.figures import INK, LINE, SLATE, WIDTH

from . import protocol as p
from .protocol import require

GREEN, BLUE, RUST, PURPLE = "#006952", "#194d8b", "#a23f1d", "#623e88"
PALETTE = ("#e5eaf2", "#dceee7", "#efe8f4")
NAMES = ("Masked", "Ordinary", "Context")


def pipeline(data):
    fig = Figure(figsize=(WIDTH, 1.71))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def box(x, y, w, h, top, lines, fill="#edf1ef"):
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle="round,pad=0.004,rounding_size=0.009",
                mutation_aspect=3,
                linewidth=0,
                facecolor=fill,
            )
        )
        ax.text(x + w / 2, y + h - 0.083, top, ha="center", va="center", weight="bold", fontsize=8)
        ax.text(
            x + w / 2,
            y + h / 2 - 0.055,
            lines,
            ha="center",
            va="center",
            linespacing=1.35,
            fontsize=7,
            color=SLATE,
        )

    def arrow(x, y, x2, y2):
        ax.annotate(
            "",
            xy=(x2, y2),
            xytext=(x, y),
            arrowprops={"arrowstyle": "-|>", "shrinkA": 0, "shrinkB": 0, "color": SLATE, "lw": 0.9},
        )

    flow = data["enrollment"]
    n, m = data["budget"]["selected"], data["budget"]["held_out"]
    box(
        0.006,
        0.22,
        0.187,
        0.61,
        f"{flow['by_arm']['parent']['assigned']} drafts",
        "Eight challenges\nper program\n\nKeep locatable\nexceptions",
    )
    box(
        0.228,
        0.22,
        0.18,
        0.61,
        f"{n} parents",
        "Shuffle once\nbefore selection\n\nUse the same code\nin all three arms",
    )
    arrow(0.197, 0.525, 0.223, 0.525)
    for i, (name, desc) in enumerate(
        zip(
            NAMES,
            ("Hide class and line", "Keep class and line", "Add camera flags and code"),
            strict=True,
        )
    ):
        y = 0.705 - 0.315 * i
        box(0.45, y, 0.247, 0.27, name, desc, PALETTE[i])
        entry = 0.525 + (1 - i) * 0.179
        arrow(0.412, entry, 0.444, y + 0.135)
        arrow(0.701, y + 0.135, 0.742, entry)
    box(
        0.75,
        0.22,
        0.244,
        0.61,
        "Gate each revision",
        f"Fewer faults and every\nchallenge win retained\n\nCompare on {m} new\nlayouts per parent",
    )
    return fig


def assessment(data):
    """Report retained insertions even when all paired changes are zero."""
    stats = data["registered"]
    fig = Figure(figsize=(WIDTH, 3.83))
    methods = [stats["deployed"][a] for a in p.ARMS]
    win = fig.add_axes((0.012, 0.62, 0.443, 0.29))
    errors = fig.add_axes((0.505, 0.62, 0.483, 0.29))
    for ax, title in (
        (win, "A   Insertions relative to the parent"),
        (errors, "B   Faults relative to the parent"),
    ):
        ax.set_title(title, loc="left", weight="bold", fontsize=8, color=INK, pad=8)
        ax.set(xlim=(0, 1), ylim=(3.4, -1.0))
        ax.axis("off")
        for i, name in enumerate(NAMES):
            ax.text(0, i + 0.44, name, ha="left", va="center", fontsize=7.1)
            ax.axhline(i - 0.07, color=LINE, lw=0.5)
        ax.axhline(2.94, color=LINE, lw=0.5)
    for x, label, key in (
        (0.42, "Kept", "wins_kept"),
        (0.67, "Gained", "wins_gained"),
        (0.91, "Lost", "wins_lost"),
    ):
        win.text(x, -0.56, label, ha="center", va="center", fontsize=7, color=SLATE)
        for i, item in enumerate(methods):
            win.text(
                x, i + 0.44, f"{item[key]:,}", ha="center", va="center", fontsize=8, weight="bold"
            )
    cleared = [r["parent_fault_to_success"] + r["parent_fault_to_clean_failure"] for r in methods]
    errors.text(0.27, -0.56, "Cleared", ha="left", va="center", fontsize=7, color=SLATE)
    errors.text(0.93, -0.56, "New", ha="center", va="center", fontsize=7, color=SLATE)
    for i, (r, value) in enumerate(zip(methods, cleared, strict=True)):
        width = 0.46 * value / max(1, max(cleared))
        errors.barh(i + 0.44, width, left=0.27, height=0.52, color=GREEN)
        errors.text(0.286 + width, i + 0.44, f"{value:,}", va="center", color=GREEN, fontsize=7.5)
        errors.text(0.93, i + 0.44, f"{r['new_fault']:,}", ha="center", va="center", fontsize=8)
    wins = stats["primary"]["net_by_parent"]
    faults = stats["secondary"]["net_by_parent"]
    n = len(wins)
    require(n == len(faults) == stats["parents"], "paired figure rows")
    top = fig.add_axes((0.107, 0.436, 0.865, 0.086))
    bottom = fig.add_axes((0.107, 0.133, 0.865, 0.264))
    top.set_title(
        "C   Change with added context compared with ordinary feedback",
        loc="left",
        fontsize=8,
        weight="bold",
        color=INK,
        pad=10,
    )
    step = max(1, round(n / 9))
    ticks = [1, *[i for i in range(step, n, step) if min(i - 1, n - i) >= step * 0.55], n]
    for ax, net, caption in ((top, wins, "Extra wins"), (bottom, faults, "Fewer faults")):
        ax.axhline(0, color=SLATE, lw=0.6)
        bound = max(1, max(map(abs, net)))
        ax.set(xlim=(0.35, n + 0.65), ylim=(-1.12 * bound, 1.12 * bound))
        ax.set_yticks([-bound, 0, bound] if ax is bottom or any(net) else [0])
        ax.set_xticks(ticks if ax is bottom else [])
        ax.grid(axis="y", lw=0.4, color=LINE)
        ax.tick_params(length=0, pad=3, labelsize=7)
        ax.spines["bottom"].set_visible(False)
        ax.text(
            -0.005,
            1.1 if ax is bottom else 0.95,
            caption,
            ha="right",
            va="center",
            fontsize=6.9,
            transform=ax.transAxes,
            color=SLATE,
        )
        for i, x in enumerate(net, 1):
            color = GREEN if x > 0 else RUST if x < 0 else "#849798"
            if x:
                ax.plot([i, i], [0, x], color=color, lw=1)
            ax.plot(i, x, marker="o", ms=3.8 if x else 2.4, color=color)
    bottom.set_xlabel("Parent in randomized order")
    return fig


def progress(rows):
    """Best challenge performance and protected outcome after one revision per arm."""
    groups = defaultdict(dict)
    for r in rows:
        groups[r["slot"]][r["arm"]] = r
    positions = 8 * len(groups)
    values = {}
    for arm in p.ARMS:
        best = guarded = baseline = 0
        for group in groups.values():
            before = int(group["parent"]["challenge_wins"])
            after = int(group[arm]["challenge_wins"])
            baseline += before
            best += max(before, after)
            guarded += after if group[arm]["gate"] == "adopt" else before
        require(baseline <= guarded <= best, "challenge monotonicity")
        values[arm] = {
            name: 100 * n / positions
            for name, n in [("baseline", baseline), ("best", best), ("guarded", guarded)]
        }
    return values


def effort(rows):
    fig = Figure(figsize=(WIDTH, 2.01))
    values = progress(rows)
    series = [
        ("baseline", "best", "o", "-", GREEN, "Best insertion rate"),
        ("parent_faults", "faults", "s", "--", RUST, "Faults after gate"),
    ]
    if any(v["best"] != v["guarded"] for v in values.values()):
        series.append(("baseline", "guarded", "^", ":", BLUE, "Used insertion rate"))
    parent = {r["slot"]: int(r["challenge_faults"]) for r in rows if r["arm"] == "parent"}
    for i, (name, arm) in enumerate(zip(NAMES, p.ARMS, strict=True)):
        ax = fig.add_axes((0.082 + i * 0.309, 0.241, 0.262, 0.543))
        r = values[arm]
        n = 8 * len(parent)
        r["parent_faults"] = 100 * sum(parent.values()) / n
        r["faults"] = (
            100
            * sum(
                int(t["challenge_faults"]) if t["gate"] == "adopt" else parent[t["slot"]]
                for t in rows
                if t["arm"] == arm
            )
            / n
        )
        require(r["faults"] <= r["parent_faults"], "fault gate")
        ax.set_title(name, fontsize=8.2, weight="bold", loc="left", pad=6)
        for initial, end, marker, style, col, _ in series:
            ax.plot([8, 16], [r[initial], r[end]], marker=marker, ms=4, color=col, ls=style, lw=1.2)
        for x, y in [(8, r["parent_faults"]), (16, r["faults"])]:
            if 12 < y < 88:
                ax.annotate(
                    f"{y:.1f}",
                    (x, y),
                    xytext=(0, 5),
                    textcoords="offset points",
                    ha="center",
                    color=RUST,
                    fontsize=7,
                )
        ax.set(xlim=(6.3, 17.7), ylim=(-6, 102), xticks=[8, 16], yticks=[0, 25, 50, 75, 100])
        ax.tick_params(length=0, pad=3, labelsize=7)
        ax.grid(axis="y", lw=0.45, color=LINE)
        if i == 0:
            ax.set_ylabel("Challenge episodes (%)")
        if i == 1:
            ax.set_xlabel("Reserved simulator positions per parent", labelpad=2.3)
    fig.legend(
        handles=[
            Line2D([], [], marker=marker, ls=style, color=col, lw=1, ms=4, label=title)
            for _, _, marker, style, col, title in series
        ],
        frameon=False,
        ncol=len(series),
        loc="upper right",
        bbox_to_anchor=(0.992, 1.025),
        fontsize=7,
    )
    return fig


def transfers(data):
    counts = data["registered"]["deployed"]
    fig = Figure(figsize=(WIDTH, 1.54))
    ax = fig.add_axes((0.101, 0.21, 0.766, 0.515))
    rows = [
        ("parent_fault_to_success", "Insertion", GREEN),
        ("parent_fault_to_clean_failure", "Completed failure", "#92bdd1"),
        ("fault_persisted", "Another fault", RUST),
        ("parent_fault_unobserved", "Missing", SLATE),
    ]
    for i, arm in enumerate(p.ARMS):
        x = 0
        for key, _, color in rows:
            length = counts[arm][key]
            if length:
                ax.barh(i, length, left=x, height=0.69, color=color)
            if length > 0.083 * counts["parent"]["faults"]:
                ax.text(
                    x + length / 2,
                    i,
                    f"{length:,}",
                    ha="center",
                    va="center",
                    fontsize=7,
                    color=INK if key == "parent_fault_to_clean_failure" else "white",
                )
            x += length
        require(x == counts["parent"]["faults"], "fault transitions")
        ax.text(
            1.09,
            i,
            counts[arm]["parent_fault_to_success"],
            transform=ax.get_yaxis_transform(),
            va="center",
            ha="center",
            weight="bold",
            color=GREEN,
            fontsize=7.5,
        )
    ax.text(1.09, 1.2, "Inserted", transform=ax.transAxes, ha="center", weight="bold", fontsize=7.2)
    ax.set(yticks=range(3), yticklabels=NAMES, ylim=(2.61, -0.61), xlim=(0, max(1, x)))
    ax.tick_params(length=0, pad=3, labelsize=7)
    ax.grid(axis="x", lw=0.4, color=LINE)
    ax.xaxis.set_major_locator(MaxNLocator(nbins=7, integer=True))
    ax.legend(
        handles=[
            Patch(color=c, label=t) for key, t, c in rows if any(counts[a][key] for a in p.ARMS)
        ],
        loc="upper left",
        bbox_to_anchor=(0, 1.37),
        ncol=4,
        fontsize=7,
        frameon=False,
        borderaxespad=0,
    )
    return fig
