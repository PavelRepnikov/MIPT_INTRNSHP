"""Build the ICML-style supplement from the portable, audited pilot tables."""

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from report import build

from . import audit_tables, check, figures

HERE = check.HERE
EPOCH = "1797441936"
ARMS = tuple(figures.ARMS)
LABEL = dict(zip(ARMS, ("B", "W", "E"), strict=True))


def table(name, rows):
    return build._command(name, [[str(x) for x in row] for row in rows])


def number(x):
    return f"{x:.2f}"


def difference(x):
    return "$" + (f"{x:+.2f}" if abs(x) >= 0.005 else "0.00") + "$"


def interval(bounds):
    return "$[" + ", ".join(number(v).replace("-0.00", "0.00") for v in bounds) + "]$"


def outcomes(summary, curves):
    rows = []
    for arm in ARMS:
        item = summary["methods"][arm]
        _, a, b = curves[arm]
        rows.append(
            [
                LABEL[arm],
                item["wins"],
                number(100 * item["wins"] / item["assigned"]),
                item["any"],
                item["five"],
                number((2 * a + b) / 4),
            ]
        )
    contrasts = []
    for pair in check.PAIRS:
        a, b = pair.split("-")
        test = summary["contrasts"][pair]["test"]
        name = LABEL[a] + "$-$" + LABEL[b]
        counts = "/".join(str(test[k]) for k in ("wins", "ties", "losses"))
        contrasts.append(
            [name, difference(test["effect_pp"]), interval(test["paired_95_pp"]), counts]
        )
    return table("outcomeRows", rows) + table("contrastRows", contrasts)


def diagnostic(linked, archive, masking):
    first = []
    for name, key in (
        ("Evaluated", "eligible"),
        ("Introduced tracker", "introduced"),
        ("Changed command", "motion"),
        ("Lift plus change", "motion_with_lift"),
        ("Net search gain", "net_gain"),
        ("Retained", "retained"),
        ("Selected", "selected"),
        ("Supplied placement", "writer"),
        ("Diagnostic win", "any_win"),
        ("Net tracker gain", "useful"),
    ):
        first.append(
            [
                name,
                *[linked[k]["first"][key]["slots"] for k in ("phase", "wrist")],
                *[linked["comparisons"][key][k] for k in ("phase_only", "wrist_only")],
            ]
        )
    discovery, removal = [], []
    for arm in ARMS:
        v = archive[arm]
        counts = v["counts"]
        discovery.append(
            [
                LABEL[arm],
                v["programs"],
                counts["founder_one"],
                counts["archive_one"],
                counts["leader_one"],
                counts["selected_one"],
                counts["archive_five"],
                counts["selected_five"],
            ]
        )
        m = masking[arm]
        removal.append(
            [
                LABEL[arm],
                m["counts"].get("probe", 0),
                m["changed_programs"],
                m["positive"],
                m["negative"],
                m["full_only"],
                m["hidden_only"],
            ]
        )
    return (
        table("pairedRows", first)
        + table("discoveryRows", discovery)
        + table("removalRows", removal)
    )


def computation(allocation, pooling):
    branches = []
    for arm in ("phase", "wrist"):
        entry = allocation[arm]["primary"]
        branches.append(
            [
                LABEL[arm] + " or E",
                entry["edits"],
                number(entry["rate"]["rule"]),
                number(entry["rate"]["random"]),
                difference(entry["effect_pp"]),
            ]
        )
    rates = []
    for arm in ARMS:
        entry = pooling[arm]
        by_size = {r["searches"]: r for r in entry["budgets"]}
        one, four = by_size[1], by_size[4]
        omits = entry["four_vs_one_omit_pp"]
        rates.append(
            [
                LABEL[arm],
                number(one["rate"]),
                number(four["rate"]),
                difference(four["vs_one_pp"]),
                interval([min(omits), max(omits)]),
            ]
        )
    return table("branchRows", branches) + table("poolRows", rates)


def screening_rows(results):
    rows = []
    for arm in ARMS:
        two, race, all_slots = (results[arm][key] for key in ("two", "race", "all"))
        if any(s["positions"] != 480 for s in (two, race, all_slots)):
            raise ValueError("Expected 40 searches on 12 screening holdouts")
        if two["cost"] != 1600 or race["cost"] != two["cost"]:
            raise ValueError("Unbalanced screening cost")
        rows.append(
            [
                LABEL[arm],
                two["wins"],
                race["wins"],
                race["changed"],
                race["gains"],
                race["losses"],
                difference(race["effect_pp"]),
                difference(race["order_effect_pp"]),
                all_slots["wins"],
                f"{all_slots['cost']:,}",
            ]
        )
    return table("screenRows", rows)


def transfer_rows(results):
    if (results["starts"], results["distinct"]) != (128, 78):
        raise ValueError("Expected the independent deployment panel")
    budgets = {b["searches"]: b for b in results["budgets"]}
    rows = []
    for k in (1, 4):
        methods = budgets[k]["methods"]
        for arm in ("phase", "wrist"):
            comparison = budgets[k]["contrasts"][arm]
            rows.append(
                [
                    k,
                    LABEL[arm] + " or E",
                    number(methods["fresh"]["rate"]),
                    number(methods[arm]["rate"]),
                    number(methods[arm + "_rule"]["rate"]),
                    number(methods[arm + "_random"]["rate"]),
                    difference(comparison["effect_pp"]),
                    interval(comparison["layout_95_pp"]),
                    difference(comparison["omit_17_38_pp"]),
                ]
            )
    return table("transferRows", rows)


def geometry_rows(results):
    rows = []
    for arm in ARMS:
        group = results["methods"][arm]
        closest = group["closest"]
        changed = group["masked_comparisons"]["delta_gap_at_five_mm"]
        rows.append(
            [
                LABEL[arm],
                f"{group['misses']:,}",
                number(group["median_mm"]),
                group["within_1_mm"],
                group["within_5_mm"],
                f"{closest.get('depth', 0):,}",
                closest.get("transverse", 0),
                changed["n"],
                changed["closer"],
                changed["farther"],
            ]
        )
    return table("gapRows", rows)


def advance_rows(results):
    rows = []
    for key, name in (
        ("camera", "Camera with fallback"),
        ("rigid", "Pickup grip only"),
        ("without_progress", "Skip travel check"),
    ):
        item = results["rules"][key]
        if item["episodes"] != results["replayed"] or item["episodes"] != 9984:
            raise ValueError("Incomplete motion panel")
        rates = [
            number(100 * item[k]) if item[k] is not None else "---"
            for k in ("precision", "coverage")
        ]
        rows.append(
            [
                name,
                f"{item['flagged']:,}",
                f"{item['first_matches']:,}",
                *rates,
                f"{item['any_matches']:,}",
                item["flagged_successes"],
            ]
        )
    return table("advanceRows", rows)


def travel_rows(summary):
    rows = []
    for panel, metric, name, size in (
        ("deployment", "updated", "Tip when visible", 9984),
        ("validation", "tool", r"\midrule Validation, tool", 2020),
        ("validation", "updated", "Validation, tip", 2020),
    ):
        data = summary[panel]
        item = data[metric]
        if data["n"] != size:
            raise ValueError("Incomplete travel panel")
        check.equal(item["precision"], item["correct"] / item["flags"], "travel precision")
        check.equal(item["coverage"], item["correct"] / data["physical"], "travel coverage")
        rows.append(
            [
                name,
                f"{item['flags']:,}",
                f"{item['correct']:,}",
                number(100 * item["precision"]),
                number(100 * item["coverage"]),
                f"{item['any']:,}",
                item["wins"],
            ]
        )
    return table("travelRows", rows)


def costs(summary, probes, archive, deployment):
    rows = []
    stages = [
        ("Search", 9600, summary["stages"]["search"]),
        ("Validation", 4800, summary["stages"]["validation"]),
        ("Assessment", 5400, summary["stages"]["test"]),
    ]
    for name, doc in (("Selected", probes), ("Remaining", archive), ("Transfer", deployment)):
        stages.append((name, doc["usage"]["episodes"], doc["usage"]))
    for label, assigned, stage in stages:
        count = stage["counts"]
        rows.append(
            [
                label,
                f"{assigned:,}",
                f"{count['episodes']:,}",
                f"{count['actions']:,}",
                number(stage["timing"]["active_s"] / 3600),
            ]
        )
    return table("costRows", rows)


def supplements(summary):
    rows = []
    for contrast in check.PAIRS:
        left, right = contrast.split("-")
        for code, metric in (
            ("test", "Native"),
            ("auc", "Area"),
            ("any", r"$\geq 1$"),
            ("five", r"$\geq 5$"),
        ):
            item = summary["contrasts"][contrast][code]
            values = item["leave_one_out_pp"]
            rows.append(
                [
                    LABEL[left] + "$-$" + LABEL[right],
                    metric,
                    difference(item["effect_pp"]),
                    interval(item["paired_95_pp"]),
                    interval(item["bootstrap_95_pp"]),
                    interval(item["crossed_95_pp"]) if "crossed_95_pp" in item else "---",
                    interval((min(values), max(values))),
                ]
            )
    return table("sensitivityRows", rows)


def materials(root, folder):
    primary = audit_tables.summary(root)
    if primary["study"] != "peg-feedback-v1" or primary["usage"]["assigned"] != 19800:
        raise ValueError("The paper requires the frozen pilot")
    checks = check.read(root / "results" / "checkpoints.csv")
    runs = check.read(root / "results" / "runs.csv")
    readings = check.read(root / "replication" / "results" / "readings.csv")
    linked = audit_tables.summary(root / "mechanism")
    archive = audit_tables.summary(root / "archive")
    probes = audit_tables.summary(root / "probe")
    pools = audit_tables.summary(root / "pooling")
    deployment = audit_tables.summary(root / "deployment")
    branches = audit_tables.summary(root / "allocation")
    curves = figures.curves(checks)
    tables = (
        outcomes(primary, curves)
        + diagnostic(linked, archive["methods"], probes["methods"])
        + computation(branches, pools)
        + screening_rows(audit_tables.summary(root / "screening"))
        + transfer_rows(deployment)
        + geometry_rows(audit_tables.summary(root / "geometry"))
        + advance_rows(audit_tables.summary(root / "progress"))
        + travel_rows(audit_tables.summary(root / "trajectory"))
        + costs(primary, probes, archive, deployment)
        + supplements(primary)
    )
    (folder / "values.tex").write_text(tables)
    figures.save(
        folder,
        {
            "pipeline": (figures.pipeline, ()),
            "performance": (figures.discovery, (checks, runs)),
            "camera": (figures.evidence, (readings, archive["methods"])),
            "compute": (figures.budgets, (pools,)),
        },
    )


def compile_pdf(folder, style):
    build.install_style(folder, style)
    subprocess.run(
        ["tectonic", "--untrusted", "--keep-logs", "pilot.tex"],
        cwd=folder,
        check=True,
        env=dict(os.environ, SOURCE_DATE_EPOCH=EPOCH),
    )
    for line in (folder / "pilot.log").read_text(errors="replace").splitlines():
        if any(
            s in line
            for s in (
                "Overfull",
                "Missing character:",
                "undefined references",
                "Citation " + chr(96),
            )
        ):
            raise ValueError(line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--style", type=Path, help="Local copy of the ICML 2025 style archive")
    parser.add_argument("--out", type=Path, default=HERE / "pilot.pdf")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    from .release import portable

    portable(HERE)
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        materials(HERE, folder)
        shutil.copyfile(HERE / "pilot.tex", folder / "pilot.tex")
        compile_pdf(folder, args.style)
        content = (folder / "pilot.pdf").read_bytes()
        if args.check:
            if content != args.out.read_bytes():
                raise ValueError("Different PDF. Check the Tectonic version and cached fonts.")
        else:
            with args.out.open("xb") as file:
                file.write(content)
    print(args.out)


if __name__ == "__main__":
    main()
