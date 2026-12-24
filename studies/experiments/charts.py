"""Publication-friendly vector plots. Use the noninteractive canvas on headless hosts."""

from collections import Counter

import matplotlib as mpl
import numpy as np
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator, PercentFormatter, StrMethodFormatter

STYLE = {
    "unrestricted": ("#8b4cab", "s", "-."),
    "phase": ("#b95000", "^", "--"),
    "clearance": ("#006e74", "o", "-"),
    "random": ("#3058b6", "D", ":"),
    "adaptive": ("#8953a3", "s", "-."),
    "legacy": ("#006e74", "o", "-"),
    "postlift": ("#b95000", "^", "--"),
    "closure": ("#006e74", "o", "-"),
    "direct": ("#b95000", "^", "--"),
    "ramp": ("#006e74", "o", "-"),
    "fixed": ("#b95000", "^", "--"),
    "housing": ("#006e74", "o", "-"),
}


def draw(path, task, jobs, stats):
    """Mean validation curves use mean cumulative cost at each common checkpoint."""
    fig = Figure(figsize=(13, 4.65))
    left, middle, right = fig.subplots(1, 3, gridspec_kw={"width_ratios": [1, 1, 0.9]})
    fig.subplots_adjust(left=0.056, right=0.965, bottom=0.22, top=0.73, wspace=0.37)
    ink = "#162e3e"
    local = "variants" in jobs[0]
    numeric = "lineage" in jobs[0]
    fig.text(0.055, 0.92, task, fontsize=16, color=ink, weight="bold")
    fig.text(
        0.055,
        0.857,
        "DEVELOPMENT    /    paired program variants"
        if local
        else "DEVELOPMENT    /    best validation success at each checkpoint",
        fontsize=9,
        color="#516677",
    )
    for ax in (left, middle, right):
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6, labelsize=9, labelcolor="#455e6c")
        ax.set_axisbelow(True)
    for ax, metric, xlabel in (
        (left, "charged", "Charged search episodes"),
        (middle, "tokens", "Attributed input + output tokens"),
    ):
        ax.set_ylim(-6, 106)
        ax.set_yticks(range(0, 101, 25))
        ax.yaxis.set_major_formatter(PercentFormatter(100))
        ax.xaxis.set_major_locator(MaxNLocator(5, integer=True))
        ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        ax.set_xlabel(xlabel, labelpad=12, color=ink, fontsize=10)
        ax.grid(axis="y", color="#dde6ea")
        if local and ax is middle:
            ax.set_xlabel("Variant number · search success")
            for index, job in enumerate(jobs):
                color, marker, _ = STYLE[job["method"]]
                variants = job["variants"]
                x = np.array([v["slot"] for v in variants])
                y = np.array([100 * v["successes"] / v["episodes"] for v in variants])
                ax.set_xticks(x)
                ax.scatter(x + (index - 0.5) * 0.34, y, marker=marker, color=color, s=34)
            continue
        series = "curve"
        if numeric and ax is middle:
            series = "lineage"
            metric = "charged"
            ax.set_xlabel("Charged episodes · best search success")
        for method in stats:
            color, marker, style = STYLE[method]
            runs = [r for r in jobs if r["method"] == method]
            x = np.array([[0, *[p[metric] for p in j[series]]] for j in runs])
            y = np.array([[0, *[100 * p["best"] for p in j[series]]] for j in runs])
            if len(runs) > 1:
                ax.plot(x.T, y.T, color=color, alpha=0.16, linewidth=1)
            ax.plot(
                x.mean(axis=0),
                y.mean(axis=0),
                label=method,
                linewidth=2.2,
                marker=marker,
                linestyle=style,
                markersize=5,
                color=color,
                clip_on=False,
            )
        if not any(p["best"] for j in jobs for p in j[series]):
            ax.text(
                0.5,
                0.47,
                "No search successes" if series == "lineage" else "No validation successes",
                ha="center",
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 3},
                color="#587481",
                transform=ax.transAxes,
            )
    right.set_yticks(range(len(stats)), list(stats))
    right.set_ylim(len(stats) - 0.45, -0.55)
    right.set_xlim(-6, 106)
    right.set_xticks(range(0, 101, 25))
    right.xaxis.set_major_formatter(PercentFormatter(100))
    right.set_xlabel("Research panel success", labelpad=12, color=ink, fontsize=10)
    right.grid(axis="x", color="#dde6ea")
    for index, (method, row) in enumerate(stats.items()):
        estimate = row["research_rate"]
        color, marker, _ = STYLE[method]
        if estimate["ci95"]:
            low, high = estimate["ci95"]
            right.hlines(index, 100 * low, 100 * high, colors=color, linewidth=2.2)
        for rate, count in Counter(estimate["values"]).items():
            right.scatter(
                [100 * rate] * count,
                np.linspace(index - 0.20, index + 0.20, count + 2)[1:-1],
                s=18,
                color=color,
                alpha=0.5,
            )
        right.scatter(
            100 * estimate["mean"],
            index,
            marker=marker,
            s=62,
            edgecolor=color,
            linewidth=1.8,
            facecolor="white",
            zorder=3,
        )
    fig.legend(
        *left.get_legend_handles_labels(),
        loc="upper right",
        ncol=len(stats),
        bbox_to_anchor=(0.97, 0.965),
        frameon=False,
        labelcolor=ink,
        fontsize=10,
    )
    repetitions = next(iter(stats.values()))["research_rate"]["n"]
    caption = (
        "One search per method. No uncertainty interval."
        if repetitions == 1
        else f"{repetitions} searches per method. Thin lines show runs. Right panel shows means and 95% bootstrap intervals."
    )
    if local:
        caption = "One recorded program. Both methods use the same numeric variants and scenes. No independent repetitions."
    if numeric:
        start = jobs[0]["lineage"][0]["start"]
        caption = (
            f"Shared {start} start. {repetitions} local searches per method. Thin lines show runs. "
            "Intervals describe variation across numerical search seeds."
        )
    fig.text(0.055, 0.035, caption, fontsize=9, color="#516677")
    with mpl.rc_context({"svg.hashsalt": "mipt-airi", "svg.fonttype": "none"}):
        fig.savefig(path, format="svg", metadata={"Date": None, "Title": task})
    # Keep vector path data stable and free of trailing spaces in Git diffs.
    path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")
