"""Reproducible ICML-style report on the camera-conditioned pickup experiment."""

import argparse
import csv
import shutil
import tempfile
from pathlib import Path

from rewind.paper import commands, figures_to
from search import logs

from .. import paper
from ..pace import design as pace
from ..policy import require
from . import design as d
from . import figures, publish

LABELS = {
    "prior": "Earlier",
    "parent": "Timing",
    "fixed": "Fixed",
    "single": "One test",
    "double": "Two tests",
}
NAMES = {"volume": "Volume", "reach": "Reach", "unchanged": "Otherwise"}


def table(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def starting_point():
    outcomes = table(pace.HERE / "results/test.csv")
    samples = table(pace.HERE / "retention.csv")
    wins, losses = [], []
    for row, r in zip(outcomes, samples, strict=True):
        require(row["seed"] == r["seed"] and row["learned_same_through_81"] == "1", "same pickup")
        if row["learned"] == "W":
            wins.append(r)
        elif row["learned_category"] == "no_entry" and row["wrist_fit"] == "0":
            losses.append(r)
    require((len(wins), len(losses)) == (958, 19), "timing groups")
    return wins, losses


def benefit(item):
    return f"{100 * item['delta'] / item['n']:+.2f}"


def interval(item):
    return "$[" + ", ".join(f"{100 * z:+.2f}" for z in item["interval"]) + "]$"


def decisions(rule):
    rows = []
    for i, (k, t, slot) in enumerate(rule["tests"]):
        feature, units = [("volume", r"cm$^3$"), ("reach", "mm")][k]
        rows.append(
            f"{'If' if i == 0 else 'Otherwise, if'} {feature} exceeds {t}\\,{units}, use pickup {slot}."
        )
    return " ".join(rows) + " In all other cases use the timing winner's original pickup."


def numbers(choice, assessment, report, trials):
    selected = report["preferred"]
    comparisons = report["comparisons"]
    row = comparisons[selected + "/parent"]
    old = comparisons[selected + "/prior"]
    fixed = report["rules"]["fixed"]["default"]
    best = max(trials, key=lambda t: t["wins"])
    cost = report["cost"]
    values = {
        "Program": {
            "parent": "timing winner",
            "fixed": "fixed pickup",
            "single": "one-test rule",
            "double": "two-test rule",
        }[selected],
        "Chosen": LABELS[selected],
        "ChosenHits": f"{report['test'][selected]:,}",
        "ChosenRate": f"{100 * report['test'][selected] / row['n']:.2f}",
        "PriorHits": report["test"]["prior"],
        "ParentHits": f"{report['test']['parent']:,}",
        "Gains": row["gains"],
        "Losses": row["losses"],
        "EffectPP": benefit(row),
        "EffectCI": interval(row),
        "LegacyDelta": benefit(old),
        "LegacyRange": interval(old),
        "OldGain": old["gains"],
        "OldLoss": old["losses"],
        "FixedSlot": fixed,
        "MineHits": choice["census"]["wins"],
        "Pairs": len(choice["matched"]) // 2,
        "PanelSize": len(choice["matched"]),
        "BestScreen": best["wins"],
        "BestSlot": best["slot"],
        "SingleRule": decisions(report["rules"]["single"]),
        "DoubleRule": decisions(report["rules"]["double"]),
        "Matches": f"{sum(sum(r['matched']) for r in assessment['direct'].values()):,}",
        "TotalSteps": f"{sum(r['commands'] for r in cost):,}",
        "Actual": f"{sum(r['executions'] for r in cost):,}",
        "Assigned": f"{sum(r['assigned'] for r in cost):,}",
        "Minutes": paper.minutes(cost),
        "Interrupted": sum(r["interrupted"] for r in cost),
        "Faults": sum(r["policy_faults"] for r in cost),
    }
    fit = {r["slot"]: r["wins"] for r in choice["calibration"]}
    kept = [trials[i] for i in choice["finalists"]]
    values["Library"] = paper.rows(
        [
            [
                t["slot"],
                t["rear_mm"],
                f"{t['height10'] / 10:+.1f}",
                t["rise_mm"],
                t["ramp"],
                t["wins"],
                fit[t["slot"]],
            ]
            for t in kept
        ]
    )
    values["Selection"] = paper.rows(
        [
            [
                label if k != selected else r"\textbf{" + label + "}",
                report["validation"].get(k, "--"),
                f"{report['test'][k]:,}",
                f"{100 * report['test'][k] / 2048:.2f}",
            ]
            for k, label in LABELS.items()
        ]
    )
    keys = [
        ("parent", "prior"),
        ("fixed", "parent"),
        ("single", "parent"),
        ("double", "parent"),
        ("double", "fixed"),
        ("double", "single"),
    ]
    effects = []
    for k, j in keys:
        v = comparisons[k + "/" + j]
        effects.append(
            [
                LABELS[k] + " / " + LABELS[j],
                v["gains"],
                v["losses"],
                "$" + benefit(v) + "$",
                interval(v),
            ]
        )
    values["Paired"] = paper.rows(effects)
    branches = report["branches"]
    order = [["volume", "reach"][test[0]] for test in report["rules"]["double"]["tests"]] + [
        "unchanged"
    ]
    values["Branches"] = paper.rows(
        [
            [
                NAMES[b["measurement"]],
                b["slot"],
                f"{b['starts']:,}",
                b["parent_wins"],
                b["wins"],
                b["gains"],
                b["losses"],
            ]
            for k in order
            for b in branches
            if b["rule"] == "double" and b["measurement"] == k
        ]
    )
    effects = []
    for k in order:
        if k not in report["before_74"]:
            continue
        r = report["before_74"][k]
        for i, j in enumerate(("parent", "double")):
            item = r[j]
            effects.append(
                [
                    NAMES[k] if not i else "--",
                    "Changed" if i else "Original",
                    r["starts"],
                    item["held_74"],
                    item["fit_and_held_74"],
                    "--" if item["paired_tilt"] is None else f"{item['paired_tilt']:.1f}",
                ]
            )
    values["Mechanics"] = paper.rows(effects)
    restored = []
    for key, label in [
        ("rear_mm", "Rear offset"),
        ("height10", "Pinch height"),
        ("rise_mm", "Lift height"),
        ("ramp", "Lift duration"),
    ]:
        entry = report["fields"][key]
        result = entry["paired"]
        restored.append(
            [
                label,
                entry["changed"],
                result["restored"],
                result["gains"],
                result["losses"],
                interval(result) if entry["changed"] else "--",
            ]
        )
    values["FieldRows"] = paper.rows(restored)
    values["Eligible"] = f"{result['n']:,}"
    values["FullWins"] = f"{result['full']:,}"
    values["Budget"] = paper.rows(
        [
            [
                {"search": "Search", "assessment": "Test", "ablation": "Ablation"}[r["stage"]],
                f"{r['assigned']:,}",
                f"{r['executions']:,}",
                f"{r['commands']:,}",
                paper.minutes([r]),
            ]
            for r in cost
        ]
    )
    return values


def write(folder, values, trials, layouts, rules, videos, clips):
    shutil.copyfile(d.HERE / "grip.tex", folder / "grip.tex")
    (folder / "values.tex").write_text(commands(values))
    figures_to(
        folder,
        {
            "tilt": (figures.drift, starting_point()),
            "screen": (figures.screen, (trials,)),
            "map": (figures.panel, (layouts, rules["double"])),
            "examples": (figures.motions, (videos, clips)),
        },
    )


def materials(folder):
    lock, selection, test = publish.content()
    report = logs.read(publish.OUT / "summary.json")
    videos = logs.read(d.HERE / "videos/index.json")
    require(
        report["registration"] == logs.digest(lock)
        and report["selection"] == logs.digest(selection)
        and report["assessment"] == logs.digest(test) == videos["assessment"]
        and report["comparisons"] == test["data"]["comparisons"],
        "pickup paper inputs",
    )
    choice = selection["data"]
    trials = list(publish.history(choice))
    layouts = []
    for row in table(publish.OUT / "test.csv"):
        layouts.append(
            {**row, "volume_cm3": int(row["volume_cm3"]), "reach_mm": int(row["reach_mm"])}
        )
    require(len(layouts) == d.TEST, "pickup plot layout count")
    write(
        folder,
        numbers(choice, test["data"], report, trials),
        trials,
        layouts,
        choice["rules"],
        videos,
        d.HERE / "videos",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=d.HERE / "grip.pdf")
    parser.add_argument("--plots", type=Path, default=d.HERE / "plots")
    parser.add_argument("--style", type=Path)
    parser.add_argument("--only-cached", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        materials(folder)
        paper.compile_pdf(folder, args.style, args.only_cached, basename="grip", epoch="1797753600")
        jobs = [(folder / "grip.pdf", args.out)] + [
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
