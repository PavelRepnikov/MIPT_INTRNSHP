"""Print figures drawn from fixed CSV rows and paired estimates."""

from collections import Counter
from math import ceil
from statistics import mean

import matplotlib as mpl
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, StrMethodFormatter

from evaluator import simulator as sim

from . import figures

WIDTH = 6.72
INK = "#162f3c"
MUTED = "#4f6773"
RULE = "#dce5e3"
TEAL = "#007463"
RUST = "#b8491d"
TASKS = {sim.PEG: "Peg insertion", sim.PROCEDURAL: "Procedural kits", sim.TOOLHANG: "ToolHang"}
STYLE = {
    "unrestricted": ("A  Unrestricted", "#804ca6", "s", "--"),
    "phase": ("B  Phase", RUST, "^", "-"),
    "clearance": ("C  Clearance", TEAL, "o", "-"),
    "random": ("D  Random", "#566b80", "D", ":"),
    "fresh": ("E  Fresh", "#2959be", "v", "-."),
}


def _style(ax):
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#aebdc2")
    ax.grid(axis="y", color=RULE, lw=0.6)
    ax.tick_params(length=0, pad=3, labelsize=7.1, labelcolor=MUTED)
    ax.set_axisbelow(True)


def _line(ax, key, x, y):
    _, color, shape, ls = STYLE[key]
    ax.plot(
        x, y, lw=1.15, ls=ls, color=color, marker=shape, ms=4.2, mfc="white", mec=color, mew=0.9
    )


def _legend(fig, y):
    handles = [
        Line2D(
            [],
            [],
            label=label,
            color=color,
            ls=ls,
            lw=1.2,
            marker=shape,
            ms=4.1,
            mfc="white",
            mec=color,
            mew=0.9,
        )
        for label, color, shape, ls in STYLE.values()
    ]
    fig.legend(
        handles=handles,
        ncol=5,
        loc="center",
        frameon=False,
        bbox_to_anchor=(0.5, y),
        columnspacing=1.3,
        handlelength=1.65,
        handletextpad=0.45,
        fontsize=7.35,
    )


def learning(rows, folder):
    for alt in (False, True):
        axes = (
            [("assigned", "Charged search episodes")]
            if not alt
            else [
                ("executed", "Recorded search episodes"),
                ("tokens", "Attributed tokens (thousands)"),
            ]
        )
        fig = Figure(figsize=(WIDTH, 2.14 if not alt else 3.93))
        panels = fig.subplots(len(axes), 3, squeeze=False)
        fig.subplots_adjust(
            left=0.076,
            right=0.982,
            bottom=0.22 if not alt else 0.122,
            top=0.84 if not alt else 0.912,
            wspace=0.31,
            hspace=0.51,
        )
        for row, (axis, caption) in enumerate(axes):
            for col, (task, title) in enumerate(TASKS.items()):
                ax = panels[row, col]
                subset = [s for s in rows if s["task"] == task]
                points = sorted({int(s["checkpoint"]) for s in subset})
                top = xmax = 0.0
                for method in STYLE:
                    vals = [
                        [s for s in subset if s["method"] == method and int(s["checkpoint"]) == k]
                        for k in points
                    ]
                    x = [0.0] + [
                        mean(float(r[axis]) for r in v) / (1000 if axis == "tokens" else 1)
                        for v in vals
                    ]
                    y = [0.0] + [100 * mean(float(r["best"]) for r in v) for v in vals]
                    _line(ax, method, x, y)
                    top = max(top, max(y))
                    xmax = max(xmax, max(x))
                _style(ax)
                if task == sim.PEG and axis == "assigned" and top > 0:
                    phase, clearance = ax.lines[1:3]
                    if np.allclose(phase.get_ydata(), clearance.get_ydata()):
                        ax.text(
                            0.06,
                            0.85,
                            "B and C coincide",
                            transform=ax.transAxes,
                            ha="left",
                            color=MUTED,
                            fontsize=7.1,
                        )
                if axis == "assigned":
                    ax.set_xticks(x)
                else:
                    ax.xaxis.set_major_locator(MaxNLocator(5, steps=[1, 1.5, 2, 2.5, 4, 5, 8, 10]))
                if not top:
                    ax.text(
                        0.5,
                        0.52,
                        "All scores zero",
                        transform=ax.transAxes,
                        ha="center",
                        va="center",
                        color=MUTED,
                        fontsize=7.6,
                        bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5},
                    )
                ceiling = max(1.0, ceil(1.13 * top * 10) / 10)
                ax.set_ylim(-ceiling * 0.055, ceiling)
                ax.set_xlim(-0.025 * xmax, 1.05 * xmax)
                ax.yaxis.set_major_locator(MaxNLocator(4, min_n_ticks=3))
                ax.yaxis.set_major_formatter(StrMethodFormatter("{x:g}%"))
                if row == 0:
                    ax.set_title(title, loc="left", weight="bold", fontsize=8.6, color=INK, pad=5)
                if col == 1:
                    ax.set_xlabel(caption, labelpad=4, color=INK, fontsize=7.8)
        _legend(fig, 0.962 if not alt else 0.98)
        fig.savefig(folder / ("costs.pdf" if alt else "learning.pdf"))


def matched(summary, folder):
    base = summary["contrasts"]["ManiSkill"]
    comparisons = [
        ("Clearance minus phase", base["clearance_minus_phase"]["test"]),
        ("Phase minus fresh", base["phase_minus_fresh"]["test"]),
    ]
    fig = Figure(figsize=(WIDTH, 2.95))
    panels = fig.subplots(2, 1)
    fig.subplots_adjust(top=0.892, bottom=0.147, left=0.076, right=0.982, hspace=0.65)
    for i, (title, data) in enumerate(comparisons):
        ax = panels[i]
        _style(ax)
        y = np.array(data["blocks_pp"])
        idx = np.arange(len(y)) + 1
        # Use the range of each contrast so half-point changes remain legible.
        stride = 1 if i == 0 else 5
        lo = min(-1, -ceil(-min(y) / stride)) * stride
        hi = max(ceil(5 / stride), ceil(max(y) / stride)) * stride
        ax.set_yticks(sorted({lo, 0, hi // 2, hi}))
        ax.set_ylim(lo - (hi - lo) * 0.06, hi + (hi - lo) * 0.08)
        ax.set_xlim(0.4, len(y) + 0.6)
        ax.set_xticks([1, *range(5, len(y) + 1, 5)])
        ax.axhline(0, color="#7c909c", lw=0.8)
        if i == 0:
            ax.axhline(5, color=TEAL, lw=0.6, ls=(0, (3, 3)))
        nonzero = abs(y) > 1e-12
        if np.any(nonzero):
            colors = np.where(y[nonzero] > 0, TEAL, RUST)
            ax.vlines(idx[nonzero], 0, y[nonzero], lw=1.4, color=colors)
            ax.scatter(idx[nonzero], y[nonzero], s=12, color=colors, zorder=4)
        ax.scatter(
            idx[~nonzero],
            np.zeros((~nonzero).sum()),
            s=8,
            edgecolor=MUTED,
            facecolor="white",
            linewidth=0.7,
            zorder=3,
        )
        ax.set_title(title, loc="left", weight="bold", pad=5, fontsize=8.5, color=INK)
        ax.text(
            1,
            1.07,
            f"{data['wins']} higher   /   {data['ties']} tied   /   {data['losses']} lower",
            transform=ax.transAxes,
            ha="right",
            va="bottom",
            fontsize=7.6,
            color=MUTED,
        )
        ax.set_ylabel("pp", rotation=0, ha="right", va="center", fontsize=7.4, labelpad=1)
    panels[-1].set_xlabel("Matched repetition", fontsize=7.8, labelpad=3)
    fig.savefig(folder / "matched.pdf")


def matrix(searches):
    fig = Figure(figsize=(WIDTH, 3.54))
    cmap = LinearSegmentedColormap.from_list("wins", ["#d4e9e3", "#36a990", "#005648"])
    cmap = cmap.with_extremes(under="#f0f3f1")
    for i, (task, title) in enumerate(TASKS.items()):
        group = [r for r in searches if r["task"] == task]
        n = max(int(r["repetition"]) for r in group)
        ax = fig.add_axes((0.148, 0.709 - 0.306 * i, 0.83, 0.202))
        values = np.array(
            [
                [
                    float(r["rate"]) * 100
                    for r in sorted(group, key=lambda x: int(x["repetition"]))
                    if r["method"] == m
                ]
                for m in STYLE
            ]
        )
        image = ax.imshow(
            values,
            aspect="auto",
            cmap=cmap,
            norm=mpl.colors.PowerNorm(gamma=0.65, vmin=0.001, vmax=100),
            interpolation="none",
        )
        ax.set_yticks(range(5), [name.split("  ")[1] for name, _, _, _ in STYLE.values()])
        ax.set_xticks(range(n), range(1, n + 1))
        ax.tick_params(labelsize=6.55, pad=3, length=0, labelcolor=INK)
        ax.set_xticks(np.arange(-0.5, n, 1), minor=True)
        ax.set_yticks(np.arange(-0.5, 5, 1), minor=True)
        ax.grid(which="minor", lw=0.6, color="white")
        ax.tick_params(which="minor", length=0)
        ax.spines[:].set_visible(False)
        for y, x in zip(*np.nonzero(values), strict=True):
            ax.text(
                x,
                y,
                str(round(values[y, x])),
                ha="center",
                va="center",
                fontsize=6.2,
                color="white" if values[y, x] > 45 else INK,
            )
        ax.set_title(title, loc="left", fontsize=8.25, weight="bold", pad=3, color=INK)
        if i == 0:
            ax.text(
                1,
                1.08,
                "Test wins per 100 layouts   ·   Blank = 0",
                transform=ax.transAxes,
                ha="right",
                va="bottom",
                color=MUTED,
                fontsize=7.2,
            )
            cb = fig.colorbar(
                image,
                cax=fig.add_axes((0.43, 0.955, 0.18, 0.016)),
                orientation="horizontal",
                ticks=[0.001, 25, 50, 100],
            )
            cb.ax.set_xticklabels(["0", "25", "50", "100"])
            cb.ax.tick_params(labelsize=6, length=0, pad=1)
            cb.outline.set_visible(False)
    return fig


def draw(summary, curves, searches, folder):
    with mpl.rc_context(
        {
            "font.family": "DejaVu Sans",
            "text.color": INK,
            "axes.labelcolor": INK,
            "font.size": 8,
            "pdf.fonttype": 42,
            "axes.unicode_minus": True,
        }
    ):
        figures.pipeline(folder / "pipeline.pdf")
        learning(curves, folder)
        matched(summary, folder)
        matrix(searches).savefig(folder / "matrix.pdf")


def _frame_numbers(task, clip):
    n = clip["actions"]
    lift = clip["events"].get("frame_lifted" if task == sim.TOOLHANG else "lifted")
    mid = lift if lift and lift < n else (n // 2 if n >= 2 else None)
    return (
        (0, "Reset"),
        (mid, "First lift" if mid and mid == lift else "Midpoint"),
        (n or None, "Last"),
    )


def film(path, entries, output):
    """Show the first available method per task and outcome in fixed B, C, E order."""
    from contextlib import closing

    import imageio_ffmpeg

    from . import main_videos

    chosen = []
    for task in TASKS:
        for label in ("success", "failure"):
            for method, code in main_videos.METHODS.items():
                entry = entries[main_videos._id(task, method, label)]
                if entry:
                    chosen.append((task, label, code, entry))
                    break
    if not chosen:
        return False

    band = 1.35
    fig = Figure(figsize=(WIDTH, band * len(chosen)))
    names = dict(zip(TASKS, ("Peg", "Kits", "ToolHang"), strict=True))
    for j, (task, kind, arm, entry) in enumerate(chosen):
        panel = _frame_numbers(task, entry)
        selected = {k for k, _ in panel if k is not None}
        images = {}
        with closing(imageio_ffmpeg.read_frames(str(path / entry["video"]))) as reader:
            meta = next(reader)
            w, h = meta["size"]
            if (w, h) != (768, 512):
                raise ValueError("Unexpected spectator and sensor view size")
            for idx, raw in enumerate(reader):
                if idx in selected:
                    images[idx] = np.frombuffer(raw, dtype=np.uint8).reshape((h, w, 3))
        if set(images) != selected or idx != entry["actions"]:
            raise ValueError("Missing or shifted film frames")

        def y(offset, pos=j):
            return 1 - (pos + offset) / len(chosen)

        opts = {"fontsize": 7.6, "va": "center", "ha": "left", "fontfamily": "DejaVu Sans"}
        fig.text(0.001, y(0.29), names[task], color=INK, fontweight="bold", **opts)
        fig.text(
            0.001, y(0.44), f"{arm} · {kind}", color=TEAL if kind == "success" else RUST, **opts
        )
        fig.text(0.001, y(0.61), "Scene", color=MUTED, **opts)
        fig.text(
            0.001, y(0.74), str(entry["scene"]), color=MUTED, fontsize=6.9, fontfamily="DejaVu Sans"
        )
        for i, (tick, caption) in enumerate(panel):
            if tick is None:
                continue
            x = 0.156 + 0.283 * i
            ax = fig.add_axes((x, y(0.895), 0.272, 0.83 / len(chosen)))
            ax.imshow(images[tick], interpolation="none")
            ax.set_axis_off()
            fig.text(
                x + 0.136,
                y(0.953),
                f"{caption}  ·  {tick}",
                fontsize=6.9,
                color=MUTED,
                ha="center",
                va="center",
                fontfamily="DejaVu Sans",
            )
    with mpl.rc_context({"pdf.fonttype": 42}):
        fig.savefig(output)
    return True


def paired_layouts(plan, cases):
    """Match the original and masked peg programs to the exact same ordered starts."""
    scenes = plan["panels"][sim.PEG]
    lookup = {(r["policy"], r["scene"]): r for r in cases}
    if len(lookup) != len(cases) or len(scenes) != len(set(scenes)):
        raise ValueError("Duplicate paired trial")
    result = {}
    for p in plan["programs"]:
        if p["role"] != "selected" or not p["job"].endswith("/phase"):
            continue
        full, masked = (p["conditions"][k] for k in ("full", "hide_peg"))
        if full == masked:
            continue
        flags = []
        for scene in scenes:
            a, b = lookup[full, scene], lookup[masked, scene]
            if a["lost"] or b["lost"]:
                raise ValueError("Show missing pairs explicitly")
            flags.append(int(a["native"]) + 2 * int(b["native"]))
        if p["repetition"] in result:
            raise ValueError("Two selected programs for one repetition")
        result[p["repetition"]] = np.array(flags)
    return dict(sorted(result.items()))


def refit_matrix(plan, cases, output):
    panels = paired_layouts(plan, cases)
    if len(panels) != 8 or {len(p) for p in panels.values()} != {108}:
        raise ValueError("Update the selected peg matrix for this panel")
    labels = ["Neither", "Full only", "Hidden only", "Both"]
    colors = ["#dfe6e9", TEAL, RUST, "#283056"]
    markers = ["s", "o", "^", "s"]
    sizes = [15, 22, 25, 19]
    fig = Figure(figsize=(3.25, 3.01))
    handles = [
        Line2D(
            [],
            [],
            linestyle="none",
            marker=markers[i],
            color=colors[i],
            mew=0,
            markersize=5.1,
            label=labels[i],
        )
        for i in [1, 3, 2, 0]
    ]
    fig.legend(
        handles=handles,
        ncol=4,
        loc="upper center",
        fontsize=6.9,
        frameon=False,
        handlelength=0.85,
        handletextpad=0.3,
        columnspacing=0.85,
        borderaxespad=0.05,
        labelcolor=INK,
    )
    for i, (rep, flags) in enumerate(panels.items()):
        row, col = divmod(i, 2)
        left = 0.008 + 0.512 * col
        bottom = 0.696 - row * 0.228
        ax = fig.add_axes((left, bottom, 0.472, 0.163))
        ax.set(xlim=(-0.5, 17.5), ylim=(5.5, -0.5))
        ax.set_axis_off()
        for k in range(4):
            loc = np.flatnonzero(flags == k)
            ax.scatter(
                loc % 18, loc // 18, marker=markers[k], s=sizes[k], color=colors[k], linewidths=0
            )
        full = int((flags & 1).sum())
        hidden = int((flags >= 2).sum())
        opts = {"va": "bottom", "fontsize": 7.3, "color": INK}
        fig.text(left + 0.005, bottom + 0.171, f"B · Run {rep}", weight="bold", **opts)
        fig.text(left + 0.465, bottom + 0.171, f"{full} vs {hidden}", ha="right", **opts)
    with mpl.rc_context({"pdf.fonttype": 42}):
        fig.savefig(output)


def allocation_distribution(pairs, rule):
    """Count all assignments with the same task-specific number of phase continuations."""
    from . import branch_eval

    data = Counter({0: 1})
    _, m = branch_eval.weights(pairs, "phase_view")
    for task in sorted({p["task"] for p in pairs}):
        rows = [p for p in pairs if p["task"] == task]
        baseline = sum(p["fresh_" + rule] for p in rows)
        sums = branch_eval.distribution(
            [p["phase_" + rule] - p["fresh_" + rule] for p in rows], m[task]
        )
        data = branch_eval.combine(data, {k + baseline: v for k, v in sums.items()})
    return data


def allocation(pairs, summary, output):
    """The range of scores at the observed edit frequency, conditional on both archives."""
    fig = Figure(figsize=(WIDTH, 2.03))
    handles = []
    for i, rule in enumerate(("two", "race")):
        policy = summary[rule]["all"]
        totals = policy["wins"]
        positions = policy["positions"]
        data = allocation_distribution(pairs, rule)
        reference = policy["allocations"]
        if (
            positions != 24000
            or data.total() != reference["total"]
            or data[totals["rule"]] != reference["equal"]
            or sum(v for k, v in data.items() if k < totals["rule"]) != reference["below_rule"]
        ):
            raise ValueError("Recheck allocation data")
        bounds = np.arange(120, 1081, 24)
        freq = np.histogram(list(data), bins=bounds, weights=list(data.values()))[0]
        if sum(freq) != data.total():
            raise ValueError("Update the allocation axis")
        left = 0.064 + i * 0.49
        ax = fig.add_axes((left, 0.225, 0.418, 0.55))
        _style(ax)
        x = bounds[:-1] / 240 + 0.05
        ax.bar(x, freq * 100.0 / data.total(), width=0.09, color="#95aebf")
        for key, color, label, style in (
            ("random_mean", INK, "Random mean", (0, (3, 2))),
            ("task_preference", RUST, "B on peg, E on kits", (0, (1, 1.2))),
            ("rule", TEAL, "Use founder arrivals", "-"),
        ):
            mark = ax.axvline(totals[key] / 240, color=color, lw=1.6, ls=style, label=label)
            if i == 0:
                handles.append(mark)
        ax.set(ylim=(0, 12), xlim=(0.5, 4.5), xticks=[1, 2, 3, 4], yticks=[0, 4, 8, 12])
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:.0f}%"))
        ax.set_title(
            ("Two checkpoints", "Wider screen")[i],
            fontsize=8.0,
            color=INK,
            pad=3.0,
            loc="left",
            weight="bold",
        )
        ax.set_title(
            f"Rule {totals['rule'] / 240:.2f}%",
            fontsize=8.0,
            color=TEAL,
            pad=3.0,
            loc="right",
            weight="bold",
        )
    fig.text(
        0.52, 0.025, "Success on additional starts (%)", ha="center", color=MUTED, fontsize=7.6
    )
    fig.legend(
        handles=handles,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.02),
        ncol=3,
        frameon=False,
        handlelength=2.2,
        fontsize=7.6,
        labelcolor=INK,
    )
    with mpl.rc_context({"pdf.fonttype": 42}):
        fig.savefig(output)


def overview():
    """Export the paper's per-search figure for the repository front page."""
    import argparse
    from pathlib import Path

    from . import check_main

    parser = argparse.ArgumentParser(description=overview.__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    registered = Path(__file__).resolve().parent / "results" / "registered"
    check_main.verify(registered)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with mpl.rc_context({"font.family": "DejaVu Sans", "text.color": INK}):
        figure = matrix(check_main.rows(registered / "searches.csv"))
        with args.output.open("xb") as file:
            figure.savefig(file, format="png", dpi=225)


if __name__ == "__main__":
    overview()
