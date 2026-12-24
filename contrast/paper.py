"""Rebuild the fifth research report and its plots from the verified study artifacts."""

import argparse
import shutil
import tempfile
from pathlib import Path

from discovery.design import check
from joint import paper as typeset
from rewind.paper import commands, figures_to, table

from . import (
    analysis,
    cameras,
    cap,
    discrimination,
    export,
    figures,
    films,
    goals,
    plan,
    preference,
    refits,
    replay,
    stats,
    tracking,
    transfer,
    windows,
)
from . import check as independent
from .view import deviations, movie_data

HERE = plan.HERE
PHASES = {"fork": "Search", "validation": "Validation", "test": "Test", "all": "Total"}
TASKS = figures.TASKS
EPOCH = "1798070400"


def load():
    independent.verify()
    data = analysis.derive(export.OUT)
    trials = analysis.table(export.OUT, "trials")
    data.update(discrimination.derive(trials))
    for k, v in data.items():
        export.write(export.OUT, k, v, False)
    # The supplementary choices were committed before any new validation layouts.
    journal = independent.read(export.OUT / "journal.json")["files"]
    frozen = preference.decisions(HERE, journal)
    check(frozen == independent.read(HERE / "preference.json"), "pre-validation decisions")
    rows = list(
        preference.evaluate(
            frozen["slots"],
            independent.table(export.OUT / "trials.csv"),
            journal["manifest.json"]["design"]["units"],
        )
    )
    for label, subset in (
        ("preference", rows),
        ("preference_totals", list(preference.aggregate(rows))),
    ):
        preference.output(export.OUT / (label + ".csv"), subset, False)
        data[label] = subset
    data["delay"], data["windows"] = windows.audit(
        export.OUT, independent.table(export.OUT / "trials.csv")
    )
    data["trials"] = [analysis.events(r) for r in trials]
    data["calls"] = analysis.table(export.OUT, "calls")
    for k in (
        "cameras",
        "map_cost",
        "around_delivery",
        "around_cost",
        "availability_cost",
        "combined_cost",
    ):
        data[k] = independent.table(export.OUT / (k + ".csv"))
    data["choices"] = independent.read(plan.RECEIPTS / "choices.json")["choices"]
    data["intervals"] = independent.table(export.OUT / "interval_cost.csv")
    for k in ("geometry", "policy", "reach", "alignment"):
        data[k] = independent.table(replay.OUT / (k + ".csv"))
    for mode in replay.MODES:
        data[mode + "_audit"] = independent.read(replay.OUT / (mode + ".json"))
    data["sites"] = independent.read(replay.OUT / "sites.json")
    data["movies"] = independent.read(films.OUT / "manifest.json")
    check(data["movies"]["pairs"] == films.schedule(), "movie schedule")
    movie_data(HERE)
    verify_examples(data)
    return data


def single(rows, **terms):
    matches = [r for r in rows if all(r[k] == v for k, v in terms.items())]
    check(len(matches) == 1, f"one row for {terms}")
    return matches[0]


def pretty(n):
    return f"{int(n):,}"


def total(d, task, metric, group=stats.BOTH):
    return single(d["totals"], comparison=group, task=task, metric=metric)


def primary(d):
    rows = []
    for task, label in (*TASKS.items(), ("all", "Total")):
        r = total(d, task, "success")
        rows.append((label, *(pretty(r[k]) for k in ("n", "base", "candidate", "gains", "losses"))))
    return table(rows)


def searches(d):
    rows = []
    for case in range(1, 11):
        pick = {"case": case, "comparison": stats.BOTH}
        a = single(d["pairs"], **pick, metric="success")
        b = single(d["pairs"], **pick, metric="next")
        check(
            (a["before"], a["after"])
            == tuple(d["choices"][a["unit"]]["new"][k] for k in plan.ARMS),
            "fixed choice",
        )
        rows.append(
            (
                case,
                TASKS[a["task"]],
                a["before"] or "--",
                a["after"] or "--",
                *(a[k] for k in ("losses", "gains", "both", "neither")),
                b["base"],
                b["candidate"],
            )
        )
    return table(rows)


def partial(d):
    rows = []
    for task, name in TASKS.items():
        for metric, label in (
            ("success", "Success"),
            ("fault", "Fault"),
            ("grasp", "Grasp"),
            ("lift", "Lift"),
            ("next", "Next event"),
            ("after", "Next after lift"),
            ("placement_kept", "Placement retained"),
            ("second_lift", "Second lift"),
            ("ordered", "Second lift in order"),
        ):
            if metric not in analysis.metrics(task):
                continue
            r = total(d, task, metric)
            b = total(d, task, metric, "standard_minus_B")
            check(b["candidate"] == r["base"], "same reference")
            rows.append(
                (
                    name if metric == "success" else "",
                    label,
                    b["base"],
                    *(r[k] for k in ("base", "candidate", "gains", "losses", "both", "neither")),
                )
            )
    return table(rows)


def differences(d):
    rows = []
    for group, label in (("different_lift", "Lift"), ("different_next", "Next event")):
        for sign in discrimination.SIGNS:
            r = single(
                d["discrimination"],
                stage="validation",
                task="all",
                arm="all",
                group=group,
                sign=sign,
            )
            rows.append(
                (
                    label if sign == "H" else "",
                    f"${sign}$",
                    *(
                        r[k]
                        for k in ("responses", "n", "forward", "reverse", "both", "neither", "gap")
                    ),
                )
            )
    return table(rows)


def tie_breaks(d):
    rows = []
    for sign in ("default", *preference.RULES):
        normal = sign == "default"
        row = single(d["preference_totals"], rule="L" if normal else sign, group="all")
        check(row["n"] == 720, "all preference slots")
        col = "base" if normal else "alternative"
        rows.append(
            (
                "Index" if normal else f"${sign}$",
                0 if normal else row["changed"],
                row["missing"],
                *(row[k + "_" + col] for k in ("success", "fault", "L", "lift")),
                0 if normal else row["next_plus"],
                0 if normal else row["next_minus"],
            )
        )
    return table(rows)


def budgets(d):
    return table(
        [
            (
                figures.ARMS[r["arm"]][0],
                *(
                    pretty(r[k])
                    for k in (
                        "calls",
                        "accepted",
                        "versions",
                        "changed",
                        "samples",
                        "input_tokens",
                        "output_tokens",
                    )
                ),
            )
            for r in d["budget"]
            if r["task"] == "all"
        ]
    )


def costs(d):
    rows = []
    for p, label in PHASES.items():
        r = d["summary"]["cost"][p]
        rows.append(
            (
                label,
                *(
                    pretty(r[k])
                    for k in ("assigned", "distinct", "commands", "faults", "interrupted")
                ),
                f"{r['active_s'] / 60:.1f}",
            )
        )
    return table(rows)


def tabulate(d):
    return {
        "primaryRows": primary(d),
        "caseRows": searches(d),
        "partialRows": partial(d),
        "signalRows": differences(d),
        "preferenceRows": tie_breaks(d),
        "budgetRows": budgets(d),
        "costRows": costs(d),
    }


def context_counts(d):
    rows = d["around_delivery"]
    cost = [r for r in d["around_cost"] if r["mode"] == "hand"]
    unique = {(r["unit"], r["version"], r["index"]) for r in rows}
    check(
        len(rows) == len(unique) == sum(int(r["events"]) for r in cost) == 142
        and len(cost) == len({r["slot"] for r in rows}) == 14
        and all(r["fits"] == "1" for r in cost)
        and all(r["available_ten"] == "1" for r in rows),
        "eligible later requests and available sensor samples",
    )
    check(
        not any(int(r[k]) for k in ("at_L", "after_L_within_ten", "tag_at_L") for r in rows),
        "unseen exact observations in the sent examples",
    )
    return (
        rf"Across {len(cost)} follow-up requests, the most recent admitted programs had "
        rf"{len(rows)} distinct fault-free training episodes with a positive $L$. The summaries gave "
        rf"the step in every case. Only {sum(int(r['hand']) for r in rows)} examples included hand samples "
        rf"for that layout and version. None showed a hand sample at $L$ or in the next ten steps. "
        rf"None included a detailed tag 255 record at $L$. "
        rf"An offline addition of tool height, aperture and finger command at offsets "
        rf"$-5,0,+10$ from each $L$ would cost {pretty(sum(int(r['added_tokens']) for r in cost))} "
        rf"extra input tokens in total. It fits the original limits in every case. "
        rf"This is a retrospective cost estimate. We did not send the additions."
    )


def measurements(d):
    def indices(stage):
        return [r for r in d["delay"] if r["stage"] == stage]

    valid = indices("validation")
    train = indices("fork")
    check(
        len(train) == 6
        and len(valid) == 12
        and all(r["matches"] and not int(r["grasp"]) for r in train),
        "case 7 training sensor discrepancy",
    )
    check(
        min(r["gap_mm"] for r in train) == 38
        and max(r["gap_mm"] for r in train) == 53
        and min(r["gap_after_10_mm"] for r in train) == 2
        and max(r["gap_after_10_mm"] for r in train) == 3,
        "observed gap range",
    )
    counts = {
        k: sum(int(r[k]) for r in valid)
        for k in ("positive", "matches", "lift", "grasp", "below_after_10")
    }
    delay = (
        rf"Across the 12 trials there were {counts['positive']} fault-free positives, "
        rf"{counts['grasp']} grasps of the first part and {counts['lift']} lifts of that part. "
        rf"The full pattern of a positive report inside the interval, a gap below 5\,mm ten actions later "
        rf"and no first-part lift occurred on {counts['matches']} of 12."
    )
    rows = d["map_cost"]
    added = sorted(int(r["added_tokens"]) for r in rows)
    costs = (
        rf"The map and instructions cost {added[0]}--{added[-1]} additional estimated tokens. "
        f"For {sum(int(r['usable']) for r in rows)} of {len(rows)} requests the map fit both limits "
        f"without removing other content and the full relevant source was present."
    )
    valid = [r for r in d["forecast"] if r["usable"]]
    hits = [r for r in valid if r["verdict"] == "hit"]
    separate = sum(r["val_both_checked"] == 0 for r in hits)
    forward = sum(r["val_both_i"] > r["val_both_j"] for r in hits)
    joint = sum(r["val_both_checked"] for r in valid)
    text = (
        rf"Only {pretty(joint)} of the {pretty(12 * len(valid))} paired validation starts from usable "
        rf"forecasts had an explicit later check by both programs. Of {len(hits)} apparent hits, "
        rf"{separate} had no such start. Comparing positives only where both versions checked, "
        rf"{forward} of these {len(hits)} forecasts still had a positive margin. "
        rf"The model favored its designated main proposal $V=0$ in {sum(r['i'] == 0 for r in valid)} of {len(valid)} usable predictions."
    )
    controls = d["intervals"]
    changed = [r for r in controls if r["changed"] == "1"]
    check(all(r["usable"] == "1" for r in changed), "both timing options fit")
    peak = max(abs(int(r["random_tokens"]) - int(r["event_tokens"])) for r in controls)
    timed = (
        rf"Timing changed the content in {len(changed)} of {len(controls)} eligible messages, "
        rf"{sum(r['task'] == 'peg' for r in changed)} on insertion and {sum(r['task'] == 'assembly' for r in changed)} "
        rf"on assembly. All changed pairs fit both budgets. Total input lengths differed by at most "
        rf"{peak} tokens per message. Of {len(controls) - len(changed)} unchanged pairs, "
        rf"{sum(r['usable'] == '0' for r in controls)} would have exceeded the input budget."
    )
    return {
        "delayFinding": delay,
        "mapFinding": costs,
        "jointFinding": text,
        "timingFinding": timed,
    }


def development_findings(d):
    # The first ten pairs have identical pre-intervention histories. Count each
    # parent-versus-version comparison once even if two actual requests used it.
    for phase, group, expected in (
        ("first", "any", (180, 0, 35, 35)),
        ("first", "different_next", (56, 0, 13, 13)),
        ("later", "different_next", (61, 0, 17, 11)),
    ):
        r = single(
            d["exposure_groups"], phase=phase, group=group, arm="all", task="all", kind="parent"
        )
        check(
            tuple(r[k] for k in ("pairs", "standard_pairs", "paired_pairs", "seen_pairs"))
            == expected,
            "hand delivery counts",
        )
    r = single(
        d["discrimination"],
        task="all",
        arm="all",
        stage="validation",
        group="different_next",
        sign="L",
    )
    contrasts = [
        s
        for s in d["siblings"]
        if s["stage"] == "validation"
        and s["group"] == "different_next"
        and s["L"] in ("forward", "reverse")
    ]
    n = len({(s["unit"], s["index"]) for s in contrasts})
    check(len(contrasts) == r["separated"], "all explicit disagreements")
    difference = (
        rf"Both variants lifted the part and only one advanced in {r['n']} comparisons. "
        rf"Both issued explicit later checks in {r['known']}. They disagreed in {r['separated']}, "
        rf"with {r['forward']} positives for the advancing version and {r['reverse']} for the other. "
        rf"These disagreements span only {n} distinct starts (Table~\ref{{tab:signals}})."
    )
    later = single(d["preference_totals"], rule="L", group="all")
    hand = single(d["preference_totals"], rule="H", group="all")
    check(
        all(r["success_base"] == r["success_alternative"] == 0 for r in d["preference_totals"]),
        "no success under any within-reply selection",
    )
    pref = (
        rf"Only {later['changed']} choices switched when preferring more positive $L$ reports. "
        rf"Lifts changed from {later['lift_base']} to {later['lift_alternative']}. "
        rf"Preferring $H$ changed {hand['changed']} choices with {hand['lift_plus']} lift gains "
        rf"and {hand['lift_minus']} losses. No rule yielded a completed task."
    )
    return {"preferenceFinding": pref, "differenceFinding": difference}


def camera_finding(d):
    by_key = {
        (t["version"][0], t["stage"], t["v"], t["index"]): t
        for t in d["trials"]
        if t["case"] == 1 and t["stage"] in ("fork", "validation")
    }
    for i, times in ((10, (37, None, 77)), (11, (49, 58, None))):
        a, b = (by_key["C", "validation", v, i] for v in (0, 2))
        check(
            (a["effect"], b["effect"]) == (1, 0)
            and (a["effect_at"], a["step_entered"], b["step_entered"]) == times,
            "opposite entry outcomes",
        )
    paired = [(t, by_key["E", *key[1:]]) for key, t in by_key.items() if key[0] == "C"]
    check(
        len(paired) == 54
        and all(
            a[k] == b[k] for a, b in paired for k in ("states", "motion", "effect", "effect_at")
        ),
        "same first two histories of case 1",
    )
    rows = {r["record"]: r for r in d["cameras"]}
    observed = [
        rows[t["record"]]
        for _, t in paired
        if t["effect_at"] is not None and rows[t["record"]]["at_L"]
    ]
    available = sum(
        any(s in r["at_L"] for s in ("track_peg=value", "track_peg=both")) for r in observed
    )
    empty = sum("track_peg=None" in r["at_L"] for r in observed)
    check(observed, "nonempty aligned observations")
    return (
        rf"The revised source produced the same actions, states and first $L$ times, including "
        rf"missing positives, in all {len(paired)} matched training and validation comparisons. "
        rf"At {len(observed)} first positives with matching observer actions, tracking returned a "
        rf"nonempty value on {available} steps and only an empty result on {empty}."
    )


def outcomes(d):
    check(
        all(not r["success"] for r in d["trials"]) and len(d["trials"]) == 7158,
        "zero native completions throughout",
    )

    def counts(task, metric):
        r = total(d, task, metric)
        return total(d, task, metric, "standard_minus_B")["base"], r["base"], r["candidate"]

    check(
        counts("peg", "next") == (116, 20, 31)
        and counts("assembly", "next") == (184, 77, 254)
        and counts("assembly", "placement_kept") == (117, 25, 117)
        and counts("assembly", "ordered") == (29, 4, 29),
        "task milestones",
    )
    matches = [r for r in d["pairs"] if r["comparison"] == stats.BOTH and r["metric"] == "next"]
    check(
        {r["case"]: r["candidate"] - r["base"] for r in matches}
        == {1: 12, 2: 0, 3: 0, 4: -1, 5: 0, 6: 103, 7: 7, 8: 0, 9: 0, 10: 67},
        "concentration by search",
    )
    check(
        all(
            sum(
                r["best_next"]
                for r in d["learning"]
                if r["task"] == task and r["arm"] == arm and r["calls"] == turn
            )
            == v
            for (task, arm), last in {
                ("peg", "standard"): 16,
                ("peg", "paired"): 15,
                ("assembly", "standard"): 15,
                ("assembly", "paired"): 17,
            }.items()
            for turn, v in [(0, 15), (3, last)]
        ),
        "cumulative progress on training starts",
    )
    return {
        "abstractFinding": r"Neither rule produced a complete solution. Paired examples made more "
        r"matched comparisons visible. They accompanied more first placements in assembly "
        r"(254 versus 77 on 640 starts), but only 117 survived without a loss, the same count as the "
        r"fixed archive. Auditing the prompts reveals a second gap. For 142 positive sensor checks "
        r"eligible for immediate feedback, the next prompt never showed a hand sample at that step "
        r"or in the following ten steps.",
        "primaryContext": r"All three programs failed on every test layout. With no native "
        r"successes the assignment test cannot distinguish the two rules. This result gives no "
        r"evidence of equivalence. There was also no complete solution on the training or validation "
        r"panels among any admitted programs.",
        "learningFinding": r"For each task the initial archive's best next-event rates averaged "
        r"15 of 30 training starts across the five searches. By round three, with the archive still "
        r"available, Standard reached 16 and Paired 15 for insertion. For assembly, Standard reached "
        r"15 and Paired 17. Such intermediate gains receive no credit under the native objective.",
        "discussionFinding": r"The main practical difference occurred during assembly. Paired "
        r"achieved a first placement 254 times versus 77 for Standard. The net difference came from "
        r"three searches, contributing 103, 7 and 67 placements. In 137 of those 254 episodes the "
        r"placement was subsequently lost. The fixed archive and Paired retained 117 placements each "
        r"with 14 gains and 14 losses. Each also reached a first cap lift during its first placement "
        r"29 times. The archive's 116 peg entries fell to 20 with Standard and 31 with Paired. All "
        r"31 came from a single search. The changes do not amount to a consistent advantage across tasks.",
        "conclusionFinding": r"The agent can write a behavioral change and an accompanying test. "
        r"It can even notice that the test used the wrong observation and add a new measurement. "
        r"Neither feedback rule yielded a complete solution in this study. A next trial could "
        r"randomize access to observations around the agent's own events, including negative checks "
        r"and missed triggers. The controller and the interpretation of those observations would "
        r"remain the agent's decisions.",
    }


def execution_findings(d):
    rows = d["reach"]
    by_id = {t["record"]: t for t in d["trials"]}
    check(
        all(r["sites"] == r["eligible"] and r["status"] == "matched" for r in rows),
        "full eligible coverage and identical actions",
    )
    failed = [r for r in rows if not r["report_at"]]
    viable = [r for r in failed if not by_id[r["record"]]["fault"]]
    changed = [r for r in viable if r["branch_at"] or r["edit_at"]]
    angle = [r for r in rows if by_id[r["record"]]["case"] == 6 and r["version"][0] == "C"]
    first = d["sites"][angle[0]["unit"]]["C"]
    (index,) = [i for i, site in enumerate(first["sites"]) if site["line"] == 144]
    check(len(angle) == 54 and not any(r["report_at"] for r in angle), "late direct call")
    counts = []
    for phase in ("fork", "validation"):
        subset = [r for r in angle if r["stage"] == phase and r["version"] != "C.2"]
        count = sum(bool(int(r["hit"], 16) & (1 << index)) for r in subset)
        counts.append(f"{count} of {len(subset)}")
    return (
        rf"All {pretty(len(rows))} diagnostic copies matched the original commands. The largest "
        rf"number of eligible sites was {max(int(r['sites']) for r in rows)}. No literal tag 255 "
        rf"statement was reached in {len(failed)} runs. Among {len(viable)} fault-free runs in this subset, "
        rf"{len(changed)} still executed at least one sampled edit. In search 6 the angle calculation "
        rf"on line 144 ran in {counts[0]} training and {counts[1]} validation attempts with "
        rf"$V\in\{{0,1\}}$. The logger on line 286 was never reached in any of the {len(angle)} "
        rf"runs across all three variants. This refutes the model's inference about reachability. "
        rf"The number of different angles tried remains a separate question."
    )


def combined_findings(d):
    rows = d["availability_cost"]
    blocks = d["combined_cost"]
    n, silent, empty, values = (
        sum(int(r[k]) for r in rows) for k in ("at_L", "no_call", "only_none", "nonempty")
    )
    check(
        n == silent + empty + values == len(d["around_delivery"])
        and len(blocks) == len(rows) == len(d["intervals"]),
        "same first positives and eligible histories",
    )
    changed = [r for r in blocks if int(r["changed"])]
    check(
        all(int(r["usable"]) for r in changed)
        and [r["slot"] for r in changed]
        == [r["slot"] for r in d["intervals"] if int(r["changed"])],
        "common supplement and no lost contrasts",
    )
    a, b = (sum(int(r[k + "_tokens"]) for r in changed) for k in ("event", "random"))
    return (
        rf"We also added two common summaries to both alternatives on each history. One shows "
        rf"line coverage. The other shows only whether public camera helpers returned a value. "
        rf"At {n} first positive checks, {silent} had no completed helper call, {empty} had only "
        rf"empty returns, and {values} had a nonempty return. Some checks concern other sensors. "
        rf"Both complete alternatives fit on {sum(int(r['usable']) for r in blocks)} of {len(blocks)} histories, "
        rf"including all {len(changed)} on which timing changed the message. Total estimated input "
        rf"tokens on the latter were {pretty(a)} and {pretty(b)}. None of these messages was sent."
    )


def geometry_findings(d):
    held = [r for r in d["geometry"] if r["stage"] == "test" and r["task"] == "peg"]
    groups = [[r for r in held if r["arm"] == a] for a in ("anchor", "standard", "paired")]
    lateral = [sum(bool(t["after_lateral"]) for t in g) for g in groups]
    minima = [min(float(r["after_depth_mm"]) for r in g if r["after_depth_mm"]) for g in groups]
    only = [r for r in d["geometry"] if r[goals.SPECIAL]]
    (r,) = only
    a = d["cap"]
    n, at = a["steps"], a["still"]
    check(
        r["record"] == a["record"]
        and (r["version"], r["case"], r["stage"], r["index"]) == ("G.0", "6", "test", "38")
        and int(r["after_insert_cap_position"]) == at
        and d["cap_state"][-1] == [at, 15]
        and d["grip"][-1] == [188, -1]
        and min(s[2] for s in a["hand"][258:]) == 162,
        "unique continuous held-cap trajectory",
    )
    return (
        rf"At or after the first lift, both lateral constraints on the peg held simultaneously "
        rf"in {lateral[0]}, {lateral[1]} and {lateral[2]} held-out runs for $B.0$, Standard and Paired. "
        rf"Even the smallest depth shortfalls over these aligned frames were {minima[0]:.1f}, "
        rf"{minima[1]:.1f} and {minima[2]:.1f}\,mm. "
        rf"Among all {pretty(sum(t['task'] == 'assembly' for t in d['geometry']))} assembly records, "
        rf"one met all other goal requirements while still grasping the cap. "
        rf"In this post-hoc illustration (search 6, G.0, held-out scene 38), the four conditions "
        rf"held from action {at} through {n}. The program kept closing the gripper while waiting "
        rf"for tool height to come within 8\,mm of 128\,mm. From step 258 the minimum measured "
        rf"height was 162\,mm. We did not test what would happen on release."
    )


def tracker_findings(d):
    def group(programs="all", period="all", pose="all"):
        return single(d["tracking"], programs=programs, period=period, pose=pose)

    first = [
        r for r in d["trials"] if r["task"] == "peg" and r["arm"] != "anchor" and r["effect"] == 1
    ]
    observed = {r["record"]: r["at_L"] for r in d["cameras"]}
    silent = sum(observed[t["record"]] == "-" for t in first)
    none = sum("=None" in observed[t["record"]] for t in first)
    check(
        silent + none == len(first)
        and all(
            "=value" not in observed[t["record"]] and "=both" not in observed[t["record"]]
            for t in first
        ),
        "no nonempty camera helper result at the first positive L on insertion",
    )
    rows = []
    all_calls = group()
    same, focal = group(pose="same"), group("reply46")
    check(
        all(t["first_pose"] == 0 for t in d["refits"])
        and same["empty_crop_calls"] == same["calls"]
        and group("reply46", pose="same")["calls"] == focal["calls"]
        and all_calls["steps"] == all_calls["calls"],
        "tracker input equality and empty search regions",
    )
    for label, r in (
        ("All", all_calls),
        ("Same pose", group(pose="same")),
        ("Different pose", group(pose="different")),
        ("No reference", group(pose="unknown")),
        (r"At first $L$", group(period="at_L")),
        ("Reply 46", group("reply46")),
        (r"Reply 46 at first $L$", group("reply46", "at_L")),
    ):
        later = r["calls"] - r["crop_calls"] - r["pose_calls"]
        check(
            later >= 0 and r["sparse_calls"] + r["cropped_calls"] == r["crop_calls"],
            "tracker partition",
        )
        rows.append(
            (
                label,
                *(pretty(r[k]) for k in ("episodes", "calls", "sparse_calls", "cropped_calls")),
                pretty(later),
                pretty(r["pose_calls"]),
            )
        )
    return {
        "trackerRows": table(rows),
        "refitFinding": (
            rf"Across all three insertion panels the six camera helpers returned only empty values "
            rf"at {none} of {len(first)} first positive $L$ steps. At the other {silent} steps we saw "
            rf"no completed call to these helpers. Earlier observations or direct image processing "
            rf"remain possible. Replaying all {pretty(all_calls['episodes'])} episodes with completed "
            rf"tracking calls took {d['refit_time']['active_s'] / 60:.1f} minutes. "
            rf"The tracker produced a pose in {all_calls['pose_episodes']} episodes. "
            rf"Across {pretty(same['calls'])} calls, including all {pretty(focal['calls'])} from "
            rf"reply 46, the predicted pose was numerically identical to the estimate at reset. "
            rf"In each such call the predicted region retained zero points. Different pose inputs "
            rf"also often failed. Programs, times and layouts differ across these groups, so this "
            rf"comparison cannot identify the effect of replacing the input pose."
        ),
    }


def decoding_findings(d):
    scores, controls = d["decode_scores"], d["decode_controls"]
    targets = d["targets"]
    means = [r for r in scores if r["unit"] == "mean" and r["source"] != r["target"]]
    pooled = single(controls, source="both", target="both", draw="0")
    train = sum(int(r["n_fit"]) for r in means)
    validation = sum(int(r["n"]) for r in means)
    check(train + validation == sum(r["eligible"] for r in targets), "matched lift observations")
    text = [
        (
            f"We fit on {pretty(train)} executions from the training panels and evaluated on "
            f"{pretty(validation)} executions on new validation layouts. All five insertion searches "
            "and four assembly searches contributed. Search 8 had no eligible records. "
        )
    ]

    def wins(group):
        return sum(float(r["control_minus_event"]) > 0 for r in group)

    for source, target in (("peg", "assembly"), ("assembly", "peg")):
        units = [
            r
            for r in scores
            if r["source"] == source
            and r["target"] == target
            and r["unit"] != "mean"
            and int(r["n"])
        ]
        trials = [
            r
            for r in controls
            if r["source"] == source and r["target"] == target and int(r["draw"])
        ]
        check(
            len(units) == (5 if target == "peg" else 4) and len(trials) == 16, "transfer coverage"
        )
        text.append(
            f"Training on {TASKS[source].lower()} and evaluating on {TASKS[target].lower()}, "
            f"event timing gave a lower Brier score than random timing in {wins(units)} of "
            f"{len(units)} searches and in {wins(trials)} of 16 further timing draws after "
            f"averaging over searches. "
        )
    diff = float(pooled["control_minus_event"])
    check(diff < 0, "cross-task sign")
    text.append(
        f"The mean difference across directions was ${diff:.4f}$, contrary to the proposed improvement. "
        "On new layouts of the training task, where programs can overlap, the event model scored best in both tasks."
    )
    peg = [r for r in targets if r["eligible"] and r["task"] == "peg"]
    check(all(r["H"] == r["lift"] for r in peg), "insertion flag agreement")
    discrepant = [
        r
        for r in targets
        if r["eligible"]
        and r["task"] == "assembly"
        and r["stage"] == "validation"
        and r["H"] == "1"
        and r["lift"] == "0"
    ]
    caps = sum(r["second_at_H"] for r in discrepant)
    return {
        "decodeFinding": "".join(text),
        "objectFinding": (
            rf"Across all {pretty(len(peg))} eligible insertion records the hand indicator $H$ "
            rf"agreed with the episode lift label. On the assembly validation panel "
            rf"{len(discrepant)} eligible records had $H=1$ without ever lifting the insert. "
            rf"In {caps} of them the gripper held a raised cap at the first $H$. "
            "Thus a consistent hand signal can correspond to the wrong object for this label. "
            "This observation alone does not explain the error difference."
        ),
    }


def verify_examples(data):
    data["decode_scores"], data["decode_controls"], data["targets"] = transfer.audit()
    clip = cap.read()
    grip = goals.audit()
    data["cap"], data["grip"] = clip, grip[clip["record"]]

    def match(t, detail):
        if t["record"] == clip["record"]:
            data["cap_state"], lines = goals.observe(t, detail)
            spec = data["sites"][t["unit"]][t["version"][0]]
            for line, count in ((349, 742), (354, 0), (355, 742)):
                (bit,) = [1 << i for i, s in enumerate(spec["sites"]) if s["line"] == line]
                steps = [
                    j
                    for i, (start, h) in enumerate(lines)
                    if int(h, 16) & bit
                    for j in range(start, lines[i + 1][0] if i + 1 < len(lines) else clip["steps"])
                ]
                check(steps == list(range(258, 258 + count)), "same cap phase")
        if (t["case"], t["stage"], t["version"], t["index"]) == ("2", "fork", "C.1", "4"):
            at = int(t["effect_at"])
            gap = detail["values"][at - 1]
            check(at == 62 and goals.mask("peg", gap) == 6, "lateral but short")
            data["depth_gap"] = gap[0] * 1000

    cameras.audit(on_physics=match)
    data["refits"], data["refit_time"] = refits.audit()
    data["tracking"] = tracking.summarize(HERE, data["refits"])
    data["deviations"] = deviations(replay.OUT, independent.table(export.OUT / "trials.csv"))


def values(d):
    vals = {**tabulate(d), **measurements(d), "contextFinding": context_counts(d)}
    vals.update(development_findings(d), cameraFinding=camera_finding(d))
    vals.update(outcomes(d))
    vals.update(decoding_findings(d))
    vals.update(tracker_findings(d))
    vals["reachFinding"] = execution_findings(d)
    vals["combinedFinding"] = combined_findings(d)
    vals["geometryFinding"] = geometry_findings(d)
    vals["gapDepth"] = f"{d['depth_gap']:.1f}"
    overall = d["summary"]
    main = overall["primary"]
    perm = main["assignment_test"]
    delta = main["delta_pp"]
    both = total(d, "all", "success")
    check(
        all(
            main[k] == both[k]
            for k in ("n", "base", "candidate", "both", "gains", "losses", "delta_pp")
        ),
        "primary totals",
    )
    vals["primaryFinding"] = (
        rf"Across the ten pairs of searches, the observed effect was {delta:.2f} percentage points "
        rf"(Table~\ref{{tab:primary}}). Of the 200 allowed assignments, {perm['extreme']} "
        rf"gave at least this large an absolute difference ($p={perm['two_sided_p']:.3f}$). "
        rf"The per-search differences were positive in {both['positive']} cases, zero in "
        rf"{both['tied']} and negative in {both['negative']}. "
        rf"Figure~\ref{{fig:heldout}} gives the individual outcomes."
    )
    count_changed = sum(r["changed"] for r in d["calls"] if r["turn"] == 1)
    check(count_changed % 2 == 0, "same first request alternatives")
    vals["deliveryFinding"] = (
        f"The sampling rules produced different inputs in {count_changed // 2} of the ten initial "
        f"histories and in {sum(c['changed'] for c in d['calls'])} of 60 calls overall. "
        f"Standard supplied {sum(r['examples'] for r in d['delivery'] if r['arm'] == 'standard')} "
        f"detailed examples and Paired supplied {sum(r['examples'] for r in d['delivery'] if r['arm'] == 'paired')}. "
        f"The corresponding counts of complete parent-plus-three groups were "
        f"{sum(r['full_families'] for r in d['delivery'] if r['arm'] == 'standard')} and "
        f"{sum(r['full_families'] for r in d['delivery'] if r['arm'] == 'paired')}."
    )
    r = single(d["signals"], stage="validation", task="all", arm="all")
    vals["selfFinding"] = (
        rf"Among {pretty(r['n'])} validation assignments to new variants, {pretty(r['count_run_seen'])} "
        rf"had a positive $R$ and {pretty(r['count_checked'])} had an explicit later check. "
        rf"We found a positive $L$ on {pretty(r['count_positive'])}. Requiring the very first "
        rf"positive $e$ to occur after the first positive $r$ leaves {pretty(r['count_strict'])}. "
        rf"These counts include partial logs from runs ending in a fault when available. "
        rf"Figure~\ref{{fig:reports}} shows the breakdown with faults separated."
    )
    bets = overall["forecasts"]
    vals["forecastFinding"] = (
        f"Of the 60 responses, {60 - bets.get('unavailable', 0)} offered an evaluable forecast. "
        f"The comparison supported the prediction in {bets.get('hit', 0)} cases, was tied in "
        f"{bets.get('tie', 0)} and went the other way in {bets.get('reversed', 0)}."
    )
    vals["transferFinding"] = (
        rf"A full source for $X$ was present for {overall['complete_donor']} accepted proposals. "
        rf"In {overall['calls_with_X_match']} of them we found at least one 12-token code window "
        rf"also present in $X$ and absent from the other complete sources supplied in that call. "
        rf"This check excludes comments and whitespace. It can miss adaptations and can count "
        rf"coincidental reuse of API syntax."
    )
    m = overall["cost"]["model"]
    vals["computeFinding"] = (
        rf"Across both arms the model returned {m['reply']} replies, with {pretty(m['input_tokens'])} "
        rf"input and {pretty(m['output_tokens'])} output tokens. Logged request time was "
        rf"{m['seconds'] / 60:.1f} minutes. The machine had an Intel Core i9-12900KF and an NVIDIA "
        rf"GeForce RTX 3060 Ti. We used Python 3.12.13."
    )
    physics = d["physics_audit"]
    policy = d["policy_audit"]
    p = physics["summary"]
    v = policy["summary"]
    check(
        physics["binding"]["count"] == policy["binding"]["count"] == p["trajectories"],
        "same repeat cohort",
    )
    (changed,) = d["deviations"]
    check(
        changed["case"] == 7
        and changed["phase"] == "test"
        and changed["v"] == "B.0"
        and changed["i"] == 119
        and changed["error"] == "CandidateExited"
        and changed["outcome"] == changed["new"] == "policy_error"
        and changed["prefix"]
        and changed["commands"] == "length_only"
        and v["same_success"] == p["trajectories"],
        "one archive process exited early during replay",
    )
    vals["replayFinding"] = (
        rf"Command replay checked {pretty(p['states'])} state hashes over "
        rf"{pretty(p['trajectories'])} episodes in {physics['timing']['active_s'] / 3600:.2f} hours. "
        rf"Independent program execution took {policy['timing']['active_s'] / 3600:.2f} hours. "
        rf"Of those runs {pretty(v['match'])} matched the original trajectories under the replay "
        rf"checks and {pretty(v['same_success'])} reproduced the native success indicator. "
        rf"The only difference was in the archive program $B.0$ on test layout {changed['i']} "
        rf"of search {changed['case']}. Its process stopped after {changed['original']} commands "
        rf"in the original and {changed['repeat']} in the repeat. All commands and states in the "
        rf"common prefix agreed. Both runs ended with \texttt{{CandidateExited}}. The log does "
        rf"not identify the cause of the exit."
    )
    return vals


def write(folder, data):
    shutil.copyfile(HERE / "contrast.tex", folder / "contrast.tex")
    (folder / "values.tex").write_text(commands(values(data)))
    figures_to(
        folder,
        {
            "pipeline": (figures.pipeline, ()),
            "learning": (figures.learning, (data["learning"],)),
            "heldout": (figures.heldout, (data["pairs"],)),
            "exposure": (figures.exposure, (data["exposure_groups"],)),
            "reporting": (figures.reporting, (data["signals"],)),
            "transfer": (figures.transfer, (data["decode_scores"], data["decode_controls"])),
            "aperture": (
                figures.aperture,
                (data["movies"], films.OUT, data["delay"], data["windows"]),
            ),
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "contrast.pdf")
    parser.add_argument("--plots", type=Path, default=HERE / "plots")
    parser.add_argument("--style", type=Path)
    parser.add_argument("--only-cached", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        write(folder, load())
        typeset.compile_pdf(folder, args.style, args.only_cached, basename="contrast", epoch=EPOCH)
        jobs = [(folder / "contrast.pdf", args.out)] + [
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
