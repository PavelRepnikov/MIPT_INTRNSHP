"""Plot measurement accuracy on every parent and search layout with an available wrist fit."""

import argparse
from math import dist
from pathlib import Path
from statistics import median

import matplotlib as mpl
import numpy as np
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from evaluator import simulator as sim
from search import logs
from study import design

from . import peg_signal
from .check_main import require, rows

INPUT = Path(__file__).parent / "results" / "peg-signal"
INK, MUTED, RULE = "#162f3c", "#4f6773", "#dce5e3"
METHODS = (
    ("rigid", "Pickup prediction", "#b8491d", "s"),
    ("wrist", "Wrist estimate", "#007463", "o"),
)


def read(folder=INPUT):
    data = rows(folder / "layouts.csv")
    samples = logs.read(folder / "samples.json")
    totals = logs.read(folder / "summary.json")
    scenes = design.main_plan()["panels"][sim.PEG]["search"]
    sources = {r["policy"] for r in data}
    require(
        len(sources) == 48
        and len(data) == len(samples) == len(sources) * len(scenes)
        and logs.digest(samples) == totals["cases"]
        and {r["record"] for r in data} == set(samples)
        and {(r["policy"], int(r["scene"])) for r in data}
        == {(p, i) for p in sources for i in scenes},
        "measurement coverage",
    )
    for r in data:
        value = samples[r["record"]]
        require(value["reason"] == r["reason"], "measurement availability")
        for key in r:
            if key.endswith("_mm"):
                r[key] = float(r[key]) if r[key] else None
        for method, *_ in METHODS:
            expected = None
            if value["reason"] == "measured":
                expected = round(dist(value[method]["offset"], value["reference"]["offset"]), 6)
            require(r[f"{method}_mm"] == expected, "transverse error")
    for group in ("all", "stable", "outside", "other", "large"):
        subset = [
            r
            for r in data
            if group in ("all", r["prior"])
            or (group == "large" and (r["size_mm"] or 0) >= peg_signal.SCALE)
        ]
        require(peg_signal.summarize(subset) == totals[group], "measurement totals")
    return data, scenes, totals


def plot(rows, scenes):
    pairs = [r for r in rows if r["reason"] == "measured"]
    per_scene = [[r for r in pairs if int(r["scene"]) == s] for s in scenes]
    require(all(per_scene) and sum(map(len, per_scene)) == len(pairs), "visible layouts")
    fig = Figure(figsize=(6.72, 2.67))
    left = fig.add_axes((0.078, 0.187, 0.363, 0.57))
    right = fig.add_axes((0.575, 0.187, 0.36, 0.57))
    threshold = peg_signal.SCALE
    for ax, title in (
        (left, "Fraction within each error limit"),
        (right, "Median error by search layout"),
    ):
        ax.set_title(title, fontsize=8.6, loc="left", color=INK, fontweight="bold", pad=8)
        ax.set_xscale("log")
        ticks = [0.5, 1, 3, 10, 30]
        ax.set(xticks=ticks, xticklabels=[f"{t:g}" for t in ticks], xlim=(0.25, 60))
        ax.minorticks_off()
        ax.tick_params(length=0, pad=3, labelsize=7.1, labelcolor=MUTED)
        ax.set_xlabel("Tip error in the opening plane (mm)", fontsize=7.4, color=INK, labelpad=3.5)
        ax.grid(axis="y", color=RULE, lw=0.55)
        ax.set_axisbelow(True)
        ax.spines[["left", "top", "right"]].set_visible(False)
        ax.spines["bottom"].set_color("#aebdc2")
        ax.axvline(threshold, lw=0.9, ls=(0, (3, 2)), color=MUTED, zorder=1)
    left.set(
        ylim=(-2, 105), yticks=range(0, 101, 25), yticklabels=[f"{i}%" for i in range(0, 101, 25)]
    )
    y = np.arange(1, len(scenes) + 1)
    right.set(ylim=(len(y) + 0.5, 0.5), yticks=y)
    right.set_ylabel("Layout", fontsize=7.4, color=INK, labelpad=1.5)
    right.text(
        1.11, 1.036, "Pairs", color=MUTED, fontsize=6.9, ha="right", transform=right.transAxes
    )
    for pos, group in zip(y, per_scene, strict=True):
        a, b = [median(r[f"{m}_mm"] for r in group) for m, *_ in METHODS]
        right.plot([a, b], [pos, pos], lw=1.35, color="#97aeb6", zorder=2)
        right.text(
            1.10,
            pos,
            str(len(group)),
            ha="right",
            va="center",
            fontsize=6.8,
            color=MUTED,
            transform=right.get_yaxis_transform(),
        )
    legend = []
    for method, label, color, shape in METHODS:
        key = method + "_mm"
        x = np.sort([r[key] for r in pairs])
        require(x[0] >= 0.25 and x[-1] <= 60, "visible error range")
        percent = 100 * np.count_nonzero(x <= threshold) / len(pairs)
        left.step(
            [0.25, *x, 60],
            [0, *(100 * np.arange(1, len(x) + 1) / len(x)), 100],
            where="post",
            color=color,
            lw=1.25,
        )
        style = {"marker": shape, "mfc": color, "mec": "white", "mew": 0.55, "ms": 5}
        left.plot(threshold, percent, **style, zorder=4)
        left.annotate(
            f"{percent:.1f}%",
            (threshold, percent),
            xytext=(5, -10 if method == "wrist" else -7),
            textcoords="offset points",
            color=color,
            fontsize=7.1,
            fontweight="bold",
        )
        right.plot(
            [median(r[key] for r in items) for items in per_scene], y, ls="", **style, zorder=3
        )
        legend.append(Line2D([], [], **style, label=label, color=color, lw=1.25))
    legend.append(Line2D([], [], color=MUTED, lw=0.9, ls=(0, (3, 2)), label="3 mm reference"))
    fig.legend(
        handles=legend,
        loc="center",
        bbox_to_anchor=(0.5, 0.947),
        frameon=False,
        ncol=3,
        fontsize=7.9,
    )
    return fig


def render(output, folder=INPUT):
    data, scenes, _ = read(folder)
    with (
        mpl.rc_context({"font.family": "DejaVu Sans", "text.color": INK, "pdf.fonttype": 42}),
        output.open("xb") as target,
    ):
        plot(data, scenes).savefig(target, format=output.suffix[1:], dpi=220)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    render(parser.parse_args().output)
