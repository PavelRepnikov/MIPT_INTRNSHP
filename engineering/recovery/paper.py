"""Build the ICML-style repair report and figures from the independent checks and tables."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import matplotlib as mpl

from report import build
from wrist.figures import STYLE

from . import check, distance_check, figures
from . import protocol as p
from .confirmation import check as case_check
from .confirmation import example as case_example
from .confirmation import release as case_release
from .protocol import require
from .subsets import check as phase_check
from .subsets import release as phase_release
from .transfer import check as transfer_check
from .transfer import release as transfer_release

EPOCH = "1797542002"
HERE = p.HERE
PDF = HERE / "repair.pdf"
PLOTS = HERE / "plots"
DISPLAY = {"parent": "Parent", "masked": "Masked", "usual": "Ordinary", "context": "Context"}


def count(v):
    return f"{v:,}"


def pct(v):
    return f"{v:.2f}"


def signed(v):
    return f"{v:+.2f}" if abs(v) >= 0.005 else "0.00"


def interval(bounds):
    return "$[" + ", ".join(signed(x) for x in bounds) + "]$" if bounds else "---"


def table(name, rows):
    return build._command(name, [[str(v) for v in row] for row in rows])


def values(summary, replay):
    r = summary["registered"]
    n, m = r["parents"], r["starts"]
    flow = summary["enrollment"]
    by_arm = flow["by_arm"]
    stage = flow["stages"]
    stats = summary["programs"]
    main, direct, proof, edits, transfers, calls, behavior = [], [], [], [], [], [], []
    for arm, label in DISPLAY.items():
        d = r["deployed"][arm]
        raw = r["direct"][arm]
        u = by_arm[arm]
        admitted = r["policies"].get(arm, {}).get("gates", {})
        main.append(
            [
                label,
                admitted.get("adopt", 0) if arm != "parent" else "---",
                d["wins"],
                pct(d["wins_percent"]),
                count(d["faults"]),
                pct(d["faults_percent"]),
            ]
        )
        direct.append(
            [
                label,
                raw["wins"],
                pct(raw["wins_percent"]),
                count(raw["faults"]),
                count(raw["no_observation"]),
                raw["wins_gained"],
                raw["wins_lost"],
            ]
        )
        calls.append(
            [
                label,
                u["assigned"],
                u["dispatched"],
                u["known_replies"],
                count(u["input_tokens"]),
                count(u["output_tokens"]),
                f"{u['seconds'] / 60:.1f}",
            ]
        )
        if arm == "parent":
            continue
        consumed = stats["arms"][arm]["adopted"]
        full = summary["supplement"]["arms"][arm]["deployed"]
        proof.append(
            [
                label,
                consumed["complete"],
                consumed["parent_fault"],
                consumed["parent_fault_and_win"],
                consumed["resolved_kept_positive"],
                consumed["resolved_no_prior_win"],
                consumed["any_fault_to_win"],
                consumed["resolved_with_conversion"],
            ]
        )
        edits.append(
            [
                label,
                u["status"].get("accepted", 0),
                admitted.get("adopt", 0),
                admitted.get("lost_success", 0),
                admitted.get("no_reduction", 0),
                admitted.get("unavailable", 0),
                consumed["changed_all_phases"],
            ]
        )
        transfers.append(
            [
                label,
                *[
                    count(d[k])
                    for k in (
                        "parent_fault_to_success",
                        "parent_fault_to_clean_failure",
                        "fault_persisted",
                        "parent_fault_unobserved",
                        "new_fault",
                        "wins_gained",
                        "wins_lost",
                    )
                ],
            ]
        )
        for key, name in (("fault_to_success", "Win"), ("fault_to_completed_failure", "Miss")):
            item = full[key]
            behavior.append(
                [
                    label + " / " + name,
                    *[
                        count(item[k])
                        for k in (
                            "attempts",
                            "zero_parent_steps",
                            "continued",
                            "continued_no_arm",
                            "grasped",
                            "lifted",
                            "entered",
                        )
                    ],
                ]
            )
    primary = r["primary"]
    effects = [
        ("Context $-$ ordinary", primary),
        ("Ordinary $-$ masked", r["ablation"]),
        ("Context $-$ ordinary, direct", r["direct_success"]),
        *((f"{DISPLAY[a]} $-$ parent", r["vs_parent"][a]) for a in p.ARMS),
        ("Fewer faults, context", r["secondary"]),
    ]
    comparisons = []
    for label, info in effects:
        rank = "/".join(str(info[k]) for k in ("better", "tied", "worse"))
        comparisons.append(
            [
                label,
                "$" + signed(info["effect_pp"]) + "$",
                rank,
                *[
                    interval(info[k])
                    for k in ("student_95_pp", "parent_bootstrap_pp", "crossed_bootstrap_pp")
                ],
            ]
        )
    time, reruns = [], []
    for s, target in zip(p.STAGES[1:], ("Drafts", "Revisions", "Assessment"), strict=True):
        row = stage[s]
        groups = row["executions"]
        count_assigned = row["usage"].get("positions", 0)
        time.append(
            [
                target,
                count(count_assigned),
                count(row["dispatch"].get("confirmed", 0)),
                count(groups.get("episodes", 0)),
                count(groups.get("actions", 0)),
                count(row["outcomes"].get("interrupted", 0)),
                f"{row['timing']['active_s'] / 60:.1f}",
            ]
        )
        rr = replay["stages"][s]
        reruns.append(
            [
                target,
                count(rr["comparisons"]),
                count(rr["executions_completed"]),
                count(rr["classifications"].get("exact", 0)),
                count(rr["changed"]["actions"]),
                count(rr["changed"]["state_hashes"]),
                count(rr["native_changed"]),
                f"{rr['timing']['active_s'] / 60:.1f}",
            ]
        )
    probability = primary["two_sided_p"]
    macros = {
        "Families": n,
        "Starts": m,
        "NEligible": flow["exceptions"]["eligible"]["parents"],
        "Positions": count(n * m),
        "Effect": signed(primary["effect_pp"]),
        "Reduction": signed(r["secondary"]["effect_pp"]),
        "Crossed": interval(primary["crossed_bootstrap_pp"]),
        "SecondaryInterval": interval(r["secondary"]["crossed_bootstrap_pp"]),
        "Student": interval(primary["student_95_pp"]),
        "Pvalue": f"={probability:.3f}" if probability >= 0.001 else "<0.001",
        "Better": primary["better"],
        "Worse": primary["worse"],
        "Tied": primary["tied"],
        "OmitParent": interval(primary["omit_parent_pp"]),
        "OmitStart": interval(primary["omit_layout_pp"]),
        "HeldFaults": count(r["deployed"]["parent"]["faults"]),
        "FaultParents": stats["parent_fault"],
        "SkilledParents": stats["parent_fault_and_win"],
        "Calls": count(sum(u["dispatched"] for u in by_arm.values())),
        "InputTokens": count(sum(u["input_tokens"] for u in by_arm.values())),
        "OutputTokens": count(sum(u["output_tokens"] for u in by_arm.values())),
        "Episodes": count(sum(v.get("executions", {}).get("episodes", 0) for v in stage.values())),
        "Actions": count(sum(v.get("executions", {}).get("actions", 0) for v in stage.values())),
        "Reserved": count(summary["budget"]["positions"]),
        "Minutes": f"{sum(v['timing']['active_s'] for v in stage.values()) / 60:.1f}",
        "AllRepeats": count(sum(v["executions_completed"] for v in replay["stages"].values())),
        "RepeatMinutes": f"{sum(v['timing']['active_s'] for v in replay['stages'].values()) / 60:.1f}",
    }
    tables = {
        "ArmRows": main,
        "DirectRows": direct,
        "AdoptRows": edits,
        "ProofRows": proof,
        "TransferRows": transfers,
        "CallRows": calls,
        "BehaviorRows": behavior,
        "ComparisonRows": comparisons,
        "TimeRows": time,
        "ReplayRows": reruns,
    }
    return "".join(
        "\\newcommand{\\" + k + "}{" + str(v) + "}\n" for k, v in macros.items()
    ) + "".join(table(k, v) for k, v in tables.items())


def distance_values(checked):
    """Use matched pairs for the two closest-approach comparisons."""
    rows = []
    for arm in p.ARMS:
        group = checked[arm]["all"]
        counts = [
            [panel[k] for k in ("closer", "tied", "farther")]
            for panel in (group["matched"], group["complete"])
        ]
        require(sum(counts[0]) == sum(counts[1]), "matched distance counts")
        rows.append(
            [DISPLAY[arm], sum(counts[0]), *(" / ".join(map(str, values)) for values in counts)]
        )
    return table("DistanceRows", rows)


def phase_values(stats, intervals, repeat):
    """The extra simulator experiment is reported separately from the randomized study."""
    deployments, effects, diagnostic = [], [], []
    for arm in p.ARMS:
        screen = stats["screen"][arm]
        passing = screen["full_adoptions"]
        gates = passing["gate"]
        diagnostic.append(
            [
                DISPLAY[arm],
                screen["proper_subsets"],
                screen["adoptions"]["full"],
                *(gates.get(k, 0) for k in ("site_only", "other_only", "both", "neither")),
                passing["can_omit_site"],
                passing["smaller_as_good"],
                screen["new_adoptions"],
            ]
        )
        for rule in phase_check.RULES:
            row = stats["fresh"][f"{arm}_{rule}"]
            fresh = row["parent"]["all"]
            vs = row[f"{arm}_full"]["all"]
            deployments.append(
                [
                    DISPLAY[arm] if rule == "full" else "",
                    rule.capitalize(),
                    screen["adoptions"][rule],
                    fresh["success"],
                    vs["success_gained"],
                    vs["success_lost"],
                    count(fresh["fault"]),
                    count(fresh["grasped"]),
                    count(fresh["lifted"]),
                ]
            )

        def fields(metric, comparison=intervals[arm]):
            item = comparison[metric]
            return [
                "$" + signed(item["subset_minus_full_pp"]) + "$",
                interval(item["crossed_95_pp"]),
            ]

        effects.append([DISPLAY[arm], *fields("success"), *fields("fault"), *fields("lifted")])

    baseline = stats["fresh"]["parent"]["parent"]["all"]
    deployments.insert(
        0,
        [
            "Parent",
            "---",
            "---",
            baseline["success"],
            "---",
            "---",
            *(count(baseline[k]) for k in ("fault", "grasped", "lifted")),
        ],
    )
    stages = repeat["stages"].values()
    quantities = {
        "ExtraEpisodes": sum(t["executions"]["episodes"] for t in stats["cost"].values()),
        "FreshEpisodes": stats["cost"]["test"]["executions"]["episodes"],
        "ExtraRepeats": sum(t["executions_completed"] for t in stages),
        "ExtraExact": sum(t["classifications"].get("exact", 0) for t in stages),
        "ExtraNative": sum(t["native_changed"] for t in stages),
    }
    return (
        table("MaskRows", diagnostic)
        + table("SubsetRows", deployments)
        + table("PhaseEffects", effects)
        + "".join("\\newcommand{\\" + k + "}{" + count(v) + "}\n" for k, v in quantities.items())
    )


def transfer_values(summary, repeat):
    labels = {**DISPLAY, "draft": "Draft", "recipient": "Original"}
    studies = {"main": "Main", "allocation": "Allocation"}
    screened = []
    paired = []
    for row in summary["screen"]:
        choice = r"\fn{" + row["function"] + "}" if row["priority"] else "---"
        screened.append(
            [
                studies[row["study"]],
                labels[row["arm"]],
                *(row[k] for k in ("valid", "distinct", "reduced", "lost_success", "adopt")),
                row["pair"] or "---",
                choice,
                row["wins"],
                row["faults"],
            ]
        )
    for row in summary["fresh"]:
        paired.append(
            [
                studies[row["study"]],
                labels[row["arm"]],
                *(
                    row[k]
                    for k in (
                        "wins",
                        "kept",
                        "lost",
                        "gained",
                        "faults",
                        "cleared",
                        "new_faults",
                        "fault_to_win",
                        "fault_to_miss",
                    )
                ),
            ]
        )
    require(len(paired) == 10 and len(screened) == 8, "preservation tables")
    stages = repeat["stages"].values()
    quantities = {
        "TransferScreen": summary["cost"]["screen"]["executions"]["episodes"],
        "TransferTest": summary["cost"]["test"]["executions"]["episodes"],
        "TransferRepeats": sum(v["executions_completed"] for v in stages),
        "TransferExact": sum(v["classifications"].get("exact", 0) for v in stages),
        "TransferNative": sum(v["native_changed"] for v in stages),
    }
    return (
        table("TransferChoices", screened)
        + table("TransferResults", paired)
        + "".join("\\newcommand{\\" + k + "}{" + count(v) + "}\n" for k, v in quantities.items())
    )


def case_values(discovery, result, repeat):
    labels = {"parent": "Original", "subset": "Perception", "full": "Full", "other": "Other"}
    rows, rates = [], []
    for label, study in (("Earlier", discovery), ("Fresh", result)):
        for role, name in labels.items():
            row = study["programs"][role]
            require(
                row["assigned"] == row["observed"] + row["incomplete"]
                and row["kept"] + row["lost"] == row["original_wins"]
                and row["kept"] + row["gained"] == row["wins"]
                and row["fault_to_win"] + row["fault_to_miss"] == row["cleared"],
                "case partitions",
            )
            fields = (
                "wins",
                "kept",
                "kept_identical",
                "lost",
                "gained",
                "faults",
                "cleared",
                "new_faults",
                "continued",
                "fault_to_win",
                "fault_to_miss",
                "incomplete",
            )
            baseline = ("wins", "faults", "incomplete")
            rows.append(
                [
                    label if role == "parent" else "",
                    name,
                    *(
                        count(row[k]) if role != "parent" or k in baseline else "---"
                        for k in fields
                    ),
                ]
            )
            if label == "Earlier":
                continue
            values = [name]
            for k, n in (
                ("faults", "observed"),
                ("kept", "original_wins"),
                ("fault_to_win", "original_faults"),
            ):
                bounds = row[k + "_wilson_95_pct"]
                if n != "observed" and role == "parent":
                    values += ["---", "---"]
                else:
                    values += [
                        f"{count(row[k])}/{count(row[n])}" if row[n] else "---",
                        "$[" + ", ".join(pct(v) for v in bounds) + "]$" if bounds else "---",
                    ]
            rates.append(values)
    stage = repeat["stages"]["test"]
    quantities = {
        "CaseEpisodes": result["cost"]["test"]["executions"]["episodes"],
        "CaseKey": result["programs"]["subset"]["original_key_errors"],
        "CaseRepeat": stage["executions_completed"],
        "CaseExact": stage["classifications"].get("exact", 0),
        "CaseChanged": stage["native_changed"],
    }
    decision = {True: "passed", False: "failed", None: "could not be assessed"}[result["primary"]]
    require(result["programs"]["subset"]["complete_repair"] is result["primary"], "primary repair")
    return (
        table("CaseResults", rows)
        + table("CaseIntervals", rates)
        + "\\newcommand{\\CaseDecision}{"
        + decision
        + "}\n"
        + "".join("\\newcommand{\\" + k + "}{" + count(v) + "}\n" for k, v in quantities.items())
    )


def combined_cost(studies):
    """Sum execution costs without pooling assessments or counting fallback assignments twice."""
    executions = commands = repeated = 0
    seconds = repeat_seconds = 0.0
    for stages, verification in studies:
        repeats = verification["stages"]
        require(set(stages) - {"survey"} == set(repeats), "all studies verified")
        for stage, record in stages.items():
            seconds += record["timing"]["active_s"]
            if stage == "survey":
                continue
            original, replay = record["executions"], repeats[stage]
            require(original["episodes"] == replay["comparisons"], "verified record count")
            executions += original["episodes"]
            commands += original["actions"]
            repeated += replay["executions_completed"]
            repeat_seconds += replay["timing"]["active_s"]
    quantities = {
        "StudyExecutions": count(executions),
        "StudyCommands": count(commands),
        "StudyHours": pct(seconds / 3600),
        "StudyRepeats": count(repeated),
        "StudyRepeatHours": pct(repeat_seconds / 3600),
    }
    return "".join("\\newcommand{\\" + k + "}{" + v + "}\n" for k, v in quantities.items())


def materials(folder):
    check.verify(bootstrap=True)
    tables, summary, _, _ = check.files(HERE / "results")
    replay = json.loads((HERE / "replication/summary.json").read_bytes())
    for stage, row in replay["stages"].items():
        require(
            row["comparisons"]
            == summary["enrollment"]["stages"][stage]["executions"].get("episodes", 0),
            "replay coverage",
        )
    phases = phase_check.verify(intervals=True)
    intervals = json.loads((HERE / "subsets/results/intervals.json").read_bytes())
    repeated = phase_release.verify_repeats(phases)
    transfers = transfer_check.verify()
    reproduction = transfer_release.verify_repeats(transfers)
    discovery = case_example.verify()
    case = case_check.verify()
    case_repeat = case_release.verify_repeats(case)
    (folder / "values.tex").write_text(
        values(summary, replay)
        + distance_values(distance_check.verify())
        + phase_values(phases, intervals, repeated)
        + transfer_values(transfers, reproduction)
        + case_values(discovery, case, case_repeat)
        + combined_cost(
            [
                (summary["enrollment"]["stages"], replay),
                (phases["cost"], repeated),
                (transfers["cost"], reproduction),
                (case["cost"], case_repeat),
            ]
        )
    )
    jobs = {
        "pipeline": (figures.pipeline, summary),
        "assessment": (figures.assessment, summary),
        "effort": (figures.effort, tables["pairs"]),
        "transfers": (figures.transfers, summary),
    }
    plots = folder / "plots"
    plots.mkdir()
    with mpl.rc_context(STYLE):
        for name, (make, items) in jobs.items():
            fig = make(items)
            fig.savefig(folder / f"{name}.pdf", metadata={"CreationDate": None, "ModDate": None})
            fig.savefig(plots / f"{name}.png", dpi=225)


def compile_pdf(folder, style):
    build.install_style(folder, style)
    subprocess.run(
        ["tectonic", "--untrusted", "--keep-logs", "repair.tex"],
        cwd=folder,
        check=True,
        env=dict(os.environ, SOURCE_DATE_EPOCH=EPOCH),
    )
    lines = (folder / "repair.log").read_text(errors="replace").splitlines()
    for line in lines:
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
    parser.add_argument("--out", type=Path, default=PDF)
    parser.add_argument("--plots", type=Path, default=PLOTS)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        materials(folder)
        shutil.copyfile(HERE / "repair.tex", folder / "repair.tex")
        compile_pdf(folder, args.style)
        files = [(folder / "repair.pdf", args.out)] + [
            (s, args.plots / s.name) for s in sorted((folder / "plots").iterdir())
        ]
        if not args.check:
            require(not any(path.exists() for _, path in files), "new report paths")
            args.plots.mkdir(exist_ok=True, parents=True)
        for src, dst in files:
            if args.check:
                require(src.read_bytes() == dst.read_bytes(), "regenerated " + dst.name)
            else:
                with dst.open("xb") as file:
                    file.write(src.read_bytes())
    print(args.out)


if __name__ == "__main__":
    main()
