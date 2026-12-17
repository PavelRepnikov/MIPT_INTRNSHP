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

from . import check, figures
from . import protocol as p
from .protocol import require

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
    (folder / "values.tex").write_text(values(summary, replay))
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
