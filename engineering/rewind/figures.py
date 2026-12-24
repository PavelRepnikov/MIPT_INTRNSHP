"""Print figures for the peg rewind paper. The inputs come from the journal exports."""

import numpy as np
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Rectangle
from matplotlib.ticker import MaxNLocator

from wrist.figures import INK, LINE, SLATE, WIDTH

TEAL, RUST, BLUE = "#006858", "#a13e1d", "#25558b"
PALE, MINT = "#edf2f1", "#def2e9"


def pipeline(stats):
    """What is shared at the fork, and when the future outcome is unavailable."""
    selected = stats["search"]["selected"]
    fig = Figure(figsize=(WIDTH, 1.7))
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 484), ylim=(122, 0))
    ax.axis("off")

    def block(x, y, w, h, title, caption, fill=PALE, color=INK):
        ax.add_patch(
            FancyBboxPatch(
                (x, y), w, h, boxstyle="round,pad=0,rounding_size=2", linewidth=0, facecolor=fill
            )
        )
        mid = y + h / 2
        ax.text(x + w / 2, mid - 5, title, ha="center", va="center", weight="bold", color=color)
        ax.text(x + w / 2, mid + 5.5, caption, ha="center", va="center", fontsize=7, color=SLATE)

    def arrow(a, b):
        ax.annotate(
            "",
            xy=b,
            xytext=a,
            arrowprops={
                "arrowstyle": "-|>",
                "color": SLATE,
                "lw": 0.9,
                "shrinkA": 0,
                "shrinkB": 0,
                "mutation_scale": 7,
            },
        )

    ax.text(0, 8, "A    Search on known timeouts", weight="bold", color=TEAL)
    ax.text(484, 8, "Development only", ha="right", color=SLATE, size=7.1)
    block(0, 16, 104, 35, "10 programs", f"{stats['screen']['scenes']} fresh layouts")
    block(120, 16, 98, 35, "40 stalls", "4 per program")
    block(234, 16, 123, 35, "Replay to warning", "2 references + 30 draws")
    block(373, 16, 111, 35, f"Choose move {selected}", "Rank numerical draws", MINT, TEAL)
    for x in (104, 218, 357):
        arrow((x + 2, 33.5), (x + 14, 33.5))
    ax.plot([0, 484], [61, 61], lw=0.8, color=LINE)
    ax.text(0, 76, "B    Apply the frozen choice", weight="bold", color=TEAL)
    ax.text(
        484, 76, "Every start counts, including original wins", ha="right", color=SLATE, size=7.1
    )
    block(0, 83, 104, 35, "20 programs", "64 shared layouts")
    block(120, 83, 98, 35, "Camera warning?", "By command 80")
    block(234, 83, 123, 35, f"Yes  /  Move {selected} once", "No  /  Keep original", MINT, TEAL)
    block(373, 83, 111, 35, "Pair outcomes", "Count gains and losses")
    for x in (104, 218, 357):
        arrow((x + 2, 100.5), (x + 14, 100.5))
    return fig


def grid(cases, budget, chosen):
    """All matched alternatives at left, expected opportunity counts at right."""
    fig = Figure(figsize=(WIDTH, 2.85))
    ax = fig.add_axes((0.058, 0.172, 0.471, 0.687))
    fig.text(0.004, 0.946, "A    Every branch on 40 known stalls", weight="bold", size=8.1)
    fig.text(0.602, 0.946, "B    Search budget", weight="bold", size=8.1)
    x, y = np.meshgrid(np.arange(32), np.arange(len(cases)))
    wins = np.array([[i in case["winners"] for i in range(32)] for case in cases])
    ax.scatter(x, y, s=12.4, marker="s", linewidth=0, c="#dde6e3")
    ax.scatter(x[wins], y[wins], s=13, marker="s", linewidth=0, color=TEAL)
    for cut in np.arange(3.5, len(cases) - 1, 4):
        ax.axhline(cut, lw=0.58, color="white")
    for sep in (1.5, 16.5):
        ax.axvline(sep, lw=0.65, color=SLATE)
    ax.add_patch(Rectangle((chosen - 0.47, -0.68), 0.94, 40.36, fc="none", ec=RUST, lw=1.1))
    ax.set(xlim=(-0.5, 31.5), ylim=(39.7, -0.75))
    ax.set_xticks([0, 2, 5, 10, 15, 17, chosen, 25, 30])
    ax.set_yticks(np.arange(1.5, 40, 4), [f"P{r['parent']:02}" for r in cases[::4]])
    ax.tick_params(length=0, labelsize=6.9, pad=2)
    ax.set_xlabel("Movement index", labelpad=3)
    for tick in ax.get_xticklabels():
        if tick.get_text() == str(chosen):
            tick.set_color(RUST)
            tick.set_weight("bold")
    for a, b, name in ((-0.4, 1.4, "Ref."), (1.6, 16.4, "Broad"), (16.6, 31.4, "Narrow")):
        ax.text((a + b) / 2, -1.6, name, size=6.6, ha="center", va="bottom", color=SLATE)
    ax.spines["bottom"].set_visible(False)
    ax = fig.add_axes((0.613, 0.172, 0.362, 0.687))
    for key, color, style in (("expected_cases", TEAL, "-"), ("expected_best_single", BLUE, "--")):
        trials = [r["executions"] for r in budget]
        result = [r[key] for r in budget]
        ax.plot(trials, result, c=color, lw=1.45, ls=style)
        ax.plot(trials[-1], result[-1], "o", ms=3.5, color=color)
        ax.text(
            trials[-1] + 40,
            result[-1],
            f"{result[-1]:.0f}",
            color=color,
            va="center",
            weight="bold",
        )
    ax.set(xlim=(0, 1360), ylim=(0, 18), xticks=[0, 400, 800, 1200], yticks=[0, 4, 8, 12, 16])
    ax.grid(axis="y", color=LINE, lw=0.6)
    ax.tick_params(length=0, labelsize=7, pad=2)
    ax.text(176, 16.8, "Any draw", color=TEAL, weight="bold")
    ax.text(475, 5.25, "Best single draw", color=BLUE, weight="bold")
    ax.set_ylabel("Stalls recovered", labelpad=1.5)
    ax.set_xlabel("Numerical simulator trials", labelpad=3)
    return fig


def traces(cases, examples, chosen):
    """Keep the original horizon in each example and mark the first new command."""
    fig = Figure(figsize=(WIDTH, 2.10))
    for i, item in enumerate(examples[:3]):
        case = next(
            c for c in cases if (c["parent"], c["scene"]) == (item["parent"], item["scene"])
        )
        cut = case["trigger"]
        ax = fig.add_axes((0.082 + 0.312 * i, 0.255, 0.276, 0.55))
        suffix = case["gap"]["suffixes"]
        initial = case["gap"]["prefix"][-6:]
        ax.axvline(0, color=RUST, lw=0.8, ls=":")
        ax.axvspan(0, 6, color="#f7e9dd", zorder=-1)
        ax.plot(np.arange(-5, 1), initial, color=SLATE, lw=1.1)
        moves = [(-1, SLATE, "--"), (chosen, TEAL, "-")]
        if not case["selected"] and case["winners"]:
            moves.append((case["winners"][0], BLUE, "-."))
        for index, color, ls in moves:
            ys = [initial[-1], *suffix[str(index)]]
            ax.plot(range(len(ys)), ys, ls=ls, color=color, lw=1.3)
            if ys[-1] == 0:
                ax.plot(len(ys) - 1, 0, "o", color=color, ms=3.65, clip_on=False)
        final = 100 - cut
        ax.set(xlim=(-5, final), ylim=(0, 165), yticks=[0, 50, 100, 150])
        ax.set_xticks(range(0, final + 1, 10 if final < 48 else 15))
        if i == 0:
            ax.set_ylabel("Gap to success (mm)", labelpad=2)
        else:
            ax.set_yticklabels([])
        ax.grid(axis="y", color=LINE, lw=0.52)
        ax.tick_params(length=0, labelsize=6.9, pad=2.2)
        name = ("Selected move wins", "All 32 miss", "Another draw wins")[i]
        ax.set_title(f"{'ABC'[i]}   {name}", loc="left", weight="bold", fontsize=7.5, pad=12)
        ax.text(
            0,
            1.035,
            f"P{case['parent']:02}  ·  scene {case['scene']}  ·  t = {cut}",
            transform=ax.transAxes,
            color=SLATE,
            size=6.7,
        )
    other = next(c["winners"][0] for c in cases if not c["selected"] and c["draw_wins"])
    fig.text(0.53, 0.108, "Commands since warning", ha="center", fontsize=7.3, color=SLATE)
    fig.legend(
        [
            Line2D([], [], color=c, linestyle=s, lw=1.35)
            for c, s in [(SLATE, "--"), (TEAL, "-"), (BLUE, "-."), (RUST, ":")]
        ],
        ["Original", f"Move {chosen}", f"Move {other} (C only)", "Warning"],
        loc="lower center",
        ncol=4,
        frameon=False,
        borderaxespad=0,
        fontsize=7.2,
    )
    return fig


def transfer(report, controllers):
    fig = Figure(figsize=(WIDTH, 2.50))
    fig.text(0.004, 0.942, "A    Selected move compared with each reference", weight="bold", size=8)
    fig.text(0.655, 0.942, "B    Net wins by program", weight="bold", size=8)
    ax = fig.add_axes((0.171, 0.195, 0.298, 0.606))
    ax.axvline(0, color=SLATE, lw=0.85, ls=":")
    ax.set_yticks([])
    ax.set_ylim(-0.6, 7)
    for i, (group, title) in enumerate([("seen", "Used for search"), ("new", "Held back")]):
        color = TEAL if not i else BLUE
        y = 5.5 - i * 3.65
        ax.text(
            -0.55,
            y + 0.91,
            title,
            ha="left",
            va="center",
            color=color,
            weight="bold",
            transform=ax.get_yaxis_transform(),
        )
        for x, label in ((1.16, "Gains"), (1.46, "Losses")):
            ax.text(
                x,
                y + 0.91,
                label,
                ha="center",
                va="center",
                color=SLATE,
                fontsize=6.8,
                transform=ax.get_yaxis_transform(),
            )
        for j, (k, name) in enumerate(
            (("selected", "Original"), ("vs_straight", "Straight"), ("vs_center", "Recenter"))
        ):
            info = report[group][k]
            pos = y - j * 0.94
            ax.text(
                -0.05,
                pos,
                name,
                ha="right",
                va="center",
                transform=ax.get_yaxis_transform(),
                fontsize=7.1,
            )
            lo, hi = info["layout_interval_pp"]
            ax.plot([lo, hi], [pos, pos], lw=1.15, c=color)
            ax.scatter(
                [info["delta_pp"]], [pos], s=17, c=color, marker="o" if not i else "s", zorder=4
            )
            for x, k2 in ((1.16, "gains"), (1.46, "losses")):
                ax.text(
                    x,
                    pos,
                    str(info[k2]),
                    ha="center",
                    va="center",
                    transform=ax.get_yaxis_transform(),
                )
    ax.set_xlabel("Difference (percentage points)", labelpad=4)
    ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
    ax.tick_params(length=0, labelsize=7, pad=2)
    ax = fig.add_axes((0.69, 0.195, 0.295, 0.625))
    changes = [r["selected"] - r["original"] for r in controllers]
    colors = [TEAL if r["group"] == "seen" else BLUE for r in controllers]
    ax.axhline(0, color=SLATE, lw=0.8)
    ax.bar(range(len(changes)), changes, color=colors, width=0.8)
    tied = [i for i, count in enumerate(changes) if not count]
    ax.scatter(
        tied,
        [0] * len(tied),
        s=12,
        facecolors="white",
        edgecolors=[colors[i] for i in tied],
        linewidths=0.85,
        zorder=4,
        clip_on=False,
    )
    ax.axvline(9.5, lw=0.7, color=LINE)
    ax.set_xticks([0, 4, 8, 10, 14, 19], ["1", "5", "9", "12", "16", "21"])
    ax.tick_params(length=0, labelsize=6.9, pad=2)
    ax.tick_params(axis="x", pad=4.5)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
    ax.grid(axis="y", color=LINE, lw=0.55)
    ax.set(xlim=(-0.7, 19.7), xlabel="Program ID")
    ax.text(0.25, 1.034, "Search", transform=ax.transAxes, ha="center", weight="bold", color=TEAL)
    ax.text(
        0.75, 1.034, "Held back", transform=ax.transAxes, ha="center", weight="bold", color=BLUE
    )
    return fig


def fixture(report, rows):
    """Align the clocks at the warning and count only switches on fresh layouts below."""
    fig = Figure(figsize=(WIDTH, 4.07))
    for k, (left, title) in enumerate(
        (
            (0.004, "A    Distance to insertion (mm)"),
            (0.518, "B    Camera force on the fixture (N)"),
        )
    ):
        fig.text(left, 0.957, title, weight="bold", size=8)
        ax = fig.add_axes((left + 0.058, 0.644, 0.399, 0.26))
        ax.set_axisbelow(True)
        ax.grid(axis="y", color=LINE, linewidth=0.55)
        ax.axvline(0, color=SLATE, ls=":", lw=0.85, zorder=1)
        for i, episode in enumerate(report["videos"]):
            x = np.arange(1, episode["steps"] + 1) - episode["trigger"]
            values = episode["gap_mm"] if not k else [r[0] for r in episode["forces_n"]]
            use = (x >= -5) & (x <= 25)
            ax.plot(
                x[use],
                np.array(values)[use],
                color=TEAL if i else RUST,
                lw=1.15,
                marker="o" if i else "s",
                markersize=2.2,
                markeredgewidth=0,
                linestyle="-" if i else "--",
                label=f"P{episode['parent']}",
            )
        ax.set(xlim=(-5.7, 25.7), xticks=[-5, 0, 5, 10, 15, 20, 25], xlabel="Commands from warning")
        ax.yaxis.set_major_locator(MaxNLocator(nbins=4, integer=True))
        ax.tick_params(length=0, labelsize=7, pad=2)
        if not k:
            ax.legend(
                loc="upper right",
                ncol=2,
                borderpad=0,
                frameon=False,
                handlelength=2.1,
                columnspacing=0.9,
                handletextpad=0.35,
                fontsize=7.1,
            )
    fig.text(
        0.004,
        0.477,
        "C    What happened after each switch on fresh layouts?",
        weight="bold",
        size=8,
    )
    ax = fig.add_axes((0.057, 0.196, 0.925, 0.216))
    trials = [r for r in rows if r["group"] != "development"]
    programs = sorted({r["parent"] for r in trials})
    wins, pressed, other = [], [], []
    for p in programs:
        selected = [r for r in trials if r["parent"] == p]
        wins.append(sum(r["win"] for r in selected))
        pressed.append(sum(r["camera_final_5_above_1n"] for r in selected if not r["win"]))
        other.append(len(selected) - wins[-1] - pressed[-1])
    ax.set_axisbelow(True)
    ax.set(xlim=(0.35, 21.65), xticks=programs, xlabel="Program ID")
    ax.yaxis.set_major_locator(MaxNLocator(nbins=4, integer=True))
    ax.grid(axis="y", color=LINE, linewidth=0.55)
    ax.tick_params(length=0, labelsize=7, pad=2)
    ax.bar(programs, wins, width=0.8, color=TEAL, label="Inserted")
    ax.bar(
        programs,
        pressed,
        bottom=wins,
        width=0.8,
        color=RUST,
        label="Missed with sustained camera contact",
    )
    ax.bar(
        programs,
        other,
        bottom=np.add(wins, pressed),
        width=0.8,
        color="#b8cbd3",
        label="Other miss",
    )
    ax.axvline(11, color=LINE, lw=0.8)
    for pos, label in ((0.244, "Search programs"), (0.756, "Held-back programs")):
        ax.text(
            pos,
            1.05,
            label,
            va="bottom",
            ha="center",
            color=SLATE,
            size=6.9,
            transform=ax.transAxes,
        )
    fig.legend(
        *ax.get_legend_handles_labels(),
        loc="lower center",
        ncol=3,
        frameon=False,
        fontsize=7.2,
        borderaxespad=0.4,
    )
    return fig
