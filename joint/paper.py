"""Build the ICML-style study and plots from the committed results."""

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from report import build
from rewind.paper import commands, figures_to
from search import logs

from . import design as d
from . import figures, summary
from .aperture import fit
from .aperture import publish as aperture
from .pace import publish as pace
from .policy import require
from .route import geometry, publish

NAMES = {"joint": "Joint", "staged": "One stage", "blind": "Numerical"}
CONTROLS = {
    "incumbent": "Prior",
    "incumbent_rescue": "Prior + recovery",
    "start_grasp": "Initial grasp",
    "start_approach": "Initial approach",
    "no_refit": "No wrist refit",
    "start_grasp_no_refit": "Initial grasp, no fit",
    "no_rescue": "No recovery",
    "start": "Initial policy",
    "rewind": "P08 + recovery",
    "step8": "Search 1116-10",
}
EPOCH = "1797674400"


def rows(lines):
    return "\n".join(" & ".join(map(str, row)) + r" \\" for row in lines)


def signed(rate):
    return f"{100 * rate:+.1f}"


def effect(item):
    return "$" + signed(item["delta"] / item["n"]) + "$"


def interval(item):
    return "$[" + ", ".join(signed(x) for x in item["interval"]) + "]$"


def comparisons(final):
    result = []
    for name, label in NAMES.items():
        if name == "joint":
            continue
        row = final["contrasts"]["joint_minus"][name]
        pos = sum(x > 0 for x in row["by_group"])
        neg = sum(x < 0 for x in row["by_group"])
        result.append(
            [label, effect(row), interval(row), pos, len(row["by_group"]) - pos - neg, neg]
        )
    return rows(result)


def methods(info):
    study = []
    for name, label in NAMES.items():
        scores = info[name]
        study.append(
            [
                label,
                scores["screen_unique"],
                scores["validation_wins"],
                scores["wins"],
                f"{100 * scores['wins'] / scores['starts']:.1f}",
            ]
        )
    return rows(study)


def group_rows(table):
    answer = []
    for j in range(1, 11):
        entries = [r for r in table if r["group"] == j]
        require([r["method"] for r in entries] == list(NAMES), "all three methods")
        answer.append(
            [
                j,
                *[
                    r[key]
                    for r in entries
                    for key in ("slot", "screen_wins", "validation_wins", "wins")
                ],
            ]
        )
    return rows(answer)


def effects(final):
    rows_out = []
    for name, label in CONTROLS.items():
        left = final["policies"][name]
        gap = final["contrasts"]["selected_minus"][name]
        rows_out.append(
            [label, left["wins"], gap["gains"], gap["losses"], effect(gap), interval(gap)]
        )
    return rows(rows_out)


def minutes(items):
    seconds = sum(r["active_s"] for r in items)
    if any(r["lower_bound"] for r in items):
        return r"$\geq$" + f"{seconds // 6 / 10:.1f}"
    return f"{seconds / 60:.1f}"


def costs(items):
    def entry(label, r):
        return [
            label,
            f"{r['assigned']:,}",
            f"{r['executions']:,}",
            f"{r['commands']:,}",
            r["model_slots"],
            f"{r['input_tokens']:,}",
            f"{r['output_tokens']:,}",
            minutes([r]),
        ]

    names = ["Proposals", "Search", "Extra search", "Test"]
    result = [entry(label, row) for label, row in zip(names, items, strict=True)]
    total = {k: sum(r[k] for r in items) for k in items[0] if k != "stage"}
    return rows(result) + "\n" + r"\midrule" + "\n" + rows([entry("Total", total)])


def failures(diagnostic):
    result = []
    for name, label in (
        ("selected", "Selected"),
        ("incumbent", "Prior"),
        ("start", "Initial"),
        ("no_refit", "No wrist refit"),
        ("start_grasp", "Initial grasp"),
    ):
        row = diagnostic[name]
        counts = row["counts"]
        result.append(
            [
                label,
                *[
                    counts[k]
                    for k in ("fault", "no_grasp", "no_lift", "no_entry", "short", "success")
                ],
                row["camera_last5_misses"],
            ]
        )
    return rows(result)


def settings(plan, choice):
    sets = [plan["start"], plan["incumbent"], choice["recipe"]]
    names = [
        ("rear_pct", "Grasp offset (\\% half length)", 1),
        ("floor_mm", "Minimum offset (mm)", 1),
        ("height10", "Grip height change (mm)", 10),
        ("gap_mm", "Tip gap (mm)", 1),
        ("via_mm", "Waypoint height (mm)", 1),
        ("carry", "Carry commands", 1),
        ("settle", "Settle commands", 1),
        ("ramp", "Drive commands", 1),
        ("extra_mm", "Extra final depth (mm)", 1),
        ("looks", "Late wrist measurements", 1),
        ("lead", "First measurement lead", 1),
        ("side10", "Lateral correction (mm)", 10),
        ("up10", "Vertical correction (mm)", 10),
    ]

    def values(k, mult):
        for r in sets:
            if k == "lead" and r["looks"] == 0:
                yield "---"
            else:
                yield f"{r[k] / mult:g}"

    return rows([[label, *values(k, mult)] for k, label, mult in names])


def values(plan, stages, report):
    tables, info = summary.tables(plan, stages)
    final = stages["assessment"]["data"]
    chosen = stages["refine"]["data"]["choice"]
    control = final["policies"]
    contrast = final["contrasts"]
    primary = contrast["joint_minus"]["staged"]
    numerical = contrast["joint_minus"]["blind"]
    practical = contrast["selected_minus"]["incumbent"]
    selected = control["selected"]
    mechanics = report["diagnostics"]["programs"]
    variants = ("selected", "start_grasp", "no_refit", "start_grasp_no_refit")
    matched = zip(*(control[k]["outcomes"] for k in variants), strict=True)
    results = {
        "MethodRows": methods(info),
        "PairRows": comparisons(final),
        "PanelRows": effects(final),
        "CombinedRows": group_rows(tables["finalists"]),
        "BudgetRows": costs(tables["cost"]),
        "FailureRows": failures(mechanics),
        "SettingRows": settings(plan, chosen),
        "JointHits": info["joint"]["wins"],
        "StagedHits": info["staged"]["wins"],
        "BlindHits": info["blind"]["wins"],
        "JointDelta": effect(primary),
        "JointCI": interval(primary),
        "NumericDelta": effect(numerical),
        "NumericCI": interval(numerical),
        "MainDelta": effect(practical),
        "MainCI": interval(practical),
        "Gained": practical["gains"],
        "Lost": practical["losses"],
        "PriorHits": control["incumbent"]["wins"],
        "StartHits": control["start"]["wins"],
        "SelectedHits": selected["wins"],
        "Pct": f"{100 * selected['wins'] / selected['starts']:.1f}",
        "PriorPct": f"{100 * control['incumbent']['wins'] / selected['starts']:.1f}",
        "NoFit": control["no_refit"]["wins"],
        "InitialGrasp": control["start_grasp"]["wins"],
        "BothRemoved": control["start_grasp_no_refit"]["wins"],
        "OnlyTogether": sum(row[0] == "W" and "W" not in row[1:] for row in matched),
        "InitialApproach": control["start_approach"]["wins"],
        "NoSwitch": control["no_rescue"]["wins"],
        "ChoiceSlot": chosen["slot"],
        "Confirmed": chosen["wins"],
        "Switches": mechanics["selected"]["warning"],
        "Interaction": effect(contrast["grasp_by_refit"]),
        "InteractionCI": interval(contrast["grasp_by_refit"]),
        "Errors": sum(t["policy_faults"] for t in tables["cost"]),
        "Restarts": sum(t["interrupted"] for t in tables["cost"]),
        "Executed": f"{sum(t['executions'] for t in tables['cost']):,}",
        "Calls": sum(t["model_slots"] for t in tables["cost"]),
        "Parsed": sum(t["parsed"] for t in tables["cost"]),
    }
    return results, info


def routing_values(report):
    selection = report["selection"]

    def rule(conditions):
        labels = []
        for k, op, cut in conditions:
            _, label, unit = geometry.FEATURES[k]
            relation = r"\leq" if op == "<=" else ">"
            unit = r"^\circ" if unit == "degrees" else r"\,\mathrm{mm}"
            labels.append(f"{label} " + f"${relation} {cut / 10:g}{unit}$")
        return " and ".join(labels) if labels else "All layouts"

    leaves = rows(
        [
            [rule(r["conditions"]), r["program"], r["starts"], r["adaptive"], r["fixed"]]
            for r in report["leaves"]
        ]
    )
    fits = rows(
        [
            [r["depth"], r["splits"], r["fit"]["wins"], r["held"]["wins"]]
            for r in selection["candidates"]
        ]
    )
    differences = []
    for k, title in [
        ("fixed", "Fitted constant"),
        ("challenger", "Main challenger"),
        ("prior", "Prior"),
    ]:
        r = report["comparisons"][k]
        differences.append([title, r["gains"], r["losses"], effect(r), interval(r)])
    return {
        "TreeRows": leaves,
        "FitRows": fits,
        "RuleRows": rows(differences),
        "UsedDepth": selection["depth"],
        "UsedSplits": len(report["leaves"]) - 1,
        "AnyWin": selection["any_training_win"],
        "ConstantID": selection["fixed"],
        "RoutedWins": report["adaptive"]["wins"],
        "ConstantWins": report["fixed"]["wins"],
        "Matches": 512 - report["mismatches"],
        "Additional": f"{sum(r['executions'] for r in report['cost']):,}",
        "Minutes": minutes(report["cost"]),
        "ExtraRestarts": sum(t["interrupted"] for t in report["cost"]),
    }


def repair_values(repair):
    report, rays = repair["report"], repair["rays"]
    chosen, costs = report["choice"], report["cost"]
    results = []
    for k, label in (("selected", "Challenger"), ("incumbent", "Prior")):
        counts = report["outcomes"][k]
        pair = report["paired"][k]
        results.append(
            [
                label,
                counts["original"],
                counts["repaired"],
                pair["gains"],
                pair["losses"],
                effect(pair),
                interval(pair),
            ]
        )
    a, b = (report["outcomes"][k] for k in ("selected", "incumbent"))
    method = (
        "retry the existing estimators",
        "aim at the visible center",
        "estimate edge transitions",
        "bound the square center",
        "vote on candidate squares",
    )[chosen["fit"]["rule"]]
    return {
        "ApertureRows": rows(results),
        "GuardCount": len(rays),
        "Unguarded": 512 - len(rays),
        "GuardMatchA": 512 - len(rays) - a["outside_mismatches"],
        "GuardMatchB": 512 - len(rays) - b["outside_mismatches"],
        "RepairSlot": chosen["slot"],
        "RepairRule": method,
        "RepairWindows": ", ".join(map(str, fit.WINDOWS[chosen["fit"]["window"]])),
        "RepairValidation": chosen["wins"],
        "GuardWins": a["eligible_repaired"],
        "GuardPriorWins": b["eligible_repaired"],
        "GuardRetry": report["controls"].get("retry", {}).get("wins", 0),
        "GuardCenter": report["controls"].get("center", {}).get("wins", 0),
        "RepairWins": a["repaired"],
        "RepairDelta": effect(report["paired"]["selected"]),
        "RepairCI": interval(report["paired"]["selected"]),
        "RepairVsPrior": effect(report["against_prior"]),
        "RepairVsPriorCI": interval(report["against_prior"]),
        "ApertureAssigned": f"{sum(x['assigned'] for x in costs):,}",
        "ApertureActual": f"{sum(x['executions'] for x in costs):,}",
        "ApertureMinutes": minutes(costs),
    }


def timing_values(report):
    names = {
        "parent": "Parent",
        "wait": "Five-command wait",
        "feedback": "Simple feedback",
        "learned": "Learned timing",
        "prior": "Prior",
        "repaired_prior": "Repaired prior",
        "challenger": "Challenger",
    }
    counts = report["outcomes"]
    comparisons = report["comparisons"]
    leader = report["preferred"]
    tests = []
    for pair in (
        "learned/parent",
        "learned/wait",
        "learned/feedback",
        "feedback/parent",
        "wait/parent",
        "parent/challenger",
        "repaired_prior/prior",
        "challenger/prior",
        "parent/repaired_prior",
        f"{leader}/prior",
        f"{leader}/repaired_prior",
    ):
        a, b = pair.split("/")
        row = comparisons[pair]
        require(counts[a]["wins"] - counts[b]["wins"] == row["delta"], "timing contrast")
        entry = [
            names[a],
            names[b],
            counts[a]["wins"],
            counts[b]["wins"],
            row["gains"],
            row["losses"],
            effect(row),
            interval(row),
        ]
        if entry not in tests:
            tests.append(entry)
    primary = comparisons["learned/parent"]
    chosen = report["choice"]["learned"]
    p = chosen["pace"]
    costs = report["cost"]
    variants = [counts[k] for k in pace.TIMED]
    return {
        "TimingRows": rows(tests),
        "TimingSlot": chosen["slot"],
        "TimingValidation": chosen["wins"],
        "TimingPreferred": names[leader],
        "TimingScore": report["choice"]["preferred"]["wins"],
        "TimingLeader": counts[leader]["wins"],
        "TimingBaseline": counts["prior"]["wins"],
        "TimingRepaired": counts["repaired_prior"]["wins"],
        "TimingLearned": counts["learned"]["wins"],
        "TimingParent": counts["parent"]["wins"],
        "TimingDelta": effect(primary),
        "TimingCI": interval(primary),
        "TimingTrigger": p["trigger"],
        "TimingTolerance": f"{p['tolerance10'] / 10:g}",
        "TimingWait": p["wait"],
        "TimingRamp": p["ramp"],
        "TimingTravel": p["travel"],
        "TimingGain": f"{p['gain10'] / 10:g}",
        "TimingSide": f"{p['side10'] / 10:g}",
        "TimingUp": f"{p['up10'] / 10:g}",
        "TimingFits": p["looks"],
        "TimingActual": f"{sum(x['executions'] for x in costs):,}",
        "TimingMinutes": minutes(costs),
        "TimingUnchanged": f"{sum(x['starts'] - x['prefix_mismatches'] for x in variants):,}",
        "TimingChanges": counts["learned"]["changed"],
    }


def materials(folder):
    plan, stages = summary.load()
    report = logs.read(d.HERE / "results" / "summary.json")
    videos = logs.read(d.HERE / "videos" / "index.json")
    require(
        report["receipts"] == {k: logs.digest(r) for k, r in stages.items()}
        and videos["assessment"] == report["receipts"]["assessment"],
        "paper sources",
    )
    numbers, info = values(plan, stages, report)
    supplemental, _ = publish.tables(*publish.content())
    require(supplemental == logs.read(d.HERE / "route/results/summary.json"), "camera comparison")
    numbers.update(routing_values(supplemental))
    repair = aperture.materials(d.HERE / "aperture", videos)
    numbers.update(repair_values(repair))
    traces = pace.materials(d.HERE / "pace", videos)
    timing = traces["report"]
    numbers.update(timing_values(timing))
    write(
        folder,
        numbers,
        info,
        stages["assessment"]["data"],
        videos,
        repair["rays"],
        traces,
    )


def write(folder, numbers, info, data, videos, rays, traces, movie_dir=d.HERE / "videos"):
    (folder / "values.tex").write_text(commands(numbers))
    shutil.copyfile(d.HERE / "joint.tex", folder / "joint.tex")
    figures_to(
        folder,
        {
            "pipeline": (figures.pipeline, ()),
            "search": (figures.search, (info,)),
            "ablations": (figures.ablations, (data,)),
            "traces": (figures.traces, (videos,)),
            "endings": (figures.endings, (videos, movie_dir)),
            "opening": (figures.opening, (rays,)),
            "alignment": (figures.alignment, (traces["report"]["alignment"],)),
            "decisions": (figures.decisions, (videos, traces)),
        },
    )


def compile_pdf(folder, style, cached, *, basename="joint", epoch=EPOCH):
    build.install_style(folder, style)
    subprocess.run(
        [
            "tectonic",
            "--untrusted",
            "--keep-logs",
            *(["--only-cached"] if cached else []),
            basename + ".tex",
        ],
        cwd=folder,
        check=True,
        env={**os.environ, "SOURCE_DATE_EPOCH": epoch},
    )
    for line in (folder / (basename + ".log")).read_text(errors="replace").splitlines():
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
    parser.add_argument("--out", type=Path, default=d.HERE / "joint.pdf")
    parser.add_argument("--plots", type=Path, default=d.HERE / "plots")
    parser.add_argument("--only-cached", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        materials(folder)
        compile_pdf(folder, args.style, args.only_cached)
        jobs = [(folder / "joint.pdf", args.out)] + [
            (s, args.plots / s.name) for s in sorted((folder / "plots").iterdir())
        ]
        if not args.check:
            require(not any(p.exists() or p.is_symlink() for _, p in jobs), "new output paths")
        for src, dst in jobs:
            if args.check:
                require(src.read_bytes() == dst.read_bytes(), "regenerated " + dst.name)
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                with dst.open("xb") as file:
                    file.write(src.read_bytes())
    print("Verified" if args.check else "Built", args.out)


if __name__ == "__main__":
    main()
