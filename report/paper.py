"""Build the ICML-style study report from published data, offline with --style."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from statistics import mean

from search import logs
from study import design

from . import (
    bottlenecks,
    branch_eval,
    branch_plan,
    build,
    check_cues,
    check_main,
    check_race,
    diagnostics,
    main_figures,
    main_videos,
    peg_figure,
    portability_eval,
    race_eval,
    rank_eval,
    rank_plan,
    refit_cases,
    refit_view,
    release,
    route_eval,
    route_plan,
    target_check,
    uptake_eval,
)

HERE = Path(__file__).resolve().parent
LABELS = dict(zip(design.METHODS, "ABCDE", strict=True))
TITLES = {"ManiSkill": "Mean", **dict(zip(design.TASKS, ("Peg", "Kits", "ToolHang"), strict=True))}


def _n(x):
    return f"{x:,}"


def _rate(value):
    return f"{100 * value:.2f}"


def _pp(x):
    return f"{x:+.2f}" if abs(x) > 1e-8 else "0.00"


def _math(s):
    return r"\(" + s + r"\)"


def _limits(pair):
    return _math(f"[{pair[0]:.2f}, {pair[1]:.2f}]".replace("-0.00", "0.00"))


def _name(a, b):
    return LABELS[a] + r"\(-\)" + LABELS[b]


def _frac(a, b):
    return f"{a}/{b}" if b else "---"


def _cell(v):
    return _math(_pp(v["effect_pp"])) + " & " + _limits(v["paired_95_pp"])


def _macro(name, body):
    return r"\newcommand{" + "\\" + name + "}{" + body + "}\n"


def _table(name, rows):
    return build._command(name, [[str(v) for v in row] for row in rows])


def _average(summary, method, key):
    return mean(summary["methods"][t][method][key] for t in design.PRIMARY)


def _costs(info, extra):
    u = info["usage"]
    discarded = [e for e in extra["incomplete_batches"] if e["status"] == "discarded"]
    status = u["statuses"]
    runtime = extra["runtime_differences"]
    values = {
        "studyCalls": _n(u["live_requests"]),
        "unavailablePrograms": _n(
            sum(info["methods"][t][m]["no_program"] for t in design.TASKS for m in design.METHODS)
        ),
        "oversizeSlots": _n(u["oversize_slots"]),
        "requestBytes": _n(u["live_request_bytes"]),
        "studyInput": _n(u["live_input"]),
        "studyOutput": _n(u["live_output"]),
        "totalHours": f"{u['active_s'] / 3600:.2f}",
        "callHours": f"{u['live_seconds'] / 3600:.2f}",
        "knownEpisodes": _n(u["episodes"]),
        "knownActions": _n(u["actions"]),
        "knownStates": _n(u["state_hashes"]),
        "sharedSlots": _n(u["shared_slots"]),
        "unknownLive": _n(u["unknown_live"]),
        "unknownSlots": _n(u["unknown_attributed"]),
        "unattempted": _n(u["unattempted"]),
        "lostEpisodes": _n(u["lost_attempts"]),
        "ikCalls": _n(u["ik_calls"]),
        "geoSeconds": f"{u['geometry_s']:,.1f}",
        "attributedInput": _n(u["attributed_input"]),
        "attributedOutput": _n(u["attributed_output"]),
        "runtimePairs": _n(len(runtime)),
        "runtimeChanged": _n(sum(p["native_changed"] for p in runtime)),
        "runtimePrograms": _n(len({p["policy"] for p in runtime})),
        "discarded": _n(len(discarded)),
        "discardedActions": _n(sum(p["actions"] for p in discarded)),
        "minDollars": f"{(0.003 * u['live_input'] + 0.60 * u['live_output']) / 1e6:.2f}",
        "maxDollars": f"{(0.30 * u['live_input'] + 1.20 * u['live_output']) / 1e6:.2f}",
    }
    for k in ("invalid", "interrupted", "duplicate", "failed", "evaluated"):
        values[k + "Proposals"] = _n(status.get(k, 0))
    by_stage = []
    total = Counter()
    for stage, actual in info["stages"].items():
        tally = Counter()
        for arms in extra["usage_by_stage"].values():
            for rows in arms.values():
                tally.update(rows[stage])
        total.update(tally)
        by_stage.append(
            (
                stage.title(),
                *(
                    _n(tally[k])
                    for k in (
                        "assigned",
                        "recorded",
                        "actions",
                        "runtime_faults",
                        "censored",
                        "rounded_resets",
                    )
                ),
                f"{actual['timing']['active_s'] / 3600:.2f}",
            )
        )
    values["allFaults"] = _n(total["runtime_faults"])
    values["roundedChannels"] = _n(total["rounded_channels"])
    values["cpuExits"] = _n(total["worker_exit"])
    return "".join(_macro(k, v) for k, v in values.items()) + _table("stageRows", by_stage)


def _outcomes(info, extra):
    table = []
    progress = []
    tool = []
    lineage = []
    redirect = []
    contrast = []
    opportunities = []
    for arm in design.METHODS:
        wins = []
        for task in design.TASKS:
            result = info["methods"][task][arm]
            s = extra["methods"][task][arm]
            counts = result["counts"]
            usage = extra["usage_by_stage"][task][arm]["test"]
            wins.append(f"{_n(s['test_wins'])} ({_rate(result['test_rate'])})")
            short = TITLES[task]
            if task == design.TASKS[2]:
                stages = result["progress"]
                joint = stages["completion_given_assembly"]
                tool.append(
                    (
                        LABELS[arm],
                        stages["assigned"],
                        *(
                            stages["events"].get(key, 0)
                            for key in (
                                "assembled",
                                "lost_assembly",
                                "tool_grasped",
                                "tool_lifted",
                                "hanging",
                            )
                        ),
                        s["test_wins"],
                        _frac(joint["numerator"], joint["denominator"]),
                    )
                )
            op = s["opportunities"]
            if arm != "fresh":
                moves = s["mutation_counts"]["redirected"]
                redirect.append(
                    (
                        short,
                        LABELS[arm],
                        counts["mutations"],
                        counts["eligible"],
                        result["distinct_eligible_parents"],
                        counts["flags"],
                        _frac(counts["redirects"], counts["eligible"]),
                        result["n"] - result["zero_redirect_searches"],
                        moves["eventually_evaluated"],
                        moves["retained"],
                        moves["in_lineage"],
                    )
                )
            if arm in ("phase", "clearance", "fresh"):
                opportunities.append(
                    (
                        short,
                        LABELS[arm],
                        op["evaluated"],
                        op["ever_arrived"],
                        op["earlier_veto"],
                        op["eligible"],
                        op["eligible_last"],
                        op["eligible_used"],
                        op["flagged"],
                        op["flagged_used"],
                    )
                )
            signs = s["winner_comparisons"]
            lineage.append(
                (
                    short,
                    LABELS[arm],
                    s["positive_searches"],
                    s["positive_layouts"],
                    s["selected_origins"].get("founder", 0),
                    s["has_mutation"],
                    s["has_repair"],
                    signs.get("same_program", 0),
                    signs.get("zero_tie", 0),
                    signs.get("positive_tie", 0),
                    s["wins_with_mutation"],
                    s["test_wins"],
                )
            )
            stages = diagnostics.MILESTONES[task]
            target = stages[4] if task == design.PRIMARY[1] else stages[3]
            progress.append(
                [
                    short,
                    LABELS[arm],
                    _n(usage["assigned"]),
                    *(
                        _n(usage.get(v, 0))
                        for v in (*stages[:3], target, "runtime_faults", "success")
                    ),
                ]
            )
        name = main_figures.STYLE[arm][0]
        table.append(
            (
                name,
                *wins,
                _rate(_average(info, arm, "test_rate")),
                _rate(_average(info, arm, "mean_auc")),
            )
        )
    key = info["contrasts"]["ManiSkill"]
    for a, b in check_main.COMPARISONS:
        item = key[f"{a}_minus_{b}"]
        contrast.append((_name(a, b), _cell(item["test"]), _cell(item["auc"])))
    return "".join(
        _table(k, rows)
        for k, rows in [
            ("resultRows", table),
            ("contrastRows", contrast),
            ("progressRows", progress),
            ("lineageRows", lineage),
            ("toolRows", tool),
            ("redirectRows", redirect),
            ("opportunityRows", opportunities),
        ]
    )


def _uncertainty(info):
    text = ""
    for metric, table in (("test", "testEffects"), ("auc", "areaEffects")):
        rows = []
        for title, short in TITLES.items():
            for a, b in check_main.COMPARISONS:
                d = info["contrasts"][title][f"{a}_minus_{b}"][metric]
                omit = d["leave_one_out_pp"]
                rows.append(
                    [
                        short,
                        _name(a, b),
                        f"{d['wins']}/{d['ties']}/{d['losses']}",
                        _math(_pp(d["effect_pp"])),
                        *(
                            _limits(d[k + "_95_pp"])
                            for k in ("paired", "bootstrap", "crossed", "hoeffding")
                        ),
                        _limits([min(omit), max(omit)]) if omit else "---",
                    ]
                )
        text += _table(table, rows)
    return text


def _detail(info, extra, proposals, curves):
    timings = []
    attr = []
    phases = []
    for task in design.TASKS:
        for method in design.METHODS:
            short, arm = TITLES[task], LABELS[method]
            actions = extra["usage_by_stage"][task][method]
            time = actions["search"]
            phases.append(
                (
                    short,
                    arm,
                    *(
                        _n(time.get("first_" + k, 0))
                        for k in ("perceive", "grasp", "transport", "place", "uncertain")
                    ),
                    time.get("runtime_faults", 0),
                    time.get("lifted_label_early", 0),
                    time.get("target_label_early", 0),
                    time.get("place_called_no_lift", 0),
                )
            )
            p = [r for r in proposals if r["task"] == task and r["method"] == method]
            x = [r for r in curves if r["task"] == task and r["method"] == method]
            c = info["methods"][task][method]["counts"]
            status = Counter(r["status"] for r in p)
            checkpoints = sorted({int(r["checkpoint"]) for r in x})
            groups = [[r for r in x if int(r["checkpoint"]) == k] for k in checkpoints]
            attr.append(
                [
                    short,
                    arm,
                    *(
                        _rate(mean(float(r[k]) for r in items))
                        for items in groups
                        for k in ("search_rate", "validation_rate", "best")
                    ),
                    c["recovered"],
                    c["lost"],
                ]
            )
            timings.append(
                (
                    short,
                    arm,
                    status["invalid"],
                    status["duplicate"],
                    status["failed"],
                    status["interrupted"],
                    sum(r["origin"] == "live" for r in p),
                    _n(time.get("recorded", 0)),
                    _n(c["input_tokens"]),
                    _n(c["output_tokens"]),
                    _n(c["ik_calls"]),
                    f"{c['geometry_s']:.1f}",
                )
            )
    return (
        _table("methodCostRows", timings) + _table("curveRows", attr) + _table("phaseRows", phases)
    )


def _coverage(reg, diag):
    _, summary = bottlenecks.summarize(reg, diag)
    rows = []
    for task in design.TASKS:
        for arm in ("phase", "clearance", "fresh"):
            o = summary[task]["methods"][arm]
            rows.append(
                (
                    TITLES[task],
                    LABELS[arm],
                    *(
                        o[k]
                        for k in (
                            "jobs",
                            "lift_at_least_2",
                            "arrival_at_least_2",
                            "target_at_least_2",
                            "positive_founders",
                            "native_at_least_1",
                            "chosen_validation_positive",
                            "test_positive",
                        )
                    ),
                )
            )
    return _table("coverageRows", rows)


def _extra(followup, videos):
    if not followup:
        return "".join(
            _macro(k, r"--- \\" if k.endswith("Rows") else "---")
            for k in (
                "checkRows",
                "clipRows",
                "devPolicies",
                "devSeconds",
                "devEpisodes",
                "videoCount",
                "videoMatches",
            )
        )
    order = ("ManiSkill", *design.TASKS)
    rows = []
    for key in order:
        v = followup["contrasts"][key]
        rows.append(
            (
                TITLES[key],
                _frac(v["different"], v["n_jobs"]),
                _cell(v["native"]),
                *(_math(_pp(v[m]["effect_pp"])) for m in ("lift", "milestone", "fault")),
            )
        )
    clips = []
    for task in design.TASKS:
        for method in main_videos.METHODS:
            cells = []
            for kind in ("success", "failure"):
                item = videos[main_videos._id(task, method, kind)]
                if not item:
                    cells.extend(("---",) * 3)
                else:
                    cells.extend(
                        (
                            item["job"].split("/")[1] + "/" + str(item["slot"]),
                            item["scene"],
                            item["actions"],
                        )
                    )
            clips.append((TITLES[task], LABELS[method], *cells))
    u = followup["usage"]
    return (
        _table("checkRows", rows)
        + _table("clipRows", clips)
        + _macro("devPolicies", str(u["policies"]))
        + _macro("devEpisodes", _n(u["episodes"]))
        + _macro("devSeconds", f"{u['timing']['active_s']:,.1f}")
        + _macro(
            "videoMatches", str(sum(1 for c in videos.values() if c and c["exact_policy_replay"]))
        )
        + _macro("videoCount", str(sum(bool(c) for c in videos.values())))
    )


def _sensitivity(root, info):
    if info["study"] != design.ID:
        return _macro("dispatchRows", r"--- \\") + _macro("interruptionRows", r"--- \\")
    counts = check_main.rows(root / "dispatch" / "summary.csv")
    events = check_main.rows(root / "interruptions" / "jobs.csv")
    dispatch = []
    for stage, status in (
        ("search", "direct_search"),
        ("validation", "lost_validation"),
        ("test", "lost_test"),
    ):
        buckets = [v for v in counts if v["stage"] == stage and v["task"] == design.PRIMARY[1]]
        stop = sum(int(v["missing_scenes"]) for v in buckets)
        check_main.require(
            stop == info["stages"][stage]["counts"]["lost_attempts"]
            and [v["window"] for v in buckets] == ["1-5", "6+"],
            "interruption coverage",
        )
        dispatch.append(
            [
                stage.title(),
                *(_frac(int(v["partial_batches"]), int(v["batches"])) for v in buckets),
                stop,
                sum(v[status] not in ("0", "False") for v in events),
            ]
        )
    references = {
        (v["contrast"], v["metric"]): v
        for v in check_main.rows(root / "interruptions" / "contrasts.csv")
        if v["task"] == "ManiSkill"
    }
    sensitivity = []
    for a, b in check_main.COMPARISONS[:2]:
        key = f"{a}_minus_{b}"
        for metric in ("test", "auc"):
            row = references[key, metric]
            observed = info["contrasts"]["ManiSkill"][key][metric]["effect_pp"]
            check_main.close(float(row["observed_pp"]), observed, "observed interruption effect")
            sensitivity.append(
                [
                    "Test" if metric == "test" else "Area",
                    _name(a, b),
                    _math(_pp(observed)),
                    *(
                        _limits([float(row[f"{kind}_{v}_pp"]) for v in ("low", "high")])
                        for kind in ("test_only", "panels", "direct_search", "matched_group")
                    ),
                ]
            )
    return _table("dispatchRows", dispatch) + _table("interruptionRows", sensitivity)


def _reproduction(root, info):
    if info["study"] != design.ID:
        return "".join(_macro(name, r"--- \\") for name in ("repeatRows", "serialRows", "gripRows"))
    overlap = json.loads((root / "overlap" / "summary.json").read_text())
    serial = check_main.rows(root / "serial" / "summary.csv")
    grips = json.loads((root / "mechanics" / "summary.json").read_text())["conditions"]
    overlap_rows = []
    serial_rows = []
    grip_rows = []
    for stage, summary in overlap.items():
        modes = summary["classification"]
        check_main.require(
            sum(modes.values()) == summary["repeated_groups"]
            and summary["episodes"] == info["stages"][stage]["counts"]["episodes"],
            "repeated groups",
        )
        overlap_rows.append(
            (
                stage.title(),
                *(
                    _n(v)
                    for v in (
                        summary["episodes"],
                        summary["repeated_executions"],
                        summary["repeated_groups"],
                        modes.get("exact", 0),
                        modes.get("runtime", 0),
                        modes.get("unexplained", 0),
                        summary["mixed_native_groups"],
                    )
                ),
            )
        )
    for task in design.TASKS:
        cases = [r for r in serial if r["task"] == task]
        check_main.require(
            len(cases) == sum(m["n"] for m in info["methods"][task].values()), "sample size"
        )
        counts = Counter(r["classification"] for r in cases)
        serial_rows.append(
            (
                TITLES[task],
                len(cases),
                counts["absent"],
                counts["exact"],
                counts["runtime"],
                counts["unexplained"],
                sum(r["native_changed"] == "True" for r in cases),
            )
        )
    for m in design.METHODS[:-1]:
        for key, title in (
            ("all_eligible", "Eligible"),
            ("flagged", "Flagged"),
            ("redirected", "Switched"),
        ):
            s = grips[m][key]
            check_main.require(
                s["edits"]
                == info["methods"][design.PRIMARY[0]][m]["counts"][
                    {"all_eligible": "eligible", "flagged": "flags", "redirected": "redirects"}[key]
                ],
                "physical audit coverage",
            )
            if not s["edits"] and key == "redirected":
                continue
            grip_rows.append(
                (
                    LABELS[m],
                    title,
                    s["edits"],
                    s["evaluated"],
                    *(
                        s["direction"].get(k, 0)
                        for k in ("white", "middle", "orange", "unmeasured")
                    ),
                    _frac(s["same_lift"], s["matched_lifts"]),
                    _frac(s["closer"], s["complete"]),
                    s["added_camera"],
                    s["removed_camera"],
                )
            )
    return (
        _table("repeatRows", overlap_rows)
        + _table("serialRows", serial_rows)
        + _table("gripRows", grip_rows)
    )


def _frames(root):
    search = check_main.rows(root / "frames" / "summary.csv")
    transfer = check_main.rows(root / "frame-transfer" / "summary.csv")
    data = {(x["task"], x["rule"], x["unit"]): x for x in transfer}
    check_main.require(len(data) == len(transfer) == 2 * len(search), "transfer cells")
    rows = []
    for row in search:
        task, rule = row["task"], row["rule"]
        sources, jobs = (data[task, rule, unit] for unit in ("source", "job"))
        rows.append(
            (
                TITLES[task],
                "Clear" if rule == "first_two" else "Mixed",
                row["programs"],
                _frac(
                    row["warned_search_first_errors_programs"],
                    int(row["search_first_errors_programs"]),
                ),
                row["search_wins_at_risk"],
                sources["n"],
                sources["first_error"],
                sources["warn_with_first_error"],
                sources["warn_without_first_error"],
                jobs["warn_first_episodes"],
                jobs["later_episodes"],
                jobs["warn_wins_episodes"],
            )
        )
    return _table("warningRows", rows)


def _records(rows):
    return [{k: "" if v is None else str(v) for k, v in row.items()} for row in rows]


def _routing(directory):
    plan = logs.read(route_plan.PLAN)
    summary = json.loads((directory / "summary.json").read_text())
    boards = check_main.rows(directory / "boards.csv")
    for x in boards:
        for k in ("seed", "shape", "board"):
            x[k] = int(x[k])
        check_main.require(x["missing_target"] in ("True", "False"), "routing input")
        x["missing_target"] = x["missing_target"] == "True"
    check_main.require(
        [{k: b[k] for k in ("seed", "shape", "board")} for b in boards] == plan["boards"],
        "board order",
    )
    cases = check_main.rows(directory / "episodes.csv")
    for case in cases:
        case["scene"] = int(case["scene"])
        case["events"] = json.loads(case["events"])
    rows = route_eval.compare(plan["pairs"], cases, boards)
    raw, estimates = route_eval.summarize(plan["pairs"], rows, boards)
    usage = summary["usage"]
    check_main.require(
        len(cases) == plan["episodes"] == usage["episodes"]
        and not usage["requests"]
        and sum(b["missing_target"] for b in boards) == summary["missing_target"]
        and len(rows) == len(boards) * summary["backup"]
        and _records(rows) == check_main.rows(directory / "choices.csv")
        and _records(raw) == check_main.rows(directory / "counts.csv")
        and estimates == summary["estimates"],
        "routing estimates",
    )
    contrasts = []
    for a, b in route_eval.CONTRASTS:
        d = estimates[f"{a}_minus_{b}"]
        x = d["native"]
        contrasts.append(
            (
                a.title() + r"\(-\)" + b.title(),
                _cell(x),
                "/".join(str(x[k]) for k in ("wins", "ties", "losses")),
                _limits(x["leave_one_out_pp"]),
                _math(_pp(d["lift"]["effect_pp"])),
                _math(_pp(d["milestone"]["effect_pp"])),
                _cell(d["fault"]),
            )
        )
    counts = []
    by_key = {(t["contrast"], t["metric"], t["target"]): t for t in raw}
    for target in ("visible", "missing"):
        for metric, name in (
            ("native", "Native"),
            ("lift", "Lift"),
            ("milestone", "Align"),
            ("fault", "Fault"),
        ):
            s, r = (by_key[f"{a}_minus_keep", metric, target] for a in ("switch", "replace"))
            counts.append(
                (
                    target.title(),
                    name,
                    _n(r["pairs"]),
                    r["right_total"],
                    r["left_total"],
                    s["left_total"],
                    r["left_only"],
                    r["right_only"],
                    r["tie"],
                )
            )
    return (
        _table("routeRows", contrasts)
        + _table("routeCounts", counts)
        + _macro("routeSeconds", f"{usage['timing']['active_s']:,.1f}")
        + _macro("routeMissing", str(summary["missing_target"]))
    )


def _refit(directory):
    plan, summary, cases, parents = refit_view.reconstruct(directory)
    masks = {"full": "Full", "hide_peg": "Peg", "hide_opening": "Opening", "hide_both": "Both"}
    totals = []
    effects = []
    for m in ("phase", "fresh", "difference_of_changes"):
        arm = summary["contrasts"][m]
        label = "B" + r"\(-\)" + "E" if m == "difference_of_changes" else LABELS[m]
        for c, title in masks.items():
            if m != "difference_of_changes":
                row = arm[c]
                totals.append(
                    (
                        label,
                        title if c != "full" else "---",
                        row["changed"],
                        row["action_change"],
                        row["lift"],
                        row["entry"],
                        row["native"],
                        row["fault"],
                        row["full_only"],
                        row["masked_only"],
                        row["loss_to_fault"],
                    )
                )
            if c == "full":
                continue
            e = arm[c] if m == "difference_of_changes" else arm[c]["full_minus_hidden"]
            effects.append(
                (
                    label,
                    title,
                    _cell(e),
                    e["wins"],
                    e["ties"],
                    e["losses"],
                    _limits(e["leave_one_out_pp"]),
                )
            )
    pairs = []
    for pair in refit_cases.pairs(plan, cases):
        values = {r["condition"]: r for r in parents if r["job"] == pair["job"]}
        count = pair["counts"]
        pairs.append(
            (
                pair["repetition"],
                f"{pair['parent_slot']}" + r"\(\to\)" + str(pair["child_slot"]),
                *(
                    str(values[c]["parent_wins"]) + "/" + str(values[c]["child_wins"])
                    for c in masks
                ),
                count["gained"],
                count["lost"],
                count["depends"],
                count["reversed"],
            )
        )
    return (
        _table("maskRows", totals)
        + _table("refitRows", effects)
        + _table("parentRows", pairs)
        + _macro("refitSeconds", f"{summary['usage']['timing']['active_s']:,.1f}")
    )


def _replica(root, info):
    directory = root / "replica"
    report = json.loads((directory / "summary.json").read_text())
    totals = Counter(report["totals"])
    check_main.require(
        totals["records"] == sum(s["counts"]["episodes"] for s in info["stages"].values())
        and totals["records"] == totals["exact"] + totals["runtime"] + totals["unexplained"]
        and len(report["mismatches"]) == totals["records"] - totals["exact"]
        and report["compressed_sha256"] == release.digest(directory / "fingerprints.jsonl.xz"),
        "replica coverage",
    )
    rows = []
    for item in report["groups"]:
        rows.append(
            (
                item["stage"].title(),
                TITLES[item["task"]],
                *(
                    _n(item.get(k, 0))
                    for k in (
                        "inputs",
                        "replayed_actions",
                        "records",
                        "exact",
                        "runtime",
                        "unexplained",
                        "native_changed",
                    )
                ),
            )
        )
    return _table("replicaRows", rows) + _macro(
        "replicaSeconds", f"{report['timing']['active_s']:,.1f}"
    )


def _race(root):
    study = check_race.verify(root.parent / "race" / "results", root / "registered")
    summary = study["estimates"]
    counts = []
    estimates = []
    for group in ("overall", *(f"{t}/{m}" for t in design.PRIMARY for m in rank_plan.METHODS)):
        data = summary[group]
        if group == "overall":
            task, arm = "Both", "B, E"
        else:
            task, arm = group.split("/")
            task, arm = TITLES[task], LABELS[arm]
        counts.append(
            (
                task,
                arm,
                data["programs"],
                data["archives"],
                data["positive"],
                data["at_least_eight"],
                *(data[rule]["assessment"] for rule in race_eval.RULES),
                _n(data["all"]["cost"]),
            )
        )
        for rule in race_eval.RULES[1:]:
            r = data[rule]
            d = r["minus_two"]
            estimates.append(
                (
                    task,
                    arm,
                    "Max" if rule == "maximum" else rule.title(),
                    r["different"],
                    r["gain"],
                    r["loss"],
                    _cell(d),
                    "/".join(str(d[k]) for k in ("wins", "ties", "losses")),
                    _limits(d["leave_one_out_pp"]),
                )
            )
    return (
        _table("poolRows", counts)
        + _table("raceRows", estimates)
        + _macro("raceSeconds", f"{study['usage']['timing']['active_s']:,.1f}")
    )


def _camera_checks(root):
    rows = []
    for panel, label in (("routing", "Backup"), ("race", "Validation")):
        folder = root.parent / panel
        plan = logs.read(folder / "plan.json")
        raw = check_main.rows(folder / "targets" / "resets.csv")
        for r in raw:
            r["scene"] = int(r["scene"])
            for name in ("missing", "within_clearance"):
                check_main.require(r[name] in ("True", "False"), "camera count")
                r[name] = r[name] == "True"
        counts = target_check.summarize(raw, plan["panels"][design.PRIMARY[1]])
        check_main.require(
            _records(counts) == check_main.rows(folder / "targets" / "summary.csv"), "camera totals"
        )
        if panel == "routing":
            joined = [
                (r["scene"], r["missing"], r["public_sha256"]) for r in raw if r["view"] == "both"
            ]
            measured = [
                (int(r["seed"]), r["missing_target"] == "True", r["public_sha256"])
                for r in check_main.rows(folder / "results" / "boards.csv")
            ]
            check_main.require(joined == measured, "backup observations")
        for name, c in zip(("Both", "Base", "Wrist"), counts, strict=True):
            rows.append(
                (
                    label,
                    name,
                    c["boards"],
                    c["missing"],
                    c["few_points"],
                    c["no_opening"],
                    c["wrong_grid"],
                    c["rejected"],
                    c["wrong_mask"] + c["wrong_center"],
                    c["correct"],
                    c["within_clearance"],
                    c["recovered_missing"],
                    c["spoiled_correct"],
                )
            )
    return _table("cameraRows", rows)


def _cues(root):
    search, panel, study = check_cues.verify(root.parent)
    rows = []
    for label, entries in (("Search", search), ("New layouts", panel)):
        for row in entries:
            if row["group"] != "streams" or row["subset"] != "all":
                continue
            rows.append(
                (
                    label,
                    row["cue"].title(),
                    *[
                        row[k]
                        for k in ("n", "tp", "fp", "fn", "tn", "during_lift", "false_with_wrench")
                    ],
                )
            )
    check_main.require(len(rows) == 10, "signal rows")
    leaders = []
    for measure, name in (
        ("lift", "Frame lift"),
        ("milestone", "Frame in stand"),
        ("native", "Success"),
        ("fault", "Fault"),
    ):
        result = study["leaders"][measure]
        leaders.append(
            (
                name,
                result["any_in_pool"],
                result["original"],
                result["alternative"],
                *[_math(_pp(v)) for v in result["blocks_pp"]],
                _math(_pp(result["effect_pp"])),
            )
        )
    return (
        _table("cueRows", rows)
        + _table("cueLeaders", leaders)
        + _macro("cueSeconds", f"{study['usage']['timing']['active_s']:,.1f}")
    )


def _uptake(root):
    folder = root.parent / "uptake" / "results"
    uptake_eval.verify_tables(root.parent / "race" / "results", folder)
    study = json.loads((folder / "summary.json").read_text())
    coverage, counts, contrasts, edits = [], [], [], []
    for arm, name in (("phase", "B"), ("fresh", "E")):
        v = study["methods"][arm]
        for group, n in (("programs", v["slots"]), ("archives", 30), ("selected", 30)):
            coverage.append((name, group.title(), n, *[v[group][k] for k in uptake_eval.COVERAGE]))
        counts.append((name, v["direct"]))
    counts.append(("Distinct", study["unique"]["direct"]))
    totals = [
        (
            name,
            _n(z["assigned"]),
            _n(z["matched"]),
            _n(z["action_change"]),
            _n(z["clean_change"]),
            *[
                f"{_n(z['full_' + k])}/{_n(z['masked_' + k])}"
                for k in ("lift", "entry", "fault", "native")
            ],
            z["full_only"],
            z["masked_only"],
        )
        for name, z in counts
    ]
    for field, label in (
        ("direct", "Call present"),
        ("motion", "Changed motion"),
        ("positive", "Net gain"),
        ("four", "Gain of four"),
        ("mean_pp", "Mean score change"),
    ):
        d = study["differences"][field]
        contrasts.append(
            (
                label,
                _cell(d),
                f"{d['wins']}/{d['ties']}/{d['losses']}",
                _limits(d["leave_one_out_pp"]),
            )
        )
    for field, label in (
        ("introduced", "Introduced"),
        ("retained", "Retained"),
        ("removed", "Removed"),
        ("absent", "Absent"),
    ):
        d = study["edits"][field]
        edits.append(
            (
                label,
                *[
                    d[k]
                    for k in (
                        "count",
                        "jobs",
                        "parent_full",
                        "child_full",
                        "parent_masked",
                        "child_masked",
                        "interaction",
                        "positive",
                        "negative",
                    )
                ],
            )
        )
    return (
        _table("uptakeRows", coverage)
        + _table("uptakeTotals", totals)
        + _table("uptakeEffects", contrasts)
        + _table("uptakeEdits", edits)
        + _macro("uptakeSeconds", f"{study['usage']['timing']['active_s']:,.1f}")
    )


def _signal(root):
    _, _, checks = peg_figure.read(root / "peg-signal")
    rows = []
    for key, name in (
        ("stable", "Stable entry"),
        ("outside", "Outside approach"),
        ("other", "Other"),
        ("all", "All"),
    ):
        d = checks[key]
        error = d["offset"]
        rows.append(
            (
                name,
                f"{d['pairs']}/{d['layouts']}",
                f"{error['median_rigid_mm']:.2f}",
                f"{error['median_wrist_mm']:.2f}",
                error["improved"],
                error["worsened"],
                error["wrist_within"],
            )
        )
    return _table("signalRows", rows)


def _portability(root):
    data = portability_eval.verify(root.parent / "portability" / "results")
    estimated = data["estimates"]
    counts = []
    effects = []
    groups = [
        ("overall", "Both tasks"),
        *[
            (f"{t}/{a}", f"{TITLES[t]} {LABELS[a]}")
            for t in design.PRIMARY
            for a in rank_plan.METHODS
        ],
        ("kits_primary", "Primary kits"),
        ("kits_comparison", "Other kits"),
        ("omit_22_24", "Omit two"),
    ]
    for key, label in groups:
        source = estimated[key]
        row = [label, _n(source["two"]["n"])]
        row.extend(_n(source[k]["wins"]) for k in ("two", "race", "all"))
        for rule in ("race", "all"):
            r = source[rule]
            d = r["minus_two"]
            row.extend((f"{r['gain']}/{r['loss']}", _cell(d)))
            if key == "overall":
                effects.append(
                    (
                        rule.title(),
                        "/".join(str(d[k]) for k in ("wins", "ties", "losses")),
                        _limits(d["leave_one_out_pp"]),
                        _limits(r["missing_bounds_pp"]),
                        _limits(data["bootstrap"]["paired_95_pp"][rule]),
                    )
                )
        counts.append(row)
    methods = []
    for rule in ("two", "race", "all"):
        method = data["methods"][rule]
        effect = method["phase_minus_fresh"]
        signs = "/".join(str(effect[k]) for k in ("wins", "ties", "losses"))
        change = _cell(method["change"]) if rule != "two" else "--- & ---"
        methods.append((rule.title(), _cell(effect), signs, change))
    return (
        _table("transferRows", counts)
        + _table("transferEffects", effects)
        + _table("transferMethods", methods)
        + _macro("transferSeconds", f"{data['usage']['timing']['active_s']:,.1f}")
    )


def _costsupp(root):
    stages = [row for row in release.budget(root.parent) if row["stage"] in release.DEVELOPMENT]
    return (
        _macro("developmentAssigned", _n(sum(row["assigned"] for row in stages)))
        + _macro("developmentRecorded", _n(sum(row["recorded"] for row in stages)))
        + _macro("developmentLost", _n(sum(row["lost"] for row in stages)))
        + _macro("developmentHours", f"{sum(row['active_s'] for row in stages) / 3600:.2f}")
    )


def _supplements(root, info):
    if info["study"] != design.ID:
        return "".join(
            _macro(
                name,
                r"--- \\"
                if name.endswith("Rows")
                or name
                in (
                    "routeCounts",
                    "cueLeaders",
                    "uptakeTotals",
                    "uptakeEffects",
                    "uptakeEdits",
                    "transferEffects",
                    "transferMethods",
                )
                else "---",
            )
            for name in (
                "developmentAssigned",
                "developmentRecorded",
                "developmentLost",
                "developmentHours",
                "warningRows",
                "routeRows",
                "routeCounts",
                "routeSeconds",
                "routeMissing",
                "maskRows",
                "refitRows",
                "parentRows",
                "refitSeconds",
                "signalRows",
                "replicaRows",
                "replicaSeconds",
                "poolRows",
                "raceRows",
                "raceSeconds",
                "cameraRows",
                "cueRows",
                "cueLeaders",
                "cueSeconds",
                "uptakeRows",
                "uptakeTotals",
                "uptakeEffects",
                "uptakeEdits",
                "uptakeSeconds",
                "transferRows",
                "transferEffects",
                "transferMethods",
                "transferSeconds",
            )
        )
    return (
        _costsupp(root)
        + _frames(root)
        + _routing(root.parent / "routing" / "results")
        + _refit(root.parent / "refit")
        + _replica(root, info)
        + _race(root)
        + _camera_checks(root)
        + _signal(root)
        + _cues(root)
        + _uptake(root)
        + _portability(root)
    )


def _allocation(root, folder):
    results = root.parent / "branch" / "results"
    pairs, missing = branch_eval.attach(branch_plan.verify())
    summary = branch_eval.analyze(pairs, missing)
    expected = [{k: str(v) for k, v in p.items()} for p in pairs]
    if summary != json.loads((results / "summary.json").read_text()) or expected != check_main.rows(
        results / "pairs.csv"
    ):
        raise ValueError("Incorrect continuation scores")
    main_figures.allocation(pairs, summary, folder / "allocations.pdf")
    table = []
    for rule in ("two", "race"):
        for key in (*design.PRIMARY, "all"):
            v = summary[rule][key]
            w = v["wins"]
            counts = v["allocations"]
            table.append(
                [
                    rule.title(),
                    TITLES.get(key, "Both"),
                    v["phase_choices"],
                    _n(v["positions"]),
                    w["phase"],
                    w["fresh"],
                    f"{w['random_mean']:.1f}",
                    w["rule"],
                    _math(f"{v['effect_pp']:+.3f}"),
                    f"{100 * counts['below_rule'] / counts['total']:.2f}",
                    f"{100 * counts['above_rule'] / counts['total']:.2f}",
                ]
            )
    return _table("allocationRows", table)


def generate(root, folder):
    reg, diag = root / "registered", root / "diagnostics"
    info = json.loads((reg / "summary.json").read_text())
    extra = json.loads((diag / "diagnostics.json").read_text())
    curves = check_main.rows(reg / "curves.csv")
    proposals = check_main.rows(reg / "proposals.csv")
    searches = check_main.rows(reg / "searches.csv")
    check_main.verify(reg)
    demo = info["study"] != design.ID
    if demo:
        followup = videos = None
    else:
        directory = root.parent / "ranking" / "results"
        followup = json.loads((directory / "summary.json").read_text())
        verify_development(directory, followup)
        main_videos.verify(root / "videos", info["examples"])
        videos = logs.read(root / "videos" / "index.json")["examples"]
        main_figures.film(root / "videos", videos, folder / "film.pdf")
        peg_figure.render(folder / "tip.pdf", root / "peg-signal")
        plan, _, cases, _ = refit_view.reconstruct(root.parent / "refit")
        main_figures.refit_matrix(plan, cases, folder / "wrist.pdf")
    text = (
        _costs(info, extra)
        + _outcomes(info, extra)
        + _uncertainty(info)
        + _coverage(reg, diag)
        + _detail(info, extra, proposals, curves)
        + _extra(followup, videos)
        + _sensitivity(root, info)
        + _reproduction(root, info)
        + _supplements(root, info)
        + (_macro("allocationRows", "") if demo else _allocation(root, folder))
    )
    (folder / "values.tex").write_text(text)
    main_figures.draw(info, curves, searches, folder)
    return demo


def verify_development(directory, summary):
    plan = logs.read(rank_plan.PLAN)
    choices = logs.read(rank_plan.CHOICES)
    raw = directory / "trials.csv"
    cases = check_main.rows(raw) if raw.is_file() else []
    for case in cases:
        case["scene"] = int(case["scene"])
        case["events"] = json.loads(case["events"])
    if summary["study"] != plan["study"] or (
        len(cases) != summary["usage"]["episodes"] or choices["plan"] != logs.digest(plan)
    ):
        raise ValueError("Supplementary study mismatch")
    rows = rank_eval.comparisons(choices["pairs"], cases, plan["panels"])
    expected = [{k: "" if v is None else str(v) for k, v in row.items()} for row in rows]
    if (
        expected != check_main.rows(directory / "pairs.csv")
        or rank_eval.summarize(rows) != summary["contrasts"]
    ):
        raise ValueError("Supplementary ranking discrepancy")


def make(folder, style, root, *, preview=False):
    # The allocation results were published at this instant in commit 82dbef5.
    os.environ["SOURCE_DATE_EPOCH"] = "1797422947"
    build.install_style(folder, style)
    if generate(root, folder) and not preview:
        raise ValueError("Never publish rehearsal data")
    if not preview and any(
        line.startswith("% ") and line[2:].replace("_", "").isupper()
        for line in (HERE / "final.tex").read_text().splitlines()
    ):
        raise ValueError("Paper still contains unfinished sections")
    shutil.copyfile(HERE / "final.tex", folder / "final.tex")
    if preview:
        (folder / "preview.tex").write_text("\\def\\preview{1}\n")
    subprocess.run(["tectonic", "--untrusted", "--keep-logs", "final.tex"], cwd=folder, check=True)
    for line in (folder / "final.log").read_text(errors="replace").splitlines():
        if any(
            s in line
            for s in ("Overfull", "Missing character:", "undefined references", "Citation `")
        ):
            raise ValueError(line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--style", type=Path)
    parser.add_argument("--results", type=Path, default=HERE / "results")
    parser.add_argument("--output", type=Path, default=HERE / "final.pdf")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        make(folder, args.style, args.results)
        args.output.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(folder / "final.pdf", args.output)
    print(args.output)


if __name__ == "__main__":
    main()
