"""Build the ICML-style report from the frozen decisions, published tables and replay checks."""

import argparse
import shutil
import tempfile
from pathlib import Path

from discovery.design import STAGES
from discovery.design import check as ensure
from experiments import records
from joint import paper as typeset
from lessons import publish as files
from lessons.paper import duration
from rewind.paper import commands, figures_to, signed, table
from search import logs

from . import (
    archive_review,
    check,
    figures,
    films,
    plan,
    progress,
    publish,
    replay,
    sensitivity,
    settling,
)

HERE = plan.HERE
PHASE = {"prefix": "Shared", "fork": "Branches", "validation": "Selection", "test": "Test"}
TASK = {"peg": "Peg", "assembly": "Assembly"}
ROLE = {"prefix": "Shared", "record": "Record", "audit": "Audit"}
EPOCH = "1797897600"


def load():
    verified = check.verify()
    replayed = check.replays()
    check.signals()
    check.earlier()
    files.verify(archive_review.outputs(), archive_review.OUT)
    data = {n: check.table(publish.OUT / (n + ".csv")) for n in check.TABLES}
    data.update(
        summary=logs.read(publish.OUT / "summary.json"),
        support=verified["support_among_met"],
        cpu=check.timing(),
        processors=sensitivity.verify(),
        reelections=check.table(HERE / "affinity/choices.csv"),
        cpu_timing=logs.read(HERE / "runtime.json")["timing"],
        selection=logs.read(plan.RECEIPTS / "choices.json")["choices"],
        diagnostic=logs.read(progress.OUT / "summary.json"),
        accuracy=check.table(progress.OUT / "accuracy.csv"),
        earlier=check.table(archive_review.OUT / "accuracy.csv"),
        conditions=check.conditions(),
        margins=logs.read(HERE / "conditions/summary.json"),
        movies=logs.read(films.OUT / "index.json"),
        replayed=replayed,
        policy=logs.read(replay.OUT / "policy.json"),
        physics=logs.read(replay.OUT / "physics.json"),
        reruns=check.table(replay.OUT / "policy.csv"),
        files=logs.read(publish.OUT / "journal.json")["files"],
    )
    movies = data["movies"]
    ensure(
        data["summary"]["test"] == movies["test"] and films.schedule() == movies["groups"],
        "same films and representative selection",
    )
    for item in movies["movies"]:
        for suffix, key in ((".mp4", "sha256"), (".png", "still_sha256")):
            path = films.OUT / (item["name"] + suffix)
            ensure(records.file_hash(path) == item[key], "verified camera file")
    stable = logs.read(replay.OUT / "settling.json")
    data["settling_seconds"] = stable.pop("elapsed_s")
    exact, summary = settling.derive(settling.schedule(), stable["episodes"])
    ensure(
        exact == stable and (replay.OUT / "settling.csv").read_bytes() == summary,
        "one-second stability check",
    )
    data["settling"] = stable["summary"]
    return data


def pretty(number):
    return f"{int(number):,}"


def effect(number):
    return signed(number) if number else "0.00"


def percent(n, total):
    return f"{100 * n / total:.2f}" if total else "---"


def paired_rows(pairs):
    return table(
        [
            (
                TASK[r["task"]] if r["repeat"] == "1" else "",
                r["repeat"],
                *(
                    r[k]
                    for k in ("record_wins", "audit_wins", "gains", "losses", "both", "neither")
                ),
                "$" + effect(float(r["difference_pp"])) + "$",
            )
            for task in TASK
            for r in pairs
            if r["task"] == task
        ]
    )


def selected(choices, pairs):
    rows = []
    for item in choices:
        code = item["version"]
        if code:
            _, role, label = code.split("-")
            code = ROLE[role][0] + label.lstrip("0")
        r = next(
            r for r in pairs if int(r["repeat"]) == item["repeat"] and r["task"] == item["task"]
        )
        a = item["arm"]
        rows.append(
            (
                TASK[item["task"]],
                item["repeat"],
                ROLE[a],
                code or "---",
                item["eligible"],
                item["train"]["success"] if code else "---",
                item["validation"]["success"] if code else "---",
                item["remaining"]["validation_faults"],
                item["remaining"]["training_faults"],
                r[a + "_wins"],
                r[a + "_faults"],
            )
        )
    return table(rows)


def marker_rows(report):
    results = []
    for group, title in (("command", "Command"), ("hand", "Hand"), ("all", "Total")):
        x = report["forecast_progress"][group]["validation"]
        results.append(
            (
                title,
                x["paired"],
                x["met_on_training"],
                x["also_met"],
                x["grasped"],
                x["lifted"],
                x["success"],
            )
        )
    return table(results)


def training_choices(report):
    return table(
        [
            (
                label,
                *(
                    report["training_ties"][key][k]
                    for k in (
                        "changed",
                        "lifts",
                        "lifted_gains",
                        "lifted_losses",
                        "wins",
                        "success_gains",
                        "success_losses",
                        "proposal_faults",
                    )
                ),
            )
            for key, label in (
                ("native", "Recency"),
                ("rise", "Hand rise"),
                ("hold", "Steady opening"),
            )
        ]
    )


def program_rows(report):
    return table(
        [
            (
                role,
                p["n"],
                p["admission"].get("admitted", 0),
                p["versions"],
                p["reserved"],
                p["admission"].get("duplicate", 0),
                p["finger_only"],
                p["command_zero_arm"],
                p["command_empty"],
                p["wins"],
                p["faults"],
                pretty(p["steps"]),
            )
            for key, role in ROLE.items()
            for p in (report["programs"][key],)
        ]
    )


def forecast_rows(report):
    return table(
        [
            (
                title if k == "prefix" else "",
                arm,
                r["n"],
                *(
                    r["status"].get(f, 0)
                    for f in (
                        "missing_or_malformed",
                        "no_comparison",
                        "unknown",
                        "flat",
                        "opposite",
                        "short",
                        "met",
                    )
                ),
                r["with_changed_command"],
                r["with_net_win"],
                r["eligible_readings"],
            )
            for part, title in (("train", "Train"), ("validation", "Selection"))
            for k, arm in ROLE.items()
            for r in (report["forecasts"][part][k],)
        ]
    )


def changes(report):
    return table(
        [
            (
                name if a == "record" else "",
                ROLE[a],
                *(
                    x[k]
                    for k in (
                        "n",
                        "reserved",
                        "admitted_after_reserved",
                        "same_reserved",
                        "finger_only",
                        "issued_after_idle",
                        "same_metric_direction",
                        "original_threshold_met",
                        "newly_met",
                    )
                ),
            )
            for key, name in (("first", "First"), ("all", "All"))
            for a, x in report["transitions"][key].items()
        ]
    )


def motion_rows(group):
    return table(
        [
            (
                label if k == "prefix" else "",
                ROLE[k],
                x["paired"],
                x["changed"],
                x["length_only"],
                x["same"],
                x["unavailable"],
                x["gains"],
                x["losses"],
                x["both"],
                x["neither"],
            )
            for stage, label in (("train", "Train"), ("validation", "Selection"))
            for k in ROLE
            for x in (group[stage][k],)
        ]
    )


def compute(report):
    rows = []
    seconds = 0
    partial = False
    for stage in STAGES:
        times = [r for k, r in report["panels"].items() if k.endswith("/" + stage)]
        active = sum(r["active_seconds"] for r in times)
        seconds += active
        short = any(r["partial"] for r in times)
        partial |= short
        row = report["accounting"][stage]
        rows.append(
            (
                PHASE[stage],
                pretty(row["assignments"]),
                pretty(row["distinct"]),
                pretty(row["commands"]),
                row["interrupted"],
                row["fault"],
                row["success"],
                sum(r["probes"] for r in times),
                duration({"active_s": active, "partial": short}),
            )
        )
    return {
        "StageRows": table(rows),
        "StudyHours": duration({"active_s": seconds, "partial": partial}),
        "TotalActions": pretty(sum(x["commands"] for x in report["accounting"].values())),
        "TotalTrials": pretty(sum(x["distinct"] for x in report["accounting"].values())),
        "Assigned": pretty(sum(x["assignments"] for x in report["accounting"].values())),
        "TrainingTrials": pretty(
            sum(report["accounting"][s]["assignments"] for s in ("prefix", "fork"))
        ),
        "TrainingCommands": pretty(
            sum(report["accounting"][s]["commands"] for s in ("prefix", "fork"))
        ),
        "Probes": report["training_replays"]["replays"],
        "ProbeMatches": report["training_replays"]["matched"],
        "ProbeFields": report["training_replays"]["fields_matched"],
        "CallRows": table(
            [
                (
                    role,
                    x["reserved"],
                    x["replies"],
                    pretty(x["input_tokens"]),
                    pretty(x["output_tokens"]),
                    x["abridged"],
                    x["without_replay"],
                    f"{x['model_seconds']:.1f}",
                )
                for k, role in ROLE.items()
                for x in (report["cost_by_arm"][k],)
            ]
        ),
    }


def replication(data):
    all_runs = data["replayed"]
    policies = all_runs["policy"]
    original = data["policy"]
    stable = data["settling"]
    films = data["movies"]
    return {
        "Episodes": pretty(policies["records"]),
        "Exact": pretty(policies["matched"]),
        "SameSuccess": pretty(policies["same_success"]),
        "SameOutcome": pretty(policies["same_outcome"]),
        "Diverged": pretty(policies["records"] - policies["matched"]),
        "States": pretty(all_runs["physics"]["states"]),
        "ReplayHours": duration(original["timing"]),
        "PhysicsHours": duration(data["physics"]["timing"]),
        "ReplayActions": pretty(policies["repeat_commands"]),
        "SuccessfulAssemblies": stable["replays"],
        "StableAssemblies": stable["every_sample"],
        "AtEnd": stable["after_1s"],
        "StableSeconds": f"{data['settling_seconds']:.1f}",
        "MovieCount": len(films["movies"]),
        "MoviePairs": len(films["groups"]),
        "MovieSeconds": f"{films['elapsed_s']:.1f}",
        "SameVerdict": sum(x["same_verdict"] for x in all_runs["forecasts"].values()),
        "SameMean": sum(x["same_mean"] for x in all_runs["forecasts"].values()),
        "ReplayRows": table(
            [
                (
                    name,
                    *(
                        pretty(original[k].get(column, 0))
                        for column in (
                            "records",
                            "matched",
                            "same_outcome",
                            "same_success",
                            "commands",
                            "repeat_commands",
                        )
                    ),
                )
                for k, name in (
                    ("all", "All"),
                    ("primary", "Test"),
                    ("wins", "Wins"),
                    ("paired", "Forecast pairs"),
                )
            ]
        ),
    }


def earlier_rows(accuracy):
    """Compare indicators on a common denominator within each archived task."""
    rows = []
    for task, title in {**TASK, "kits": "Kits", "hang": "ToolHang"}.items():
        counts = []
        size = None
        for marker in ("close", "rise", "hold"):
            cells = [
                r
                for r in accuracy
                if r["panel"] == "validation" and r["task"] == task and r["marker"] == marker
            ]
            seen, empty, tp, fp, fn, tn = (
                sum(int(r[k]) for r in cells) for k in ("seen", "empty", "tp", "fp", "fn", "tn")
            )
            ensure(seen and tp + fp + fn + tn == seen, "complete archived contingency table")
            denominators = (seen, empty, tp + fn)
            ensure(size in (None, denominators), "same set of archived lifts")
            size = denominators
            counts.extend((tp, fp))
        rows.append((title, *map(pretty, (*size, *counts))))
    return table(rows)


def goal_rows(summary, task):
    """Use paired columns for whole trials and for the selected suffix alone."""
    labels = {
        "peg": ("Depth", "Horizontal", "Vertical"),
        "assembly": ("Insert xy", "Cap xy", "Cap height", "Insert free", "Cap free"),
    }
    subsets = [
        summary[f"{task}/{arm}/{scope}"]
        for scope in ("all", "after")
        for arm in ("record", "audit")
    ]

    def entry(item, key):
        if not item["n"]:
            return "---"
        count = item["only"][key]
        distance = item["median_mm"].get(key)
        return str(count) if distance is None else f"{count} ({distance:.1f})"

    rows = [("Episodes", *(item["n"] for item in subsets))]
    rows.append(("Process lost", *(item["faults"] if item["n"] else "---" for item in subsets)))
    for label, key in zip(labels[task], check.TERMS[task], strict=True):
        rows.append((label, *(entry(x, key) for x in subsets)))
    return table(rows)


def choice_sensitivity(data):
    """Report the selection scores separately from the sequential CPU checks."""
    (switch,) = (r for r in data["reelections"] if r["changed"] == "True")
    ensure(
        (switch["repeat"], switch["original"], switch["repeat_choice"])
        == ("3", "assembly-audit-05.2", "assembly-audit-06.1"),
        "one changed decision in the third assembly search",
    )
    scores = []
    for name, title in (("chosen", "5, V2"), ("alternative", "6, V1")):
        scores.append(
            (
                title,
                *(
                    switch[f"{name}_{run}_{panel}_faults"]
                    for panel in ("training", "validation")
                    for run in ("first", "again")
                ),
            )
        )
    processors = data["processors"]
    probes = []
    for i, (name, cpu) in enumerate(sensitivity.ORDER, 1):
        p = processors["passes"][name]
        x, y = p["completed"], p["lost"]
        ensure(p["cpu"] == cpu and (x["n"], y["n"]) == (60, 17), "paired CPU sample")
        probes.append(
            (
                i,
                cpu,
                x["status"].get("finished", 0),
                y["status"].get("one_more_reply", 0),
                x["status"].get("exit", 0) + y["status"].get("exit", 0),
                x["exits_near_limit"] + y["exits_near_limit"],
                duration(p),
            )
        )
    return {"AllocationRows": table(probes), "SwitchRows": table(scores)}


def values(data):
    report = data["summary"]
    diagnostic = data["diagnostic"]
    arms = report["arms"]
    effect_rows = report["primary"]
    totals = effect_rows["mean"]
    prog = list(report["programs"].values())
    cost = report["usage"]
    met = diagnostic["forecast_progress"]["all"]["validation"]
    supported = data["support"]["train"]
    cpu = data["cpu"]
    values = {
        "ConditionSteps": pretty(data["margins"]["steps"]),
        "ConditionHours": duration(data["margins"]["timing"]),
        "PegRequirements": goal_rows(data["conditions"], "peg"),
        "AssemblyRequirements": goal_rows(data["conditions"], "assembly"),
        "FullForecasts": supported.get("complete", 0),
        "Consistent": supported.get("every_start", 0),
        "MetStarts": supported.get("assigned", 0),
        "MetEligible": supported.get("eligible", 0),
        "MetReached": supported.get("reached", 0),
        "CPULoss": cpu["lost"]["n"],
        "CPUFinish": cpu["completed"]["n"],
        "CPUExited": cpu["lost"]["status"].get("exit", 0),
        "CPUExtra": cpu["lost"]["status"].get("one_more_reply", 0),
        "CPUNear": cpu["lost"]["exits_near_limit"],
        "CPUHours": duration(data["cpu_timing"]),
        "MainEffect": effect(totals["mean_pp"]),
        "RepeatEffects": ", ".join(effect(v) for v in totals["difference_pp"]),
        "MainSD": f"{totals['sd_pp']:.2f}",
        "PegEffect": effect(effect_rows["peg"]["mean_pp"]),
        "PegSD": f"{effect_rows['peg']['sd_pp']:.2f}",
        "AssemblyEffect": effect(effect_rows["assembly"]["mean_pp"]),
        "AssemblySD": f"{effect_rows['assembly']['sd_pp']:.2f}",
        "Pairs": paired_rows(data["pairs"]),
        "Decisions": selected(data["selection"], data["pairs"]),
        "FamilyRows": program_rows(report),
        "SignalRows": marker_rows(diagnostic),
        "TieRows": training_choices(diagnostic),
        "EarlierRows": earlier_rows(data["earlier"]),
        "ForecastRows": forecast_rows(report),
        "FollowRows": changes(report),
        "ActionRows": motion_rows(report["forecasts"]),
        "NewWins": sum(int(x["gains"]) for x in data["pairs"]),
        "LostWins": sum(int(x["losses"]) for x in data["pairs"]),
        "SharedChoices": sum("-prefix-" in (x["version"] or "") for x in data["selection"]),
        "SamePolicy": report["same_policy_pairs"],
        "Admitted": sum(p["admission"].get("admitted", 0) for p in prog),
        "Duplicate": sum(p["admission"].get("duplicate", 0) for p in prog),
        "Invalid": sum(p["admission"].get("invalid", 0) for p in prog),
        "Incomplete": sum(p["admission"].get("incomplete", 0) for p in prog),
        "Missing": sum(p["admission"].get("missing", 0) for p in prog),
        "Reserved": sum(p["reserved"] for p in prog),
        "Versions": sum(p["versions"] for p in prog),
        "TrainingWins": sum(p["wins"] for p in prog),
        "PairedForecasts": met["paired"],
        "Met": met["met_on_training"],
        "Confirmed": met["also_met"],
        "Grasps": met["grasped"],
        "Lifts": met["lifted"],
        "Goals": met["success"],
        "Replies": cost["replies"],
        "TokensIn": pretty(cost["input_tokens"]),
        "TokensOut": pretty(cost["output_tokens"]),
        "ModelSeconds": f"{cost['model_seconds']:.1f}",
        "InputMismatch": cost["input_mismatches"],
        **compute(report),
        **replication(data),
        **choice_sensitivity(data),
    }
    for k in figures.ARMS:
        label = ROLE[k]
        stats = arms[k]
        values[label + "Wins"] = stats["wins"]
        values[label + "Faults"] = stats["faults"]
        values[label + "Rate"] = percent(stats["wins"], stats["n"])
        values[label + "Met"] = report["forecasts"]["train"][k]["status"].get("met", 0)
        values[label + "Measured"] = report["forecasts"]["train"][k]["evaluable"]
        values[label + "Changed"] = report["forecasts"]["train"][k]["with_changed_command"]
    return values


def write(folder, data):
    shutil.copyfile(HERE / "intent.tex", folder / "intent.tex")
    (folder / "values.tex").write_text(commands(values(data)))
    index = data["movies"]
    pair = next(g["clips"] for g in index["groups"] if g["kind"] == "short")
    ensure(pair[0]["version"] == "peg-audit-04.0" and pair[0]["repeat"] == 1, "reported example")
    figures_to(
        folder,
        {
            "pipeline": (figures.pipeline, ()),
            "forecasts": (figures.forecast_map, (data["forecasts"], data["programs"])),
            "learning": (figures.curves, (data["learning"],)),
            "steps": (figures.curves, (data["learning"], "training_steps")),
            "lifts": (figures.lift_history, (data["trials"], data["programs"])),
            "events": (figures.landmarks, (data["milestones"], data["pairs"])),
            "accuracy": (figures.accuracy, (data["accuracy"],)),
            "closing": (figures.close_case, (index, films.OUT, pair)),
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "intent.pdf")
    parser.add_argument("--plots", type=Path, default=HERE / "plots")
    parser.add_argument("--style", type=Path)
    parser.add_argument("--only-cached", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        write(folder, load())
        typeset.compile_pdf(folder, args.style, args.only_cached, basename="intent", epoch=EPOCH)
        jobs = [(folder / "intent.pdf", args.out)] + [
            (s, args.plots / s.name) for s in sorted((folder / "plots").iterdir())
        ]
        if not args.check:
            ensure(not any(p.exists() or p.is_symlink() for _, p in jobs), "new report paths")
        for src, dst in jobs:
            if args.check:
                ensure(dst.read_bytes() == src.read_bytes(), "regenerated " + dst.name)
            else:
                dst.parent.mkdir(exist_ok=True, parents=True)
                with dst.open("xb") as file:
                    file.write(src.read_bytes())
    print("Verified" if args.check else "Built", args.out)


if __name__ == "__main__":
    main()
