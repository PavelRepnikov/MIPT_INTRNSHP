"""Create the ICML-style follow-up from the public study tables and receipts."""

import argparse
import os
import shutil
import subprocess
import tempfile
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from statistics import median

import matplotlib as mpl

from report import build
from search import logs
from wrist.figures import STYLE

from . import contacts, direct, figures, forward, intervals, retreat, view
from . import design as d

EPOCH = "1797674400"


def table(rows):
    return "\n".join(" & ".join(map(str, row)) + r" \\" for row in rows)


def signed(value):
    """Round ties away from zero as in the browser's toFixed(2)."""
    rounded = Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{rounded:+.2f}"


def paired_rows(report):
    rows = []
    for panel, name in (("seen", "Search"), ("new", "Held back")):
        result = report[panel]
        rows.append((name, "Original", result["original"], "--", "--", "--"))
        for code, label in (
            ("straight", "Straight"),
            ("center", "Recenter"),
            ("selected", "Selected"),
        ):
            r = result[code]
            rows.append(
                ("", label, r["wins"], r["gains"], r["losses"], "$" + signed(r["delta_pp"]) + "$")
            )
    return table(rows)


def program_rows(data):
    src = {r["id"]: r for r in view.rows("sources")}
    results = []
    for r in data["controllers"]:
        p = r["parent"]
        origin = src[p]
        cases = [c for c in data["cases"] if c["parent"] == p]
        development = (
            [
                data["stats"]["screen"]["counts"][str(p)],
                sum(c["rescued"] for c in cases),
                sum(c["selected"] for c in cases),
            ]
            if cases
            else ["--"] * 3
        )
        results.append(
            (
                f"P{p:02}",
                origin["seed"],
                origin["job"].split("/")[-1],
                origin["slot"],
                *development,
                *(
                    r[key]
                    for key in (
                        "warnings",
                        "original",
                        "straight",
                        "center",
                        "selected",
                        "gains",
                        "losses",
                    )
                ),
            )
        )
    return table(results)


def cost_rows(stats, replications, comparison):
    rows = []
    for stage, name in (("screen", "Screen"), ("search", "Search"), ("assessment", "Transfer")):
        c = stats["cost"][stage]
        rows.append(
            (name, f"{c['executions']:,}", f"{c['commands']:,}", f"{c['active_seconds'] / 60:.2f}")
        )
    for stage, name in (("direct", "Direct grid"), ("forward", "Direct transfer")):
        r = replications[stage]
        c = r["summary"]
        rows.append(
            (name, f"{c['executions']:,}", f"{c['commands']:,}", f"{r['seconds'] / 60:.2f}")
        )
    c = comparison["summary"]
    rows.append(
        (
            "Zero shift",
            f"{c['executions']:,}",
            f"{c['commands']:,}",
            f"{comparison['seconds'] / 60:.2f}",
        )
    )
    return table(rows)


def development_values(data):
    search = data["stats"]["search"]
    chosen = search["selected"]
    chosen_move = search["selected_move"]
    history = view.rows("distance_checks")
    hits = [r for r in history if r["win"]]
    selected = [r for r in hits if r["move"] == chosen]
    distances = [r["sixth_gap_mm"] - r["warning_gap_mm"] for r in selected]
    budget = view.rows("opportunities")[10]
    folds = view.rows("leave_one_out")
    return {
        "Chosen": chosen,
        "Rescued": search["rescued"],
        "Breadth": search["controllers"],
        "TotalHits": len(hits),
        "ChosenHits": len(selected),
        "ChosenBreadth": chosen_move["parents"],
        "SingleRate": f"{search['single_uniform_numerical'] * 100:.2f}",
        "BackTarget": f"{-chosen_move['shift']:.1f}",
        "Drive": f"{chosen_move['drive']:.1f}",
        "InitialTicks": chosen_move["ticks"],
        "EarlyPenalty": sum(r["farther_at_six"] for r in hits),
        "MedianIncrease": f"{median(distances):.1f}",
        "EarliestFinish": min(r["commands_after_warning"] for r in selected),
        "LatestFinish": max(r["commands_after_warning"] for r in selected),
        "OmissionWins": sum(r["withheld_wins"] for r in folds),
        "OmissionSame": sum(r["chosen"] == chosen for r in folds),
        "BestTen": f"{budget['expected_best_single']:.2f}",
        "AnyTen": f"{budget['expected_cases']:.2f}",
        "NarrowWins": sum(r["wins"] for r in data["moves"][17:]),
        "WideWins": sum(r["wins"] for r in data["moves"][2:17]),
        "TimingRows": table(
            (
                r["commands"],
                r["trials_kept"],
                r["wins_kept"],
                r["cases_retaining_win"],
                r["best_single_count"],
            )
            for r in view.rows("patience")
            if r["commands"] in (1, 6, 9, 10, 13, 14)
        ),
    }


def retreat_rows(results):
    rows = []
    for key, name in (("development", "Stalls"), ("seen", "Search"), ("new", "Held back")):
        r = results[key]
        rows.append(
            (
                name,
                r["zero_wins"],
                r["wins"],
                r["gains"],
                r["losses"],
                f"${r['zero_shift_median_axial_mm']:+.1f}$",
                f"${r['selected_median_axial_mm']:+.1f}$",
            )
        )
    return table(rows)


def contact_rows(results):
    rows = []
    for key, name in (
        ("development", "Development"),
        ("seen", "Search programs"),
        ("new", "Held back"),
    ):
        for code, result in (("miss", "Miss"), ("win", "Win")):
            r = results["by_group"][key][code]
            rows.append(
                (
                    name if code == "miss" else "",
                    result,
                    r["trials"],
                    r["camera_any"],
                    r["camera_final_above_0n"],
                    r["camera_final"],
                    r["camera_final_above_10n"],
                    r["peg_final"],
                    r["camera_and_peg_final"],
                    f"{r['median_projection_mm']:.1f}",
                )
            )
    return table(rows)


def values(data, replicas, comparison):
    stats = data["stats"]
    report = stats["transfer"]
    costs = list(stats["cost"].values())
    values = {
        **development_values(data),
        "ProgramRows": program_rows(data),
        "PairedRows": paired_rows(report),
        "CostRows": cost_rows(stats, replicas, comparison),
        "RetreatRows": retreat_rows(data["retreat"]),
        "ContactRows": contact_rows(data["contacts"]),
        "ReplayCommands": f"{data['contacts']['commands']:,}",
        "ReplayMinutes": f"{data['contacts']['seconds'] / 60:.1f}",
        "HeldContact": data["contacts"]["by_group"]["new"]["miss"]["camera_final"],
        "TotalExec": f"{sum(r['executions'] for r in costs):,}",
        "TotalCommands": f"{sum(r['commands'] for r in costs):,}",
        "TotalMin": f"{sum(r['active_seconds'] for r in costs) / 60:.1f}",
        "AllWarnings": report["seen"]["triggers"] + report["new"]["triggers"],
        "ActualTransfer": f"{stats['cost']['assessment']['executions']:,}",
        "RepeatDiff": sum(len(r["summary"]["mismatches"]) for r in replicas.values()),
    }
    for panel, label in (("seen", "Seen"), ("new", "Held")):
        r = report[panel]
        scores = r["selected"]
        values[label + "Base"] = r["original"]
        values[label + "Hits"] = scores["wins"]
        values[label + "Triggers"] = r["triggers"]
        values[label + "Gains"] = scores["gains"]
        values[label + "Losses"] = scores["losses"]
        values[label + "Change"] = signed(scores["delta_pp"])
        values[label + "CI"] = "[" + ", ".join(map(signed, scores["layout_interval_pp"])) + "]"
        alt = data["retreat"][panel]
        values[label + "Retreat"] = signed(alt["delta_pp"])
        values[label + "ZeroWins"] = alt["zero_wins"]
        reach = data["projection"][panel]["all"]
        values[label + "Pooled"] = f"{100 * reach['pooled']['fraction']:.1f}"
        values[label + "Within"] = f"{100 * reach['same']['fraction']:.1f}"
        values[label + "RetreatCI"] = "[" + ", ".join(map(signed, alt["layout_interval_pp"])) + "]"
    return values


def commands(values):
    return "".join("\\newcommand{\\" + k + "}{%\n" + str(v) + "%\n}\n" for k, v in values.items())


def figures_to(folder, jobs):
    plots = folder / "plots"
    plots.mkdir()
    with mpl.rc_context(STYLE):
        for name, (make, items) in jobs.items():
            plot = make(*items)
            plot.savefig(folder / f"{name}.pdf", metadata={"CreationDate": None, "ModDate": None})
            plot.savefig(plots / f"{name}.png", dpi=225)


def materials(folder):
    data = view.evidence()
    replicas = {"direct": logs.read(direct.DEST), "forward": logs.read(forward.OUT)}
    stats = data["stats"]
    d.require(
        replicas["direct"]["binding"]["selection"] == stats["cost"]["search"]["digest"],
        "search replication",
    )
    pairs = view.rows("paired")
    intervals.verify(pairs, stats["transfer"])
    intervals.verify_retreat(pairs, view.rows("paired", retreat.DEST), data["retreat"])
    comparison = logs.read(retreat.DEST / "summary.json")
    (folder / "values.tex").write_text(commands(values(data, replicas, comparison)))
    shutil.copyfile(d.HERE / "rewind.tex", folder / "rewind.tex")
    chosen = stats["search"]["selected"]
    figures_to(
        folder,
        {
            "pipeline": (figures.pipeline, (stats,)),
            "grid": (figures.grid, (data["cases"], view.rows("opportunities"), chosen)),
            "traces": (figures.traces, (data["cases"], data["videos"], chosen)),
            "transfer": (figures.transfer, (stats["transfer"], data["controllers"])),
            "fixture": (figures.fixture, (data["contacts"], view.rows("trials", contacts.OUT))),
        },
    )


def compile_pdf(folder, style, cached):
    build.install_style(folder, style)
    subprocess.run(
        [
            "tectonic",
            "--untrusted",
            "--keep-logs",
            *(["--only-cached"] if cached else []),
            "rewind.tex",
        ],
        cwd=folder,
        check=True,
        env={**os.environ, "SOURCE_DATE_EPOCH": EPOCH},
    )
    for line in (folder / "rewind.log").read_text(errors="replace").splitlines():
        if any(
            s in line
            for s in (
                "Overfull",
                "Missing character:",
                "undefined references",
                "Citation " + chr(96),
                "multiply defined",
            )
        ):
            raise ValueError(line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--style", type=Path, help="Local copy of the ICML 2025 archive")
    parser.add_argument("--out", type=Path, default=d.HERE / "rewind.pdf")
    parser.add_argument("--plots", type=Path, default=d.HERE / "plots")
    parser.add_argument("--only-cached", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        materials(folder)
        compile_pdf(folder, args.style, args.only_cached)
        jobs = [(folder / "rewind.pdf", args.out)] + [
            (s, args.plots / s.name) for s in sorted((folder / "plots").iterdir())
        ]
        if not args.check:
            d.require(not any(p.exists() or p.is_symlink() for _, p in jobs), "new output paths")
        for src, dst in jobs:
            if args.check:
                d.require(src.read_bytes() == dst.read_bytes(), "regenerated " + dst.name)
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                with dst.open("xb") as file:
                    file.write(src.read_bytes())
    print("Verified" if args.check else "Built", args.out)


if __name__ == "__main__":
    main()
