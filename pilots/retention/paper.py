"""Rebuild the report and figures from the registered decisions, tables and replay checks."""

import argparse
import shutil
import tempfile
from collections import Counter
from pathlib import Path
from statistics import median

from discovery.design import check
from experiments import records
from joint import paper as typeset
from rewind.paper import commands, figures_to, signed, table
from search import logs

from . import (
    analysis,
    export,
    exposure,
    figures,
    films,
    interruption,
    missing,
    plan,
    replay,
    retry,
    variation,
)
from . import check as independent

HERE = plan.HERE
PHASES = {"fork": "Search", "validation": "Selection", "test": "Test", "all": "Total"}
TASKS = {"peg": "Peg", "assembly": "Assembly"}
EPOCH = "1797984000"


def load():
    independent.replays()
    items = analysis.derive(export.OUT)
    for k, data in items.items():
        export.write(export.OUT, k, data, False)
    items.update({k: analysis.table(export.OUT, k) for k in ("calls", "trials", "descent")})
    events, counts = variation.build()
    export.write(export.OUT, "variants", events, False)
    export.write(export.OUT, "variation", counts, False)
    items.update(exposure.verify())
    items.update(
        choices=logs.read(plan.RECEIPTS / "choices.json")["choices"],
        variation=counts,
        movies=logs.read(films.OUT / "manifest.json"),
        physics=logs.read(replay.OUT / "physics.json"),
        policy=logs.read(replay.OUT / "policy.json"),
        interruption=logs.read(interruption.OUT / "summary.json"),
        missing=independent.table(missing.OUT / "counts.csv"),
        faults=independent.table(HERE / "faults/counts.csv"),
        retry=independent.table(retry.OUT / "counts.csv"),
        geometry=independent.table(replay.OUT / "geometry.csv"),
        visibility=independent.table(replay.OUT / "visibility.csv"),
    )
    for k, out in (("missing", missing.OUT), ("retry", retry.OUT), ("faults", HERE / "faults")):
        saved = logs.read(out / "sample.json")
        items[k + "_seconds"] = saved["timer"]["active_s"]
    # Keep the failed diagnostic attempt in the cost and verify that the repeat
    # used the same design, ordered trajectories and already locked choices.
    first = logs.read(missing.OUT / "attempt-01.json")
    corrected = logs.read(missing.OUT / "sample.json")
    check(
        all(first["inputs"][k] == corrected["inputs"][k] for k in ("scope", "selection", "jobs"))
        and first["inputs"]["observer"] != corrected["inputs"]["observer"]
        and len(first["observations"]) == len(corrected["observations"]) == 176
        and all(
            before["record"] == after["record"]
            and before["signal"]["status"] == "unavailable"
            and not before["signal"]["events"]
            for before, after in zip(first["observations"], corrected["observations"], strict=True)
        ),
        "same 176 records before and after the logging fix",
    )
    items["initial_camera_seconds"] = first["timer"]["active_s"]
    check(items["movies"]["pairs"] == films.schedule(), "paired video schedule")
    for item in items["movies"]["items"]:
        for suffix, key in ((".mp4", "sha256"), (".png", "still_sha256")):
            check(
                records.file_hash(films.OUT / (item["name"] + suffix)) == item[key],
                "verified camera file",
            )
    return items


def pretty(number):
    return f"{int(number):,}"


def effect(x):
    return signed(x) if x else "0.00"


def total(data, pool, task, metric):
    (row,) = (
        r
        for r in data["totals"]
        if (r["comparison"], r["group"], r["metric"]) == (pool, task, metric)
    )
    return row


def primary(data):
    rows = []
    for key, name in [("new", "New"), ("anchors", "Initial"), ("protected", "Protected")]:
        for task, label in TASKS.items():
            r = total(data, key, task, "success")
            rows.append(
                (
                    name if task == "peg" else "",
                    label,
                    *(r[k] for k in ("base", "candidate", "gains", "losses", "both")),
                )
            )
    return table(rows)


def searches(data):
    rows = []
    kinds = {"identical": "Same", "different_parent": "ID", "different_rounds": "Round"}
    prompts = {t["unit"]: kinds[t["requests"]] for t in data["winner_prompts"]}
    for r in sorted(data["pairs"], key=lambda row: (row["case"], row["repeat"])):
        if r["metric"] != "success" or r["comparison"] != "new":
            continue
        choices = data["choices"][r["unit"]]
        check(
            (r["before"], r["after"]) == tuple(choices["new"][a] for a in plan.ARMS), "fixed pair"
        )
        rows.append(
            (
                r["case"],
                TASKS[r["task"]],
                r["repeat"],
                r["before"],
                r["after"],
                r["losses"],
                r["gains"],
                r["both"],
                r["neither"],
                *(choices["protected"][arm] for arm in plan.ARMS),
                prompts[r["unit"]],
            )
        )
    check(len(rows) == 10, "all search results")
    return table(rows)


def retained(data):
    rows = []
    for task, label in TASKS.items():
        events = [("grasp", "Grasp"), ("lift", "Lift"), ("next", "Next stage")]
        if task == "assembly":
            events += [
                ("second_grasp", "Cap grasp"),
                ("second_lift", "Cap lift"),
                ("ordered", "Ordered cap lift"),
                ("placement_kept", "No loss after seating"),
            ]
        for m, name in events:
            for a in plan.ARMS:
                r = total(data, "adapt_" + a, task, m)
                rows.append(
                    (
                        label if a == "recent" and m == "grasp" else "",
                        name if a == "recent" else "",
                        a.title(),
                        *(r[k] for k in ("base", "both", "losses", "gains", "candidate")),
                    )
                )
    return table(rows)


def immediate(data):
    rows = []
    for kind, test in [("Different", 1), ("Same", 0), ("All", None)]:
        for keep in (False, True):
            subset = [
                t
                for t in data["immediate"]
                if t["stage"] == "validation"
                and (test is None or t["different"] == test)
                and (not keep or t["both_accepted"])
            ]
            scores = []
            for measure in ("success", "lift", "next"):
                group = [r for r in subset if r["metric"] == measure]
                check(group and all(r["n"] == 16 for r in group), "immediate panel")
                scores.extend(sum(r[key] for r in group) for key in ("base", "candidate"))
            rows.append(
                (
                    kind if not keep else "",
                    "Both admitted" if keep else "All slots",
                    len(group),
                    16 * len(group),
                    *scores,
                )
            )
    return table(rows)


def marker_table(data):
    rows = []
    for p in plan.PHASES:
        for task, label in TASKS.items():
            trials = [
                r
                for r in data["trials"]
                if r["task"] == task
                and r["stage"] == p
                and r["distinct"]
                and r["outcome"] != "interrupted"
            ]
            counts = Counter((r["H"], r["lift"]) for r in trials)
            rows.append(
                (
                    PHASES[p] if task == "peg" else "",
                    label,
                    pretty(len(trials)),
                    *(pretty(counts[t]) for t in ((1, 1), (1, 0), (0, 1), (0, 0))),
                )
            )
    return table(rows)


def costs(data):
    rows = []
    for phase, label in PHASES.items():
        r = data["summary"]["cost"][phase]
        number = r["active_s"] / 3600
        time = r"$\geq " + f"{int(number * 100) / 100:.2f}$" if r["partial"] else f"{number:.2f}"
        rows.append(
            (
                label,
                *(
                    pretty(r[k])
                    for k in ("assigned", "distinct", "commands", "faults", "interrupted")
                ),
                time,
            )
        )
    return table(rows)


def exposure_rows(data):
    groups = {(r["source"], r["task"], r["group"], r["method"]): r for r in data["exposure_groups"]}
    rows = []
    for mode, name in (
        ("original", "Sent"),
        ("paired", "Paired"),
        ("paired_h", "Paired with $H$"),
        ("family", "Family"),
    ):
        costs = [r for r in data["exposure_budget"] if r["method"] == mode]
        check(len(costs) == 20, "all requests after the first generation")

        def select(task="all", group="different_next", source="recommended", *, key=mode):
            return groups[source, task, group, key]

        def ratio(r):
            return f"{r['hand_paired']}/{r['pairs']}"

        result = select()
        rows.append(
            (
                name,
                pretty(2 * sum(r["tokens"] for r in costs)),
                sum(r["size"] for r in costs),
                ratio(select("peg")),
                ratio(select("assembly")),
                ratio(result),
                f"{result['covered_layouts']}/{result['layouts']}",
                ratio(select(group="different_lift")),
                ratio(select(source="variants")),
            )
        )
    return table(rows)


def tabulate(data):
    summary = data["summary"]
    values = {
        "primaryRows": primary(data),
        "unitRows": searches(data),
        "retainedRows": retained(data),
        "markerRows": marker_table(data),
        "immediateRows": immediate(data),
        "costRows": costs(data),
        "exposureRows": exposure_rows(data),
        "equalTasks": effect(summary["equal_task_pp"]),
        "omitLow": effect(summary["leave_one_case_range"][0]),
        "omitHigh": effect(summary["leave_one_case_range"][1]),
    }
    for arm in plan.ARMS:
        values["backup" + arm.title()] = sum(
            w["anchors"]["hold"] == w["protected"][arm] for w in data["choices"].values()
        )
    return values


def replay_finding(data):
    a, b = data["physics"], data["policy"]
    p, q = a["summary"], b["summary"]
    n = a["binding"]["count"]
    check(
        n
        == b["binding"]["count"]
        == data["summary"]["distinct"] - data["summary"]["cost"]["all"]["interrupted"]
        and p["states"] == a["binding"]["steps"] + n,
        "all available recordings",
    )

    def clock(t):
        return (
            "at least " if t["timing"].get("partial") else ""
        ) + f"{t['timing']['active_s'] / 3600:.2f}"

    matched = (
        f"The independent executions reproduced the original commands, states and outcome "
        f"in all {pretty(n)} episodes."
        if q["match"] == q["same_success"] == q["same_prefix_states"] == q["same_commands"] == n
        else (
            f"Fresh executions matched {pretty(q['match'])} records, {pretty(q['same_success'])} "
            f"binary decisions and {pretty(q['same_commands'])} command streams. "
            f"Length alone differed in {pretty(q['length_only'])} streams and commands differed "
            f"in a shared prefix in {pretty(q['command_change'])} streams."
        )
    )
    return (
        f"Playback checked {pretty(p['states'])} states across {pretty(n)} episodes. "
        f"{matched} Recorded times were {clock(a)} hours for action "
        f"playback and {clock(b)} hours for policy execution. Both costs are additional to the table. "
        f"The separate sensitivity, target and retry checks took "
        f"{data['interruption']['timing']['active_s']:.1f}, {data['missing_seconds']:.1f} "
        f"and {data['retry_seconds']:.1f} seconds, respectively. An earlier diagnostic attempt "
        f"took {data['initial_camera_seconds']:.1f} seconds. Python name mangling in our "
        "camera observer left all 176 readings unavailable. We archived that attempt, "
        "fixed the wrapper and repeated exactly the same jobs. "
        f"The separate post-test camera sample took {data['faults_seconds']:.1f} seconds. "
        "No replay changed a published decision."
    )


def headline(data):
    n = data["summary"]["primary"]
    d = effect(data["summary"]["primary_pp"])
    abstract = (
        f"The new Hold programs solve {pretty(n['hold'])} of 1,280 test scenes and the Recent "
        f"programs solve {pretty(n['recent'])}, a paired difference of $"
        + d
        + "$ percentage points."
    )
    text = (
        f"Across all ten searches we observe {n['gain']} gains and {n['loss']} losses, "
        f"giving $\\widehat{{\\Delta}}={d}$ percentage points."
    )
    extras = [r"Figure~\ref{fig:heldout} separates physical progress by search."]
    for task in TASKS:
        lift = total(data, "new", task, "lift")
        nxt = total(data, "new", task, "next")
        extras.append(
            f"For {task} the new Hold and Recent winners lift the first part on "
            f"{lift['candidate']} and {lift['base']} of {pretty(lift['n'])} scenes, respectively. "
            f"Their next-stage counts are {nxt['candidate']} and {nxt['base']}."
        )
    return {"abstractFinding": abstract, "primaryFinding": text, "heldoutFinding": " ".join(extras)}


def interruptions(data):
    info = data["interruption"]
    changed = info["changes"]
    check(info["combinations"] == 81, "all 81 outcome classes")
    selections = []
    for rule in ("new", "protected"):
        old, new = info["original"][rule], info["rerun"][rule]
        for a in plan.ARMS:
            if old[a] != new[a]:
                selections.append(f"{rule} {a.title()} from {old[a]} to {new[a]}")
    change = (
        ("would change " + ", ".join(selections))
        if selections
        else "would leave all four decisions unchanged"
    )
    return (
        "We considered all 81 combinations of success, ordinary failure and fault for the four "
        "missing outcomes. These combinations are possibilities with unknown probabilities. "
        f"The primary decisions for Recent and Hold would change in {changed['new_recent']} and "
        f"{changed['new_hold']} combinations, respectively. The protected decisions would change "
        f"in {changed['protected_recent']} and {changed['protected_hold']}. After freezing the full "
        f"test we executed the four programs separately on the saved starts. Using these outcomes "
        f"in a copy of the selection table {change}. This is a sensitivity check only."
    )


def physical(data):
    """Report simultaneous task conditions, separating the depth check from alignment."""
    rows = data["geometry"]
    table_rows = []
    for task, task_name in TASKS.items():
        for a in plan.ARMS:
            n = sum(
                t["task"] == task and t["arm"] == a and t["stage"] == "test" for t in data["trials"]
            )
            ts = [r for r in rows if r["arm"] == a and r["task"] == task]
            check(len(ts) == n > 0, "one trajectory per new winner per test scene")
            labels = (
                ("lateral", "deep", "only_depth", "only_y", "only_z")
                if task == "peg"
                else ("insert", "insert_xy_cap", "insert_cap_position", "only_cap_xy", "only_cap_z")
            )
            for scope in ("all", "after"):
                selected = ts if scope == "all" else [t for t in ts if t["checkpoint"]]
                table_rows.append(
                    (
                        task_name,
                        a.title(),
                        "All" if scope == "all" else "After",
                        pretty(len(selected)),
                        *(sum(bool(t[f"{scope}_{name}"]) for t in selected) for name in labels),
                        sum(bool(t[f"{scope}_success"]) for t in selected),
                    )
                )
    return table(table_rows)


def depth(data):
    descriptions = []
    for arm in plan.ARMS:
        sample = [
            float(r["after_depth_mm"])
            for r in data["geometry"]
            if r["task"] == "peg" and r["arm"] == arm and r["after_depth_mm"]
        ]
        descriptions.append(
            f"For {arm.title()}, the median shortfall across these {len(sample)} "
            rf"scenes was {median(sample):.1f}\,mm, with a minimum of {min(sample):.1f}\,mm."
        )
    return (
        "Consider each lifted peg trajectory for which both transverse conditions held "
        "at least once after lift while depth failed. On each such scene we take the "
        "smallest axial shortfall over those aligned frames. "
        + " ".join(descriptions)
        + " These conditional comparisons involve different sets of scenes. "
        "The distance measures a native check on the peg tip. Moving the arm by that "
        "distance could also change alignment or break contact."
    )


def variants(data):
    fork = data["variation"]["fork"]["all"]
    selection = data["variation"]["validation"]["all"]
    check(
        all(
            fork[k]["triples"] == v
            for k, v in (
                ("complete", 336),
                ("lift", 12),
                ("lift_and_H", 12),
                ("next", 33),
                ("next_and_H", 4),
                ("own", 3),
                ("lift_and_own", 0),
                ("next_and_own", 0),
            )
        )
        and [fork[k]["answers"] for k in ("motion", "H", "lift", "next", "own")]
        == [54, 11, 7, 20, 2],
        "training contrasts",
    )
    return (
        f"Of {selection['complete']['n']} candidate triples on selection, "
        f"{selection['complete']['triples']} were complete. On training, among the "
        f"{fork['paired']['triples']} triples with both recordings matched for all variants, "
        f"the original flag distinguished variants in {fork['paired_own']['triples']} triples. "
        f"The dedicated recording distinguished variants in {fork['dedicated']['triples']}."
    )


def count_events(data, key, **terms):
    subset = [r for r in data if all(r[k] == str(v) for k, v in terms.items())]
    check(bool(subset), "nonempty diagnostic panel")
    return sum(int(r[key]) for r in subset)


def signals(data):
    probes = data["visibility"]
    main = data["physics"]["summary"]
    same = [t for t in probes if int(t["paired"])]
    case = [t for t in probes if t["unit"] == plan.name(4, 1) and t["version"].startswith("H.")]
    check(
        len(probes) == 1008
        and len(case) == 18
        and len(same) == main["paired"]
        and sum(int(t["recovered"]) for t in same) == main["recovered"],
        "trace panel",
    )
    return {
        "signalFinding": (
            f"On a subsequent playback a dedicated channel recovered a valid flag in "
            f"{main['recovered']} of {pretty(main['paired'])} assignments with matched commands "
            f"on both observers. These readings were unavailable to the original search."
        ),
        "signalDetail": (
            f"Of 18 training episodes of this proposal, {count_events(case, 'paired')} allowed a "
            f"comparison, and {count_events(case, 'recovered')} yielded a previously missing flag. "
            f"Across all new programs the separate channel changed {main['changed']} previously "
            f"observable episode verdicts. A missing value cannot be distinguished from explicit "
            f"zero if the tag alone was emitted because the numeric fields are zero-padded."
        ),
    }


def repair(data):
    rows = data["missing"]

    def num(field, name, repeat):
        return count_events(rows, field, version=name, scenes="failed_C", repeat=repeat)

    n1, n2 = (num("n", "C.0", rep) for rep in (1, 2))
    brief = (
        f"On the {n1} training and selection scenes with a type error in C.0 in run 1, "
        f"E.0 returned to detection in {num('redetect', 'E.0', 1)} and recovered a target in "
        f"{num('recovered', 'E.0', 1)}. In run 2, E.0 spent the entire horizon in detection on "
        f"{num('waiting', 'E.0', 2)} of the {n2} affected scenes."
    )
    extra = (
        f"The observer matched {count_events(rows, 'matched', scenes='all')} of 176 records. "
        f"In runs 1 and 2, respectively, the last accepted step of C.0 left the program in alignment "
        f"without a target in {num('end_no_hole', 'C.0', 1)}/{n1} and {num('end_no_hole', 'C.0', 2)}/{n2} "
        f"failed cases. G.0 reached its insertion phase on {num('insert', 'G.0', 1)}/{n1} and "
        f"{num('insert', 'G.0', 2)}/{n2} of the same scenes. The versions differed in other respects "
        f"as well, so these changes do not isolate the effect of one guard."
    )
    observed = data["faults"]
    check(
        count_events(observed, "matched") == 75
        and count_events(observed, "type_error") == 25
        and all(
            tuple(
                count_events(observed, field, version=k, repeat=1)
                for field in ("n", "redetect", "recovered", "insert")
            )
            == (10, 10, 2, 1)
            and count_events(observed, "waiting", version=k, repeat=2) == 15
            for k in ("G.0", "H.0")
        ),
        "post-test camera observations",
    )
    extra += (
        " We also examined every case 2 test scene with a type error in the original Recent "
        "controller. This was an additional sample chosen after testing. All 75 passive observers "
        "reproduced the available commands. In run 1 each selected "
        "descendant returned to detection on all ten affected layouts, obtained a new target "
        "on two layouts and executed its insertion phase on one. On the 15 layouts in run 2 both "
        "policies waited for a valid detection for the full horizon. No error remained and "
        "neither policy reached the opening on any of the 25 scenes."
    )
    return {"cameraFinding": brief, "cameraDetail": extra}


def angles(data):
    rows = data["retry"]

    def n(key, version="F.0"):
        return count_events(rows, key, version=version)

    height = min(int(t["min_mm"]) for t in rows if t["version"] == "F.0" and t["min_mm"])
    same = (n("same_motion", "F.2"), n("same_states", "F.2"))
    again = (
        "never began a second descent" if not n("multiple") else f"repeated it on {n('multiple')}"
    )
    triggers = (
        "never entered recovery"
        if not n("triggers")
        else f"entered recovery on {n('triggers')} scenes"
    )
    return {
        "retryFinding": (
            f"The four-angle program entered descent on {n('descents')} of "
            f"{n('matched')} observable layouts and {again}. "
            f"The smallest measured decision height during descent was {height}"
            r"\,mm (Figure~\ref{fig:angle})."
        ),
        "retryDetail": (
            f"Commands matched in {sum(int(t['matched']) for t in rows)} of the 66 observations. "
            f"F.0 and F.2 had identical action sequences on {same[0]}/22 starts and identical "
            f"physics histories on {same[1]}/22. In F.0 the height was at or above 110\\,mm on "
            f"{pretty(n('above_steps'))} of {pretty(n('checked_steps'))} descent decisions. "
            f"The program {triggers}. It was still in descent at the end of "
            f"{n('end_in_descent')} episodes."
        ),
    }


def values(data):
    return {
        **tabulate(data),
        **headline(data),
        **signals(data),
        **repair(data),
        **angles(data),
        "replayFinding": replay_finding(data),
        "interruptFinding": interruptions(data),
        "geometryRows": physical(data),
        "depthFinding": depth(data),
        "variantFinding": variants(data),
    }


def write(folder, data):
    shutil.copyfile(HERE / "retention.tex", folder / "retention.tex")
    (folder / "values.tex").write_text(commands(values(data)))
    figures_to(
        folder,
        {
            "pipeline": (figures.pipeline, ()),
            "learning": (figures.learning, (data["learning"],)),
            "evidence": (figures.evidence, (data["descent"],)),
            "heldout": (figures.heldout, (data["pairs"],)),
            "differences": (figures.differences, (data["variation"],)),
            "angle": (figures.angle, (data["movies"], films.OUT)),
            "placement": (figures.placement, (data["trials"],)),
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "retention.pdf")
    parser.add_argument("--plots", type=Path, default=HERE / "plots")
    parser.add_argument("--style", type=Path)
    parser.add_argument("--only-cached", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        write(folder, load())
        typeset.compile_pdf(folder, args.style, args.only_cached, basename="retention", epoch=EPOCH)
        jobs = [(folder / "retention.pdf", args.out)] + [
            (s, args.plots / s.name) for s in sorted((folder / "plots").iterdir())
        ]
        if not args.check:
            check(not any(p.exists() or p.is_symlink() for _, p in jobs), "new report paths")
        for src, dst in jobs:
            if args.check:
                check(dst.read_bytes() == src.read_bytes(), "regenerated " + dst.name)
            else:
                dst.parent.mkdir(exist_ok=True, parents=True)
                with dst.open("xb") as file:
                    file.write(src.read_bytes())
    print("Verified" if args.check else "Built", args.out)


if __name__ == "__main__":
    main()
