"""Figures from recorded pickups, paired outcomes and unmodified simulator frames."""

from hashlib import sha256

import imageio_ffmpeg
import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from wrist.figures import INK, LINE, SLATE, WIDTH

from ..figures import BLUE, MINT, RUST, SAND, TEAL
from ..pace.retention import BEFORE
from ..policy import require


def title(ax, text):
    ax.set_title(text, loc="left", weight="bold", fontsize=8, pad=8, color=INK)
    ax.grid(axis="y", color=LINE, lw=0.55)
    ax.tick_params(length=0, pad=4, labelsize=7)


def drift(successes, failed):
    """Show in-hand tilt across the pickup on the earlier timing panel."""
    fig = Figure(figsize=(3.22, 1.97))
    ax = fig.add_axes((0.16, 0.22, 0.79, 0.69))
    for group, color, marker, label in (
        (successes, TEAL, "o", "Inserted"),
        (failed, RUST, "^", "Lost wrist fit"),
    ):
        values = np.array([[float(r[f"down_deg_{n}"]) for n in BEFORE] for r in group])
        q = np.quantile(values, [0.25, 0.5, 0.75], axis=0)
        ax.fill_between(BEFORE, q[0], q[2], color=color, alpha=0.16, lw=0)
        ax.plot(
            BEFORE,
            q[1],
            lw=1.35,
            color=color,
            marker=marker,
            ms=4,
            label=f"{label}  ({len(group)})",
        )
    ax.set(
        xticks=BEFORE,
        yticks=[0, 5, 10, 15, 20],
        ylim=(-1.5, 21),
        xlabel="Before command",
        ylabel="Downward tilt (degrees)",
    )
    ax.legend(loc="upper left", frameon=False, borderpad=0, handlelength=1, fontsize=6.9)
    ax.grid(axis="y", color=LINE, lw=0.55)
    ax.tick_params(length=0, labelsize=7)
    return fig


def screen(trials):
    """Keep the original slot order and account for every assigned simulation."""
    fig = Figure(figsize=(WIDTH, 2.38))
    a = fig.add_axes((0.073, 0.226, 0.375, 0.63))
    b = fig.add_axes((0.545, 0.226, 0.446, 0.63))
    title(a, "A   Search on paired starts")
    title(b, "B   What each pickup changed")
    x = np.array([r["assigned"] for r in trials])
    wins = [r["wins"] for r in trials]
    n = len(trials[0]["outcomes"])
    ids = [r["slot"] for r in trials if r["retained"]]
    require(ids[0] == 0 and x[0] > 0, "screen starts with the census")
    a.axhline(n / 2, color=SLATE, lw=0.75, ls="--")
    a.step(x, np.maximum.accumulate(wins), where="post", color=TEAL, lw=1.45)
    for i, score in enumerate(wins):
        selected = i in ids
        a.scatter(
            x[i],
            score,
            marker="o",
            s=21 if selected else 11,
            c=TEAL if selected else "#96aaa9",
            zorder=4,
            edgecolors="white",
            lw=0.4,
        )
    a.set(
        xlim=(x[0] - 100, x[-1] + 100),
        ylim=(-2, n + 2),
        yticks=np.linspace(0, n, 5),
        xlabel="Assigned simulations",
        ylabel=f"Insertions out of {n}",
    )
    a.set_xticks(x[::13], [f"{k:,}" for k in x[::13]])
    a.legend(
        handles=[
            Line2D([], [], color=TEAL, lw=1.45, label="Best so far"),
            Line2D([], [], color=TEAL, marker="o", ms=4, ls="", label="Retained"),
        ],
        ncol=2,
        loc="upper center",
        frameon=False,
        borderpad=0,
        handlelength=1.3,
        fontsize=7,
    )
    marks = np.array([list(r["outcomes"]) for r in trials]) == "W"
    m = n // 2
    diff = marks.astype(int) - marks[0].astype(int)
    # First half contains the original misses, second half their matched controls.
    changes = np.column_stack([diff[:, ::2], diff[:, 1::2]])
    b.grid(False)
    b.imshow(
        changes,
        vmin=-1,
        vmax=1,
        cmap=ListedColormap([RUST, "#e8eeed", TEAL]),
        interpolation="nearest",
        aspect="auto",
        extent=[0, n, len(trials) - 0.5, -0.5],
    )
    b.axvline(m, lw=1.35, color="white")
    b.set_xticks([m / 2, m * 1.5], ["Gain on a miss", "Loss on a win"])
    for label, color in zip(b.get_xticklabels(), (TEAL, RUST), strict=True):
        label.set_color(color)
        label.set_fontweight("bold")
    b.set_yticks([0, 10, 20, 30, 39])
    b.set_ylabel("Search slot")
    b.set_xlabel("Original outcome of each layout")
    return fig


def panel(rows, rule):
    """Display every layout once, including all unchanged outcomes."""
    fig = Figure(figsize=(WIDTH, 2.73))
    ax = fig.add_axes((0.087, 0.19, 0.59, 0.70))
    title(ax, "A   Two-threshold rule vs. timing winner")
    data = np.array([(r["volume_cm3"], r["reach_mm"]) for r in rows])
    lo = np.floor(data.min(axis=0) / 50) * 50
    hi = np.ceil(data.max(axis=0) / 50) * 50
    ax.set(
        xlim=(lo[0], hi[0]),
        ylim=(lo[1], hi[1]),
        xlabel="Estimated volume (cm³)",
        ylabel="Nominal reach (mm)",
    )
    for k, t, _ in reversed(rule["tests"]):
        if k == 0:
            ax.axvspan(t, hi[0], color=SAND, lw=0, zorder=-2)
        else:
            ax.axhspan(t, hi[1], color=MINT, lw=0, zorder=-2)
    for k, t, _ in rule["tests"]:
        (ax.axvline if k == 0 else ax.axhline)(t, color=SLATE, lw=0.8, ls="--")
    legend = []
    for a, b, color, marker, label in (
        (True, True, "#9eb1ac", "o", "Both win"),
        (False, False, BLUE, "s", "Both miss"),
        (False, True, TEAL, "o", "Gain"),
        (True, False, RUST, "^", "Loss"),
    ):
        subset = np.array([(r["parent"] == "W") == a and (r["double"] == "W") == b for r in rows])
        same = a and b
        ax.scatter(
            *data[subset].T,
            c=color,
            marker=marker,
            s=4 if same else 18,
            alpha=0.55 if same else 0.95,
            zorder=2 if same else 3,
            lw=0.35,
            edgecolors="none" if same else "white",
        )
        legend.append(
            Line2D(
                [], [], ls="", color=color, marker=marker, ms=5, label=f"{label}   {subset.sum():,}"
            )
        )
    fig.legend(
        handles=legend,
        loc="upper left",
        bbox_to_anchor=(0.72, 0.99),
        frameon=False,
        handlelength=1,
        columnspacing=1.1,
        labelspacing=0.33,
        fontsize=7.4,
    )
    box = fig.add_axes((0.739, 0.15, 0.25, 0.41))
    box.axis("off")
    box.text(0, 1.0, "B   Decision order", fontsize=8, weight="bold", va="top")
    for j, (k, t, slot) in enumerate(rule["tests"]):
        name, unit = [("Volume", "cm³"), ("Reach", "mm")][k]
        box.text(0, 0.66 - 0.28 * j, f"{j + 1}   {name} > {t} {unit}", fontsize=7.2, color=SLATE)
        box.text(0.99, 0.66 - 0.28 * j, f"Slot {slot}", ha="right", weight="bold", fontsize=7.2)
    box.text(0, 0.10, "Otherwise", fontsize=7.2, color=SLATE)
    box.text(0.99, 0.10, "Slot 0", ha="right", weight="bold", fontsize=7.2)
    return fig


def still(path, record, step):
    require(sha256(path.read_bytes()).hexdigest() == record["sha256"], "pickup frame source")
    frames = imageio_ffmpeg.read_frames(str(path), pix_fmt="rgb24")
    try:
        w, h = next(frames)["size"]
        for _ in range(min(step, record["steps"]) + 1):
            raw = next(frames)
        return np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3)
    finally:
        frames.close()


def cases(manifest):
    """Pick a success gain and a loss first. Otherwise take a shared miss."""
    examples = [p for p in manifest["pairs"] if p["program"] == "double"]
    first = []
    for kind in ("Gain", "Loss", "Both miss", "Both win"):
        for p in examples:
            if p["kind"] == kind:
                first.append(p)
                break
    return first[:2]


def motions(manifest, folder):
    selected = cases(manifest)
    fig = Figure(figsize=(WIDTH, 2.58))
    for j, case in enumerate(selected):
        start = 0.012 + 0.507 * j
        fig.text(
            start,
            0.945,
            f"{'AB'[j]}   {case['kind']} on layout {case['layout']}",
            fontsize=8,
            weight="bold",
        )
        for i, k in enumerate(("left", "right")):
            item = manifest["videos"][case[k]]
            color = TEAL if item["outcome"] == "success" else RUST
            x = start + 0.241 * i
            fig.text(
                x,
                0.868,
                ("Original" if i == 0 else "Changed") + " pickup",
                fontsize=7.4,
                color=SLATE,
            )
            ax = fig.add_axes((x, 0.185, 0.227, 0.645))
            ax.imshow(still(folder / item["file"], item, item["steps"]))
            ax.set_axis_off()
            result = "Inserted" if item["outcome"] == "success" else "Missed"
            fig.text(
                x, 0.105, f"{result} at {item['steps']}", fontsize=7.4, color=color, weight="bold"
            )
            fig.text(x, 0.041, f"{item['gap_mm'][-1]:.1f} mm remaining", fontsize=6.8, color=SLATE)
    return fig
