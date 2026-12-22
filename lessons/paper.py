"""Rebuild the ICML-style PDF and quantitative figures from the archived evidence."""

import argparse
import math
import shutil
import tempfile
from pathlib import Path
from statistics import median

from discovery.design import STAGES
from discovery.design import check as ensure
from experiments import records
from joint import paper as typeset
from rewind.paper import commands, figures_to, signed, table
from search import logs

from . import (
    cache_case,
    check,
    closing,
    diagnostics,
    figures,
    films,
    journal,
    plan,
    probe,
    publish,
    replay,
    runtime,
    settling,
    ties,
)

HERE = plan.HERE
ARMS = {"report": "F", "lesson": "H"}
TASKS = {"peg": "Peg", "assembly": "Assembly"}
ROLE_NAMES = {
    "extract": "Draft",
    "review": "Review",
    "prefix": "Shared",
    "report": "Facts",
    "lesson": "Hypotheses",
}
EPOCH = "1797897600"


def load():
    check.verify()
    checked = check.replays()
    data = {
        name: check.table(publish.OUT / (name + ".csv"))
        for name in ("calls", "programs", "learning", "pairs", "trials", "transfer", "milestones")
    }
    data["variation"] = checked["differences"]
    data["summary"] = logs.read(publish.OUT / "summary.json")
    data["files"] = logs.read(publish.OUT / "journal.json")["files"]
    data["selections"] = logs.read(journal.RECEIPTS / "choices.json")
    data["movies"] = logs.read(films.OUT / "index.json")
    for item in data["movies"]["movies"]:
        ensure(
            records.file_hash(films.OUT / (item["name"] + ".mp4")) == item["sha256"],
            "film evidence",
        )
    stable = logs.read(replay.OUT / "settling.json")
    data["settling_seconds"] = stable.pop("elapsed_s")
    totals, csv_data = settling.derive(settling.cases(films.rows()), stable["episodes"])
    ensure(
        stable == totals and csv_data == (replay.OUT / "settling.csv").read_bytes(),
        "same stability evidence",
    )
    data["settling"] = totals["summary"]
    data["stability"] = check.table(replay.OUT / "settling.csv")
    data["closing"] = check.table(closing.OUT)
    data["probes"] = logs.read(probe.OUT)
    data["diagnostics"] = logs.read(diagnostics.OUT)
    data["tie_selection"] = logs.read(ties.FROZEN)
    data["ties"] = logs.read(ties.OBSERVED)
    fork = logs.digest(logs.read(journal.RECEIPTS / "fork.json"))
    for name in ("probes", "diagnostics", "tie_selection"):
        ensure(data[name]["fork"] == fork, "same fork")
    ensure(
        data["ties"]["selection"] == logs.digest(data["tie_selection"]), "saved alternative choices"
    )
    for key in (*replay.MODES, "runtime"):
        data[key] = logs.read(runtime.OUT if key == "runtime" else replay.OUT / (key + ".json"))
        ensure(
            data[key]["test"] == data["summary"]["test"] == data["movies"]["test"],
            "same held-out experiment",
        )
    return data


def pretty(number):
    return f"{int(number):,}"


def grouped(rows, key):
    return sum(int(x[key]) for x in rows)


def effect(number):
    return signed(number) if number else "0.00"


def paired_rows(pairs):
    out = []
    for task, label in TASKS.items():
        subset = [r for r in pairs if r["task"] == task]
        for j, r in enumerate(subset):
            out.append(
                (
                    label if j == 0 else "",
                    r["repeat"],
                    r["report_wins"],
                    r["lesson_wins"],
                    r["gains"],
                    r["losses"],
                    r["both"],
                    r["neither"],
                    "$" + effect(float(r["difference_pp"])) + "$",
                )
            )
    return table(out)


def version(s):
    if not s:
        return "---"
    _, branch, key = s.split("-")
    return {"prefix": "P", "report": "F", "lesson": "H"}[branch] + key.lstrip("0")


def selection_rows(items, test):
    rows = []
    for item in items:
        task, repeat, arm = item["task"], item["repeat"], item["arm"]
        pair = next(p for p in test if p["task"] == task and int(p["repeat"]) == repeat)
        counts = item["remaining"]
        rows.append(
            (
                TASKS[task],
                repeat,
                ARMS[arm],
                item["eligible"],
                version(item["version"]),
                item["train"]["success"] if item["train"] else "---",
                item["validation"]["success"] if item["validation"] else "---",
                counts["validation_faults"],
                counts["training_faults"],
                pair[arm + "_wins"],
                pair[arm + "_faults"],
            )
        )
    return table(rows)


def duration(timing):
    seconds = timing["active_s"]
    if timing.get("partial"):
        return f"at least {math.floor(seconds / 36) / 100:.2f}"
    return f"{seconds / 3600:.2f}"


def verification(data):
    all_runs = list(data["physics"]["groups"].values())
    policy = data["policy"]
    movies = data["movies"]
    selected = policy["all"]
    variation = data["variation"]
    ensure(
        variation["records"] == variation["same_prefix"]
        and variation["transitions"] == {"policy_error -> truncated": variation["records"]}
        and selected["same_success"] == selected["records"],
        "longer replays with identical recorded prefixes and success flags",
    )
    tags = data["summary"]["training_replays"]
    measured = data["probes"]["results"]
    durations = data["summary"]["panels"]
    steps = 0
    for name, seal in data["files"].items():
        if not name.endswith("/seal.json") or not ("/prefix/" in name or "/fork/" in name):
            continue
        for row in seal["data"]["rows"].values():
            for v in row["versions"]:
                if v["name"] in row.get("diagnostics", {}):
                    steps += v["train"][row["execution"]["layout"]]["steps"]
    return {
        "DiagnosticCount": tags["replays"],
        "DiagnosticMatched": tags["matched"],
        "DiagnosticSteps": pretty(steps),
        "SignalMatched": tags["fields_matched"],
        "TrainingShadows": grouped(durations.values(), "probes"),
        "TrainingLost": grouped(durations.values(), "lost_probes"),
        "ProbeCount": len(measured),
        "ProbeActions": pretty(grouped(measured, "steps")),
        "ProbeMatched": sum(m["status"] == "matched" for m in measured),
        "ProbeTime": round(sum(m["seconds"] for m in measured), 1),
        "PhysicalCount": pretty(grouped(all_runs, "records")),
        "PhysicalSteps": pretty(grouped(all_runs, "commands")),
        "PhysicalStates": pretty(grouped(all_runs, "states")),
        "PhysicalHours": duration(data["physics"]["timing"]),
        "PolicyHours": duration(policy["timing"]),
        "ProgramChanged": pretty(data["variation"]["records"]),
        "ExtraActions": pretty(selected["repeat_commands"] - selected["commands"]),
        "ProgramCount": pretty(selected["records"]),
        "ProgramSteps": pretty(selected["repeat_commands"]),
        "ProgramMatched": pretty(selected["matched"]),
        "SameSuccess": pretty(selected["same_success"]),
        "SameOutcome": pretty(selected["same_outcome"]),
        "ProgramTest": pretty(policy["primary"]["records"]),
        "ProgramWins": pretty(policy["wins"]["records"]),
        "ProgramPairs": pretty(policy["paired"]["records"]),
        "ResetNote": (
            f"RGB rounding was needed on {pretty(selected['rounded_resets'])} resets."
            if selected["rounded_resets"]
            else "No rerun required RGB rounding."
        ),
        "SettleCommands": pretty(data["settling"]["commands"]),
        "SettleSeconds": f"{data['settling_seconds']:.1f}",
        "FilmCount": len(movies["movies"]),
        "FilmSteps": pretty(grouped(movies["movies"], "steps")),
        "FilmMinutes": round(movies["elapsed_s"] / 60, 1),
    }


def expenses(report, calls):
    data = report["usage"]
    units = data["input_tokens"]
    generated = data["output_tokens"]
    ensure(data["reserved"] == 60, "provider requests")
    panels = report["panels"]
    roles = report["usage_by_role"]
    usage = table(
        [
            (
                label,
                roles[k]["reserved"],
                roles[k]["replies"],
                pretty(roles[k]["input_tokens"]),
                pretty(roles[k]["output_tokens"]),
                round(roles[k]["model_seconds"]),
            )
            for k, label in ROLE_NAMES.items()
        ]
    )
    counts = []
    for phase, label in zip(STAGES, ("Shared", "Forks", "Selection", "Test"), strict=True):
        part = report["accounting"][phase]
        elapsed = sum(
            s["active_seconds"] for name, s in panels.items() if name.endswith("/" + phase)
        )
        counts.append(
            (
                label,
                pretty(part["assignments"]),
                pretty(part["distinct"]),
                pretty(part["commands"]),
                part["fault"],
                f"{elapsed / 3600:.2f}",
            )
        )
    groups = [report["accounting"][key] for key in STAGES]
    return {
        "BillingRows": usage,
        "WorkRows": table(counts),
        "Reserved": data["reserved"],
        "Received": data["replies"],
        "Input": pretty(units),
        "Output": pretty(generated),
        "InputMismatch": data["input_mismatches"],
        "Abridged": data["abridged"],
        "WithoutExtra": data["without_replay"],
        "TotalHours": f"{sum(x['active_seconds'] for x in panels.values()) / 3600:.2f}",
        "EditorSeconds": round(
            roles["extract"]["model_seconds"] + roles["review"]["model_seconds"]
        ),
        "APIMinutes": f"{data['model_seconds'] / 60:.1f}",
        "MinCost": f"{(0.003 * units + 0.60 * generated) / 1e6:.4f}",
        "MaxCost": f"{(0.15 * units + 0.60 * generated) / 1e6:.4f}",
        "TotalSteps": pretty(grouped(groups, "commands")),
        "TotalEpisodes": pretty(grouped(groups, "distinct")),
        "Assignments": pretty(grouped(groups, "assignments")),
        "TrainSteps": pretty(grouped(groups[:2], "commands")),
        "ToolInputMax": pretty(max(int(t["input_estimate"]) for t in calls)),
        "ToolOutputMax": pretty(max(int(t["output_tokens"] or 0) for t in calls)),
    }


def uptake(group):
    labels = [
        ("Calls with evidence", lambda x: x["offered"]),
        ("Declined the idea", lambda x: x["status"].get("declined", 0)),
        ("Rejected program", lambda x: x["status"].get("rejected", 0)),
        ("Cited pair", lambda x: x["tested"]),
        ("Recorded forecast", lambda x: x["forecasts"]["issued"]),
        ("Read $V$ in replay", lambda x: x["probe"]["read"]["yes"]),
        ("Reached $V=1$ test", lambda x: x["probe"]["condition"]["yes"]),
        ("Entered direct branch", lambda x: x["probe"]["entered"]["yes"]),
        ("Changed commands", lambda x: x["train"]["programs_changed"]),
        ("Net training win", lambda x: x["train"]["programs_helped"]),
        ("Net selection win", lambda x: x["validation"]["programs_helped"]),
    ]
    return table([(label, *(fn(group[a]) for a in plan.SPEC.arms)) for label, fn in labels])


def tied_rows(data):
    rows = []
    for task, label in TASKS.items():
        subset = [c for c in data["cases"] if c["task"] == task]
        if subset:
            for key, caption in (
                ("leader", "Leader"),
                ("farthest", "Distant"),
                ("uniform", "Uniform"),
            ):
                values = [
                    sum(c[key][metric] for c in subset)
                    for metric in (
                        "wins",
                        "lifts",
                        "faults",
                        "wins_gained",
                        "wins_lost",
                        "lifts_gained",
                        "lifts_lost",
                    )
                ]
                rows.append(
                    (
                        label,
                        caption,
                        len(subset),
                        16 * len(subset),
                        *(f"{v:.2f}" if key == "uniform" else str(v) for v in values),
                    )
                )
    return table(rows)


def closing_rows(rows):
    output = []
    for r, name, v in sorted({(x["repeat"], x["name"], x["v"]) for x in rows}):
        task = TASKS[name.split("-")[0]]
        line = [r, task, version(name), v]
        for stage, count in (("fork", plan.SPEC.train), ("validation", plan.SPEC.validation)):
            panel = [
                x
                for x in rows
                if (x["repeat"], x["name"], x["v"], x["stage"]) == (r, name, v, stage)
            ]
            ensure(sorted(int(q["index"]) for q in panel) == list(range(count)), "closing panel")
            dz = [int(x["delta_z_mm"]) for x in panel if x["delta_z_mm"]]
            equal = sum(x["same_through_close"] == "True" for x in panel)
            line.extend([len(dz), equal, sum(x < 0 for x in dz)])
            line.append(f"${median(dz):g}$" if dz else "---")
        output.append(line)
    return table(output)


def stability_rows(rows):
    stages = {"fork": "Train", "validation": "Selection", "test": "Test"}
    return table(
        [
            (
                stages[r["stage"]],
                r["index"],
                r["commands"],
                r["checks"].count("S"),
                *(
                    f"{float(r[key + '_' + t]):.3f}"
                    for key in ("base_insert_mm", "insert_cap_mm", "cap_error_mm")
                    for t in ("start", "end")
                ),
            )
            for r in rows
        ]
    )


def resources(data):
    clock = data["runtime"]
    cases = list(cache_case.rows(data["files"], data["trials"], clock))
    cpu = clock["summary"]

    def elapsed(x):
        return f"{x:.2f}" if x is not None else "---"

    rows = []
    for r in cases:
        rows.append(
            (
                f"F{r['turn']}.{r['version']}",
                r["losses"],
                r["wins"],
                r["index"] if r["index"] is not None else "---",
                r["steps"] if r["steps"] is not None else "---",
                *(r[k] if r[k] is not None else "---" for k in ("insert", "cap")),
                elapsed(r["wall"]),
                elapsed(r["cpu"]),
                r["cpu_matched"] if r["cpu_matched"] is not None else "---",
            )
        )
    return {
        "CacheRows": table(rows),
        "WorkLost": cpu["lost"]["n"],
        "WorkClean": cpu["completed"]["n"],
        "WorkExtra": cpu["lost"]["status"].get("one_more_reply", 0),
        "WorkRetained": cpu["completed"]["status"].get("finished", 0),
        "WorkCommands": pretty(grouped(clock["cases"], "steps")),
        "WorkMinutes": round(clock["timing"]["active_s"] / 60, 1),
    }


def values(data):
    r = data["summary"]
    paired = r["primary"]
    u = r["uptake"]["all"]
    arms = r["arms"]
    selections = data["selections"]["choices"]
    sets = data["tie_selection"]["cases"]
    rows = {
        "ResultRows": paired_rows(data["pairs"]),
        "SelectRows": selection_rows(selections, data["pairs"]),
        "MechanismRows": uptake(r["uptake"]),
        "TieRows": tied_rows(data["ties"]),
        "ClosingRows": closing_rows(data["closing"]),
        "StabilityRows": stability_rows(data["stability"]),
        "TotalSets": len(sets),
        "TieSlots": data["ties"]["opportunities"].get("tied", 0),
        "MedianDistance": round(median([x["pool"][0]["mm"] for x in sets]), 1) if sets else "n/a",
        "FactWins": arms["report"]["wins"],
        "HypWins": arms["lesson"]["wins"],
        "FactFaults": arms["report"]["faults"],
        "HypFaults": arms["lesson"]["faults"],
        "FactRate": f"{100 * arms['report']['wins'] / arms['report']['n']:.2f}",
        "HypRate": f"{100 * arms['lesson']['wins'] / arms['lesson']['n']:.2f}",
        "MainEffect": effect(paired["mean"]["mean_pp"]),
        "MainSD": f"{paired['mean']['sd_pp']:.2f}",
        "RepeatEffects": ", ".join(effect(x) for x in paired["mean"]["difference_pp"]),
        "PegEffect": effect(paired["peg"]["mean_pp"]),
        "AssemblyEffect": effect(paired["assembly"]["mean_pp"]),
        "Common": sum("-prefix-" in (x["version"] or "") for x in selections),
        "Same": r["same_policy_pairs"],
        "Versions": grouped(data["programs"], "versions"),
        "Admitted": r["search"].get("admitted", 0),
        "Duplicate": r["search"].get("duplicate", 0),
        "Invalid": r["search"].get("invalid", 0),
        "Incomplete": r["search"].get("incomplete", 0),
        "Missing": r["search"].get("missing", 0),
        "TrainingWins": grouped(data["programs"], "wins"),
        "ChosenPairs": u["tested"],
        "Issued": u["forecasts"]["issued"],
        "Fired": u["probe"]["condition"]["yes"],
        "Altered": u["train"]["programs_changed"],
        "Gains": grouped(data["pairs"], "gains"),
        "Losses": grouped(data["pairs"], "losses"),
        "SwitchRows": table(
            [
                (
                    label,
                    *(
                        u[k][field]
                        for field in (
                            "n",
                            "changed",
                            "length_only",
                            "same",
                            "unavailable",
                            "gains",
                            "losses",
                        )
                    ),
                )
                for k, label in (("train", "Train"), ("validation", "Select"))
            ]
        ),
        **expenses(r, data["calls"]),
        **verification(data),
        **resources(data),
    }
    return rows


def write(folder, data):
    shutil.copyfile(HERE / "lessons.tex", folder / "lessons.tex")
    (folder / "values.tex").write_text(commands(values(data)))
    figures_to(
        folder,
        {
            "pipeline": (figures.pipeline, ()),
            "training": (figures.candidates, (data["programs"],)),
            "learning": (figures.curves, (data["learning"],)),
            "steps": (figures.curves, (data["learning"], "training_steps")),
            "events": (figures.landmarks, (data["milestones"], data["pairs"])),
            "motion": (figures.movement, (data["movies"], data["diagnostics"])),
            "example": (figures.example, (data["movies"], films.OUT)),
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "lessons.pdf")
    parser.add_argument("--plots", type=Path, default=HERE / "plots")
    parser.add_argument("--style", type=Path)
    parser.add_argument("--only-cached", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        write(folder, load())
        typeset.compile_pdf(folder, args.style, args.only_cached, basename="lessons", epoch=EPOCH)
        jobs = [(folder / "lessons.pdf", args.out)] + [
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
