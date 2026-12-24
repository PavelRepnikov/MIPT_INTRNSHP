"""Build the discovery report from released decisions, trial records and replay diagnostics."""

import argparse
import csv
import json
import lzma
import math
import shutil
import statistics
import tempfile
from pathlib import Path

from experiments import records
from joint import paper as typeset
from rewind.paper import commands, figures_to, table
from search import logs

from . import (
    check,
    estimates,
    feedback,
    figures,
    lineage,
    movies,
    progress,
    remeasure,
    results,
    runtime,
    settling,
    structure,
    telemetry,
    visibility,
)
from . import design as d

KEYS = {"peg": "Peg", "kits": "Kits", "assembly": "Assembly", "hang": "ToolHang"}
CHOICES = {
    "initial": "Two",
    "prefix": "Five",
    "local": "Local",
    "transfer": "Transfer",
    "local_v0": "Local primary",
    "transfer_v0": "Transfer primary",
}
STAGES = {"prefix": "Shared", "fork": "Fork", "validation": "Selection", "test": "Test"}


def measurement_audit(camera):
    observed = logs.read(visibility.OUT)
    for key, value in visibility.identity().items():
        d.check(observed[key] == value, "measurement audit source")
    all_cases = []
    for task in d.TASKS:
        cases = observed["cases"][task]
        for earlier, later in zip(camera["cases"][task], cases, strict=True):
            d.check(
                all(earlier[field] == later[field] for field in ("id", "index", "record", "steps")),
                "same camera sample for both audits",
            )
        d.check(visibility.summary(cases) == observed["by_task"][task], "per-task measurements")
        all_cases.extend(cases)
    d.check(visibility.summary(all_cases) == observed["summary"], "aggregate measurement counts")
    d.check(records.file_hash(visibility.RAW) == observed["sha256"], "signal packets")
    streams = json.loads(lzma.decompress(visibility.RAW.read_bytes()))
    counts = []
    for case, packet in zip(all_cases, streams, strict=True):
        d.check(case["record"] == packet["trial"], "same training record")
        if case["usable"]:
            d.check(case["counts"] == visibility.losses(packet["stream"]), "captured writes")
            counts.extend(item[2] for item in packet["stream"])
    d.check(max(counts) < 127, "counter did not saturate")
    full = [c["counts"] for c in all_cases if c["usable"] and not c["counts"]["clipped_steps"]]
    return {
        **observed,
        "peg_example": next(p["stream"] for p in streams if p["job"]["id"] == "peg-prefix-05.0"),
        "total": sum(counts),
        "superseded": sum(max(0, n - 1) for n in counts),
        "complete": len(full),
        "complete_lost": sum(bool(r["missing"]) for r in full),
    }


def followups(receipt):
    """Keep the later code and camera checks separate from the primary experiment."""

    def verified(report_path, csv_path):
        record = logs.read(report_path)
        d.check(
            record["test"] == receipt and record["table"] == records.file_hash(csv_path),
            "supplemental records",
        )
        return record, check.read_table(csv_path)

    _, comparisons = verified(structure.OUT, structure.TABLE)
    peers = [r for r in comparisons if r["comparison"] != "leader"]
    sizes = {
        rule: sum(r["rule"] == rule for r in peers) for rule in ("literal", "renamed", "numeric")
    }
    leaders = [r for r in comparisons if r["comparison"] == "leader" and r["rule"] == "literal"]
    d.check(
        len(set(sizes.values())) == 1
        and sum(sizes.values()) == len(peers)
        and all(r["assessed"] == "True" and r["match"] == "False" for r in peers)
        and all(r["match"] == "True" for r in leaders),
        "syntax controls",
    )
    frames, layouts = verified(estimates.OUT, estimates.TABLE)
    again, trials = verified(remeasure.OUT / "kits.json", remeasure.OUT / "cases.csv")
    d.check(again["estimates"] == records.file_hash(estimates.OUT), "same initial image audit")
    missing = {
        int(r["index"])
        for r in layouts
        if r["task"] == "kits" and r["phase"] == "test" and r["target"] == "False"
    }
    confirmed = []
    for i in sorted(missing):
        pair = [r for r in trials if int(r["index"]) == i]
        d.check(
            {r["arm"] for r in pair} == set(d.ARMS) and len(pair) == 2, "both selected kit programs"
        )
        if all(r["status"] == "matched" for r in pair):
            confirmed.append(pair)
    moved = [pair for pair in confirmed if all(r["transition"] == "True" for r in pair)]
    times = [int(r["first_target"]) for pair in moved for r in pair]
    wins = [r for pair in moved for r in pair if r["outcome"] == "success"]
    d.check(
        len(wins) == 1
        and wins[0]["version"] == "kits-prefix-04.0"
        and wins[0]["first_target"] == "3",
        "observed kit recovery",
    )
    return {
        "StructPairs": sizes["literal"],
        "StructReplies": len(leaders),
        "LeaderLines": f"{statistics.median(int(r['lines']) for r in leaders):g}",
        "ResetFrames": len(layouts),
        "CompleteFields": [frames["groups"][f"{key}/test"]["complete"] for key in KEYS],
        "MissingSlots": len(missing),
        "Rechecked": len(trials),
        "RecheckedSteps": f"{sum(int(r['commands']) for r in trials):,}",
        "VerifiedPairs": len(confirmed),
        "FoundPairs": len(moved),
        "FirstTargetRange": f"{min(times)}--{max(times)}",
        "AdditionalClips": len(again["clips"]),
    }


def replay_totals(receipt, fields):
    physical, report, rows = check.check_replays()
    d.check(physical["test"] == report["test"] == receipt, "post-test verification")
    coverage = check.by_task(physical, rows)

    def minutes(data):
        timing = data["timing"]
        d.check(not timing["running"] and timing["active_s"] > 0, "completed audit")
        if timing["partial"]:
            return r"$\geq$" + f"{math.floor(timing['active_s'] / 6) / 10:.1f}"
        return f"{timing['active_s'] / 60:.1f}"

    table_rows = []
    for (key, title), count in zip(KEYS.items(), fields, strict=True):
        saved = coverage[key]["recorded"]
        repeated = coverage[key]["standalone"]
        table_rows.append(
            (
                title,
                count,
                f"{saved['records']:,}",
                f"{saved['states']:,}",
                f"{repeated['matched']}/{repeated['records']}",
                f"{repeated['same_success']}/{repeated['records']}",
            )
        )
    a = report["all"]
    wins = report["wins"]
    d.check(wins["matched"] == wins["records"], "reproduction of successful programs")
    exits = [r for r in rows if r["task"] == "kits" and r["primary"] and int(r["index"]) == 96]
    d.check(
        len(exits) == 2
        and all(
            r["repeat_outcome"] == r["outcome"] == "policy_error"
            and int(r["first_action_difference"]) == int(r["repeat_steps"]) < int(r["steps"])
            and int(r["first_state_difference"]) == int(r["repeat_steps"]) + 1
            for r in exits
        ),
        "kit exit prefixes",
    )
    return {
        "CheckRows": table(table_rows),
        "PhysicsActions": f"{sum(r['actions'] for r in physical['groups'].values()):,}",
        "PhysicsMinutes": minutes(physical),
        "ProgramMinutes": minutes(report),
        "RepeatedPrimary": f"{report['primary']['records']:,}",
        "RepeatedSuccess": wins["records"],
        "RepeatedCount": f"{a['records']:,}",
        "RepeatedActions": f"{a['repeat_commands']:,}",
        "RepeatedExact": f"{a['matched']:,}",
        "RepeatedFlag": f"{a['same_success']:,}",
    }


def inputs():
    check.verify()
    journal = logs.read(results.DATA / "journal.json")
    receipts = {s: logs.read(p) for s, p in d.RECEIPTS.items()}
    camera = logs.read(d.HERE / "readings.json")
    reference = logs.read(d.HERE / "reference.json")
    d.check(camera["test"] == reference["test"] == journal["receipt"], "closed assessment")
    free = logs.read(settling.OUT)
    d.check(free["test"] == journal["receipt"], "D2 diagnostic after closure")
    jobs = [
        {k: v for k, v in row.items() if k not in ("before", "samples")} for row in free["episodes"]
    ]
    stability = settling.tabulate(jobs, free["episodes"])
    d.check(
        results.tabular(stability) == settling.CSV.read_bytes()
        and settling.summary(stability) == free["summary"],
        "D2 diagnostic table",
    )
    programs = results.programs(journal)
    history = results.learning(journal)
    scores, effects = results.summarize(journal["decisions"]["test"])
    with (results.DATA / "trials.csv").open(newline="", encoding="utf-8") as file:
        trials = list(csv.DictReader(file))
    costs = results.cost(receipts)
    d.check(
        sum(r["assigned"] + r["unavailable"] for r in costs) == len(trials)
        and sum(r["unavailable"] for r in costs) == sum(not t["version"] for t in trials),
        "all assignments accounted for",
    )
    for r in scores:
        events = [
            t
            for t in trials
            if (t["stage"], t["task"], t["assignment"]) == ("test", r["task"], r["arm"])
        ]
        d.check(
            len(events) == r["n"]
            and sum(t["outcome"] == "success" for t in events) == r["success"],
            "test counts",
        )
    data = {
        "programs": programs,
        "learning": history,
        "events": list(results.failures(trials)),
        "scores": scores,
        "effects": effects,
        "cost": costs,
        "reuse": lineage.reuse(journal),
        "variants": list(lineage.switches(journal)),
        "progress": progress.analyze(programs, trials),
        "signals": list(telemetry.coverage(journal, trials)),
        "feedback": feedback.deliveries(journal),
    }
    for name, rows in data.items():
        d.check(results.tabular(rows) == (results.DATA / (name + ".csv")).read_bytes(), name)

    def clips(folder, tasks=d.TASKS):
        separate = {}
        for key in tasks:
            for clip in logs.read(folder / f"{key}.json")["clips"]:
                separate[clip["record"]] = clip
        return list(separate.values())

    clocks = []
    for path in (runtime.OUT, runtime.SAMPLES):
        run = logs.read(path)
        d.check(run["test"] == journal["receipt"], "ToolHang clock measurements")
        d.check([r["id"] for r in run["cases"]] == runtime.PROGRAMS, "all sampled programs")
        schedule = []
        for row in run["cases"]:
            case = next(t for t in trials if t["record"] == row["record"])
            job = {
                "task": case["task"],
                "stage": case["stage"],
                "index": int(case["index"]),
                "id": case["version"],
                "steps": int(case["steps"]),
                "seed": int(case["seed"]),
                "outcome": case["outcome"],
            }
            d.check(job["index"] == 0 and job["stage"] == "prefix", "first training layout")
            schedule.append((None, None, job))
        runtime.verify(schedule, run["cases"], sample=path == runtime.SAMPLES)
        clocks.extend(run["cases"])

    more = followups(journal["receipt"])
    return {
        **data,
        "trials": trials,
        "camera": [r for group in camera["cases"].values() for r in group],
        "audit": measurement_audit(camera),
        "additional": more,
        "replay_totals": replay_totals(journal["receipt"], more["CompleteFields"]),
        "reference": reference,
        "stability": free["summary"],
        "clips": clips(movies.OUT),
        "revisions": clips(movies.OUT / "revisions"),
        "retries": clips(movies.OUT / "retries", ("kits",)),
        "timings": clocks,
        "peg_history": journal["decisions"]["prefix"]["peg"]["rows"],
        "rounded": sum(r["rounded"] for s in receipts.values() for r in s["tasks"].values()),
    }


def total(rows, field):
    return sum(r[field] or 0 for r in rows)


def compact(name):
    if not name:
        return "--"
    _, arm, n = name.split("-")
    return {"prefix": "C", "local": "L", "transfer": "T"}[arm] + n


def change(value):
    return "0.00" if not value else f"{value:+.3f}"


def interval(r, precision=2):
    return f"$[{r['low']:.{precision}f}, {r['high']:.{precision}f}]$"


def comparisons(scores, effects):
    hits = {(r["task"], r["arm"]): r["success"] for r in scores}
    main, secondary = [], []
    for r in effects:
        k, a, b = r["task"], r["a"], r["b"]
        measures = (r["gains"], r["losses"], "$" + change(r["difference_pp"]) + "$", interval(r))
        if (a, b) == ("transfer", "local"):
            nums = [
                hits[k, arm] if k in KEYS else sum(hits[t, arm] for t in KEYS) for arm in d.ARMS
            ]
            main.append((KEYS.get(k, "All"), *nums, *measures))
        elif k == "mean":
            secondary.append((CHOICES[a] + " vs. " + CHOICES[b], *measures))
    ids = []
    for k, label in KEYS.items():
        for r in scores:
            if k != r["task"]:
                continue
            ids.append(
                (
                    label if r["arm"] == "initial" else "",
                    CHOICES[r["arm"]],
                    compact(r["selected"]),
                    r["success"],
                    r["fault"] if r["selected"] else "--",
                    f"{r['pct']:.2f}",
                    interval(r, 2) if r["selected"] else "--",
                )
            )
    return {"ResultRows": table(main), "ContrastRows": table(secondary), "ProgramRows": table(ids)}


def billing(costs, programs):
    rows = []
    for stage, name in STAGES.items():
        matches = [r for r in costs if r["stage"] == stage]
        rows.append(
            (
                name,
                *(f"{total(matches, m):,}" for m in ("assigned", "distinct", "faults", "commands")),
                f"{total(matches, 'active_seconds') / 60:.1f}",
            )
        )
    usage = []
    for arm, name in (("prefix", "Shared"), ("local", "Local"), ("transfer", "Transfer")):
        items = [r for r in programs if r["arm"] == arm]
        usage.append(
            (
                name,
                len(items),
                sum(r["versions"] > 0 for r in items),
                total(items, "versions"),
                f"{total(items, 'input_tokens'):,}",
                f"{total(items, 'output_tokens'):,}",
            )
        )
    return {
        "BudgetRows": table(rows),
        "TokenRows": table(usage),
        "Requests": total(costs, "requests"),
        "Replies": total(costs, "replies"),
        "Missing": total(costs, "requests") - total(costs, "replies"),
        "InTokens": f"{total(costs, 'input_tokens'):,}",
        "OutTokens": f"{total(costs, 'output_tokens'):,}",
        "ModelMinutes": f"{total(costs, 'model_seconds') / 60:.1f}",
        "TrainingCount": f"{sum(r['assigned'] for r in costs if r['stage'] in ('prefix', 'fork')):,}",
        "AllAssignments": f"{total(costs, 'assigned'):,}",
        "Empty": total(costs, "unavailable"),
        "AllRuns": f"{total(costs, 'distinct') - total(costs, 'interrupted'):,}",
        "Interrupted": total(costs, "interrupted"),
        "Faults": total(costs, "faults"),
        "AllCommands": f"{total(costs, 'commands'):,}",
        "AllMinutes": f"{total(costs, 'active_seconds') / 60:.1f}",
        "ProbeRuns": total(costs, "probes"),
        "LostProbes": total(costs, "lost_probes"),
        "ProbeMinutes": f"{total(costs, 'probe_seconds') / 60:.1f}",
        "WorkerMinutes": f"{total(costs, 'episode_seconds') / 60:.1f}",
        "PartialTimers": sum(bool(r["partial"]) for r in costs),
    }


def progress_rows(comparisons):
    rows = []
    for k, label in [*KEYS.items(), ("all", "All")]:
        cases = [r for r in comparisons if k == "all" or r["task"] == k]
        fig = progress.summary(cases, "lifted")
        rows.append(
            (
                label,
                *(
                    fig[key]
                    for key in ("total", "focus", "more", "more_same", "fewer", "fewer_same")
                ),
            )
        )
    return table(rows)


def numbers(data):
    programs = data["programs"]
    accepted = [r for r in programs if r["versions"]]
    codes = data["reuse"]
    shared = [r for r in codes if r["arm"] == "transfer"]
    switched = [r for r in data["variants"] if r["chosen"] != 0]
    camera = data["camera"]
    valid = [r for r in camera if r["status"] == "matched" and r["steps"]]
    readings = [r for r in valid if r["calls"]]
    audit = data["audit"]["summary"]
    sent = feedback.summary(data["feedback"])
    wins = feedback.summary([row for row in data["feedback"] if row["outcome"] == "success"])
    primary = next(
        r for r in data["effects"] if (r["a"], r["b"], r["task"]) == ("transfer", "local", "mean")
    )
    more = progress.summary(data["progress"], "lifted")
    signals = [r for r in data["signals"] if r["literal_lines"] and r["matched"]]
    measured = {(r["id"], r["tag"]): r for r in signals}
    checks = [
        r
        for r in data["trials"]
        if r["stage"] in ("prefix", "fork")
        and r["task"] == "hang"
        and r["version"].split(".")[0] in ("hang-prefix-03", "hang-prefix-04")
    ]
    exited = [r for r in checks if r["worker_error"] == "CandidateExited"]
    finished = [r for r in checks if int(r["steps"]) == 1000]
    d.check(len(exited) == 24 and len(finished) == 12, "ToolHang common illustration")

    def span(rows):
        times = [float(r["policy_seconds"]) for r in rows]
        return f"{min(times):.1f}--{max(times):.1f}"

    return {
        **comparisons(data["scores"], data["effects"]),
        **{k: v for k, v in data["additional"].items() if k != "CompleteFields"},
        **data["replay_totals"],
        **billing(data["cost"], programs),
        "MainEffect": f"{primary['difference_pp']:+.3f}",
        "MainCI": interval(primary),
        "MainGains": primary["gains"],
        "MainLosses": primary["losses"],
        "LocalHits": sum(r["success"] for r in data["scores"] if r["arm"] == "local"),
        "TransferHits": sum(r["success"] for r in data["scores"] if r["arm"] == "transfer"),
        "Accepted": len(accepted),
        "Rejected": len(programs) - len(accepted),
        "Versions": total(programs, "versions"),
        "Alternatives": len(data["variants"]),
        "Paired": total(programs, "alternative_pairs"),
        "Different": total(programs, "different_commands_or_length"),
        "ChangedStructure": sum(r["syntax"] == "other syntax" for r in programs),
        "NumbersOnly": sum(r["syntax"] == "numeric" for r in programs),
        "TrainingGains": total(programs, "gains"),
        "TrainingLosses": total(programs, "losses"),
        "TrainingRetained": total(programs, "retained"),
        "TrainingWins": total(programs, "wins"),
        "Shortened": sum(r["abridged"] for r in programs),
        "Rounded": data["rounded"],
        "WithProbes": sum(r["uses_probe"] for r in accepted),
        "FullExample": sum(r["example_shown"] for r in shared),
        "SentOutcome": sent["outcome"],
        "SentDetails": sent["details"],
        "SentWins": wins["details"],
        "SentPeers": sent["peer"],
        "SentPeerDetails": sent["peer_details"],
        "SentPeerRepeats": wins["peer_details_appearances"],
        "Cited": sum(bool(r["attributed_and_shown"]) for r in shared),
        "CitedFull": sum(r["attributed_full_example"] for r in shared),
        "TransferCopy": sum(bool(r["lines"]) for r in shared),
        "LocalCopy": sum(bool(r["lines"]) for r in codes if r["arm"] == "local"),
        "Switched": len(switched),
        "SwitchGains": total(switched, "gains"),
        "SwitchLosses": total(switched, "losses"),
        "ReferenceWins": data["reference"]["wins"],
        "ReferenceMin": f"{data['reference']['timing']['active_s'] / 60:.1f}",
        "AssemblyChecks": data["stability"]["replays"],
        "AssemblyAfter": data["stability"]["after_1s"],
        "AssemblyContinuous": data["stability"]["every_sample"],
        "AssemblyCommands": f"{data['stability']['commands']:,}",
        "AssemblySteps": f"{data['stability']['additional_physics_steps']:,}",
        "CameraCases": len(camera),
        "CameraValid": len(valid),
        "CameraUse": len(readings),
        "CameraRepeat": sum(len({c[0] for c in r["calls"]}) > 1 for r in readings),
        "CameraSuccess": sum(len({t for t, _, ok in r["calls"] if ok}) > 1 for r in readings),
        "SignalUsable": audit["usable"],
        "SignalExcluded": audit["empty"] + audit["unverified"],
        "SignalDouble": audit["multiple"],
        "SignalLost": audit["lost_tag"],
        "SignalTags": audit["tag_pairs"],
        "SignalMissing": audit["missing_pairs"],
        "SignalWrites": f"{audit['writes']:,}",
        "SignalReplaced": f"{audit['replaced']:,}",
        "SignalCapped": audit["clipped"],
        "SignalTotal": f"{data['audit']['total']:,}",
        "SignalSuperseded": f"{data['audit']['superseded']:,}",
        "SignalComplete": data["audit"]["complete"],
        "SignalCompleteLoss": data["audit"]["complete_lost"],
        "SignalCamera": audit["camera_compared"],
        "SignalMinutes": f"{audit['worker_s'] / 60:.1f}",
        "FilmCases": len(data["clips"]),
        "FilmActions": f"{total(data['clips'], 'commands'):,}",
        "RevisionCases": len(data["revisions"]),
        "RevisionActions": f"{total(data['revisions'], 'commands'):,}",
        "RetryCases": len(data["retries"]),
        "RetryActions": f"{total(data['retries'], 'commands'):,}",
        "ClockActions": f"{total(data['timings'], 'steps'):,}",
        "CameraActions": f"{total(camera, 'steps'):,}",
        "HangExitSpan": span(exited),
        "HangRunSpan": span(finished),
        "LiteralTags": len(signals),
        "UnusedTags": sum(r["kept_steps"] == 0 for r in signals),
        "TagOne": measured["peg-prefix-05", 1]["kept_steps"],
        "TagTwo": measured["peg-prefix-05", 2]["kept_steps"],
        "TagTwoSamples": measured["peg-prefix-05", 2]["sampled_steps"],
        "HiddenRows": progress_rows(data["progress"]),
        "HiddenPairs": more["total"],
        "TiedPairs": more["focus"],
        "MoreLift": more["more"],
        "LessLift": more["fewer"],
        "MoreAgain": more["more_same"],
        "LessAgain": more["fewer_same"],
    }


def write(folder, data):
    shutil.copyfile(d.HERE / "discovery.tex", folder / "discovery.tex")
    (folder / "values.tex").write_text(commands(numbers(data)))
    figures_to(
        folder,
        {
            "pipeline": (figures.pipeline, ()),
            "training": (figures.trials, (data["programs"],)),
            "curves": (figures.curves, (data["learning"],)),
            "events": (figures.events, (data["events"], data["scores"])),
            "lift": (figures.lift, (data["revisions"], data["peg_history"])),
            "assembly": (figures.assembly, (data["revisions"],)),
            "measurements": (
                figures.measurements,
                (data["audit"]["peg_example"], data["peg_history"], data["feedback"]),
            ),
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=d.HERE / "discovery.pdf")
    parser.add_argument("--plots", type=Path, default=d.HERE / "plots")
    parser.add_argument("--style", type=Path)
    parser.add_argument("--only-cached", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        write(folder, inputs())
        typeset.compile_pdf(
            folder, args.style, args.only_cached, basename="discovery", epoch="1797811200"
        )
        jobs = [(folder / "discovery.pdf", args.out)] + [
            (s, args.plots / s.name) for s in sorted((folder / "plots").iterdir())
        ]
        if not args.check:
            d.check(not any(p.exists() or p.is_symlink() for _, p in jobs), "new output paths")
        for src, dst in jobs:
            if args.check:
                d.check(src.read_bytes() == dst.read_bytes(), "regenerated " + dst.name)
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                with dst.open("xb") as file:
                    file.write(src.read_bytes())
    print("Verified" if args.check else "Built", args.out)


if __name__ == "__main__":
    main()
