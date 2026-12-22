"""Reconstruct forecasts and immediate responses without feeding analysis back to search."""

from collections import Counter

from discovery import evolution, results, sensors
from discovery.design import STAGES, check
from lessons import analysis as earlier
from lessons import journal, tables
from search import logs

from . import evidence, measure, messages, plan

ARMS = plan.SPEC.arms
TRAIN = ("prefix", "fork")
GROUPS = ("prefix", *ARMS)
EVENTS = ("changed", "length_only", "same", "unavailable")
MISSING = {"no_comparison", "missing_or_malformed", "unknown"}


def generations(root):
    """One row per paid slot, including rejections or lost replies."""
    first = {}
    for i, entry in enumerate(plan.ledger(plan.orders()), 1):
        _, part, _, name = entry.split("/")
        repeat = int(part[-2:])
        req = logs.read(root / entry / "request.json")
        response = logs.read(root / entry / "response.json")
        check(response["request"] == logs.digest(req), "same generation")
        gen = response["generation"] or {}
        task, arm, step = name.split("-")
        turn = int(step)
        info = req.get("context", {})
        if arm != "prefix":
            msg = req["body"]["messages"][-1]
            left, tail = msg["content"].rsplit(messages.OPEN, 1)
            block, end = tail.split(messages.END)
            check(logs.digest(block) == info["blocks"][arm], "issued supplement")
            if turn == 3:
                other = {
                    **req["body"],
                    "messages": [req["body"]["messages"][0], {**msg, "content": [left, end]}],
                }
                first.setdefault((repeat, task), []).append((other, info, req["input_estimate"]))
        yield {
            "slot": i,
            "repeat": repeat,
            "task": task,
            "name": name,
            "arm": arm,
            "turn": turn,
            "reply": bool(gen),
            "complete": gen.get("finish_reason") == "stop",
            "abridged": req.get("abridged"),
            "without_replay": req.get("without_replay", False),
            "previous": info.get("previous"),
            "record_tokens": info.get("tokens", 0),
            "input_estimate": req["input_estimate"],
            "input_tokens": gen.get("input_tokens"),
            "output_tokens": gen.get("output_tokens"),
            "seconds": gen.get("seconds"),
        }
    check(
        len(first) == 6 and all(len(v) == 2 and v[0] == v[1] for v in first.values()),
        "first continuations differ only in the assigned supplement",
    )


def annotate(t, base):
    """Reconstruct public motion features from the checksummed commands, even on validation."""
    raw = None
    if t["policy"]:
        path = journal.episode_path(base, t["stage"], t["task"], t["policy"], t["seed"])
        packet = logs.read(path)
        check(logs.digest(packet) == t["record"], "same recording")
        raw = packet["result"]
    actions, hand, outcome = measure.project(raw)
    check(outcome == t["outcome"], "same event")
    values = measure.sample(actions, hand, outcome) or {}
    # The nine named measurements replace the prior optional trace-tag field.
    other = {k: v for k, v in t.items() if k != "forecast_measure"}
    return {**other, **{m: values.get(m) for m in measure.METRICS}}


def trials(root):
    for i in evidence.REPEATS:
        base = journal.folder(root, i)
        for task in plan.SPEC.tasks:
            for stage in STAGES:
                for t in tables.assignments(root, i, task, stage):
                    yield annotate(t, base)


def study_arm(row):
    """Extract admitted/rejected, helper and issued-motion facts without inspecting hidden data."""
    data = row["audit"]
    commands = data.get("commands", [])
    counts = {
        k: sum(item[k] for item in commands)
        for k in ("empty", "missing", "nonempty", "zero_arm", "zero_rotation", "arm_steps", "steps")
    }
    return {
        "reserved": " ".join(sorted({x["symbol"] for x in data.get("reserved_names", [])})),
        "unread_helpers": len(data.get("top_level_helper_lines_without_name_reads", [])),
        "finger_only": bool(counts["nonempty"]) and counts["nonempty"] == counts["zero_arm"],
        "issued_arm": counts["arm_steps"] > 0,
        **{"command_" + k: v for k, v in counts.items()},
    }


def forecast(row, records):
    """The same V=0 and V=1 comparison on any layout panel. No generated trace is scored."""
    prediction = measure.intention(row["text"])
    if prediction is None:
        return "missing_or_malformed"
    if len(row["versions"]) < 2:
        return "no_comparison"
    a, b = [records[v["name"]] for v in row["versions"][:2]]
    check([x["seed"] for x in a] == [x["seed"] for x in b], "paired variants")
    return measure.verdict(prediction, measure.pairs([a, b], prediction["metric"]))


def status(value):
    return value["verdict"] if isinstance(value, dict) else value


def comparison(i, row, records, panel):
    prediction = measure.intention(row["text"]) or {}
    observation = forecast(row, records)
    if panel == "train":
        check(observation == row["audit"]["expect"], "reconstructed prior prediction")
    info = observation if isinstance(observation, dict) else {}
    paired = {}
    if len(row["versions"]) >= 2:
        a, b = [records[v["name"]] for v in row["versions"][:2]]
        paired = tables.paired(a, b)
    return {
        "repeat": i,
        "task": row["task"],
        "id": row["name"],
        "arm": row["arm"],
        "turn": row["turn"],
        "panel": panel,
        "metric": prediction.get("metric"),
        "direction": prediction.get("direction"),
        "minimum": prediction.get("minimum"),
        "verdict": status(observation),
        "eligible": info.get("n", 0),
        "delta": info.get("mean_v1_minus_v0"),
        **{k: paired.get(k) for k in (*earlier.OUTCOMES, *EVENTS)},
    }


def follow(i, rows, current):
    name = current["name"]
    turn = current["turn"]
    arm = current["arm"]
    key = current["task"]
    previous = rows[f"{key}-{'prefix' if turn == 3 else arm}-{turn - 1:02d}"]
    before, after = map(study_arm, (previous, current))
    left, right = previous["audit"]["expect"], current["audit"]["expect"]
    original = None
    if (
        isinstance(left, dict)
        and isinstance(right, dict)
        and all(left[k] == right[k] for k in ("metric", "direction"))
    ):
        goal = {k: left[k] for k in ("metric", "direction", "minimum")}
        original = measure.verdict(goal, right["pairs_v0_v1"])["verdict"]
    return {
        "repeat": i,
        "task": key,
        "id": name,
        "arm": arm,
        "turn": turn,
        "previous": previous["name"],
        "first": turn == 3,
        "previous_reserved": before["reserved"],
        "current_reserved": after["reserved"],
        "same_reserved": bool(set(before["reserved"].split()) & set(after["reserved"].split())),
        "previous_finger_only": before["finger_only"],
        "current_finger_only": after["finger_only"],
        "current_admitted": bool(current["versions"]),
        "current_issued_arm": after["issued_arm"],
        "previous_verdict": status(left),
        "current_verdict": status(right),
        "against_original_minimum": original,
    }


def learning(rows, validation, i, key, arm):
    assigned = steps = count = 0
    best = val = None
    for turn in range(1, plan.SPEC.rounds + 1):
        name = f"{key}-{'prefix' if turn <= plan.SPEC.common else arm}-{turn:02d}"
        for v in rows[name]["versions"]:
            count += 1
            assigned += len(v["train"])
            steps += sum(x["steps"] for x in v["train"])
            best = max(best or 0, evolution.score(v["train"])["success"])
            val = max(val or 0, evolution.score(validation[v["name"]])["success"])
        yield {
            "repeat": i,
            "task": key,
            "arm": arm,
            "call": turn,
            "id": name,
            "versions": count,
            "training_assignments": assigned,
            "training_steps": steps,
            "best_training": best,
            "best_validation_posthoc": val,
        }


def outcomes(i, key, choice, data):
    a, b = [data[arm] for arm in ARMS]
    check(
        [x["seed"] for x in a] == [x["seed"] for x in b] and len(a) == plan.SPEC.test,
        "paired test layouts",
    )
    paired = [
        (x["outcome"] == "success", y["outcome"] == "success") for x, y in zip(a, b, strict=True)
    ]
    gained, lost = paired.count((False, True)), paired.count((True, False))
    return {
        "repeat": i,
        "task": key,
        **{f"{arm}_version": choice[arm] for arm in ARMS},
        "same_policy": bool(a[0]["policy"]) and a[0]["policy"] == b[0]["policy"],
        **{f"{arm}_wins": sum(x["outcome"] == "success" for x in data[arm]) for arm in ARMS},
        **{f"{arm}_faults": sum(x["outcome"] in sensors.FAULTS for x in data[arm]) for arm in ARMS},
        "n": len(a),
        "both": paired.count((True, True)),
        "neither": paired.count((False, False)),
        "gains": gained,
        "losses": lost,
        "difference_pp": round(100 * (gained - lost) / len(a), 6),
    }


def milestones(i, key, data):
    for arm in ARMS:
        members = data[arm]
        events = [{e.split("=")[0] for e in r["milestones"].split()} for r in members]
        for flag in results.FLAGS[key]:
            yield {
                "repeat": i,
                "task": key,
                "arm": arm,
                "event": flag,
                "ever": sum(flag in observed for observed in events),
                "n": len(members),
            }


def rates(rows):
    return {
        "n": len(rows),
        "status": dict(Counter(v["verdict"] for v in rows)),
        "metric": dict(Counter(v["metric"] for v in rows if v["metric"])),
        "evaluable": sum(v["verdict"] not in MISSING for v in rows),
        "paired": sum(v["n"] is not None for v in rows),
        "eligible_readings": sum(v["eligible"] for v in rows),
        "with_changed_command": sum(bool(v["changed"]) for v in rows),
        "with_net_win": sum((v["gains"] or 0) > (v["losses"] or 0) for v in rows),
        "met_and_net_win": sum(v["verdict"] == "met" and v["gains"] > v["losses"] for v in rows),
        **{k: sum(v[k] or 0 for v in rows) for k in (*earlier.OUTCOMES, *EVENTS) if k != "n"},
    }


def transitions(rows):
    reserved = [v for v in rows if v["previous_reserved"]]
    idle = [v for v in rows if v["previous_finger_only"]]
    again = [v for v in rows if v["against_original_minimum"]]
    return {
        "n": len(rows),
        "reserved": len(reserved),
        "admitted_after_reserved": sum(v["current_admitted"] for v in reserved),
        "same_reserved": sum(v["same_reserved"] for v in reserved),
        "any_reserved_again": sum(bool(v["current_reserved"]) for v in reserved),
        "finger_only": len(idle),
        "idle_again": sum(v["current_finger_only"] for v in idle),
        "issued_after_idle": sum(v["current_issued_arm"] for v in idle),
        "same_metric_direction": len(again),
        "original_threshold_met": sum(v["against_original_minimum"] == "met" for v in again),
        "newly_met": sum(
            v["against_original_minimum"] == "met"
            and v["previous_verdict"] in ("opposite", "short", "flat")
            for v in again
        ),
    }


def counts(programs):
    return {
        "n": len(programs),
        "admission": dict(Counter(p["outcome"] for p in programs)),
        "reserved": sum(bool(p["reserved"]) for p in programs),
        "finger_only": sum(p["finger_only"] for p in programs),
        "arm": sum(p["issued_arm"] for p in programs),
        **{
            k: sum(p[k] for p in programs)
            for k in (
                "versions",
                "wins",
                "faults",
                "steps",
                "command_empty",
                "command_nonempty",
                "command_missing",
                "command_zero_arm",
                "command_zero_rotation",
            )
        },
    }


def describe(root):
    test = evidence.chain(root, "test")
    calls = list(generations(root))
    episodes = list(trials(root))
    by_run = earlier.group_by(episodes, lambda x: (x["repeat"], x["task"]))
    programs, forecasts, changes, curves, pairs, events = [], [], [], [], [], []
    time = {}
    diagnostics = []
    for i in evidence.REPEATS:
        base = journal.folder(root, i)
        report = logs.read(base / "summary.json")
        diagnostics.append(report["diagnostics"])
        for task in plan.SPEC.tasks:
            groups = earlier.group_by(by_run[i, task], lambda x: x["stage"])
            train = earlier.group_by(groups["prefix"] + groups["fork"], lambda x: x["version"])
            val = earlier.group_by(groups["validation"], lambda x: x["version"])
            outcomes_by_arm = earlier.group_by(groups["test"], lambda x: x["arm"])
            rows = journal.proposals(base, task)
            chosen = journal.stage(base, "validation", task)["data"]
            pair = outcomes(i, task, chosen["selected"], outcomes_by_arm)
            check(
                all(
                    pair[k] == report["paired"][task][k]
                    for k in ("both", "gains", "losses", "neither", "n", "difference_pp")
                ),
                "paired test recount",
            )
            pairs.append(pair)
            events.extend(milestones(i, task, outcomes_by_arm))
            for stage in STAGES:
                seal = journal.stage(base, stage, task)
                time[f"{i}/{task}/{stage}"] = {
                    **tables.summarize(groups[stage]),
                    **{
                        k: seal["summary"][k]
                        for k in ("episode_seconds", "probe_seconds", "probes", "lost_probes")
                    },
                    "active_seconds": seal["timing"]["active_s"],
                    "partial": seal["timing"].get("partial", False),
                }
            for row in rows.values():
                item = {"repeat": i, **earlier.program(row, train), **study_arm(row)}
                check(item["steps"] == item["command_steps"], "command total")
                programs.append(item)
                if row["arm"] != "prefix":
                    changes.append(follow(i, rows, row))
                for label, batch in (("train", train), ("validation", val)):
                    forecasts.append(comparison(i, row, batch, label))
            for arm in ARMS:
                curves.extend(learning(rows, chosen["validation"], i, task, arm))
    check(
        (len(calls), len(programs), len(forecasts), len(changes), len(curves), len(pairs))
        == (plan.CAP, plan.CAP, 120, 48, 72, 6),
        "registered cohort sizes",
    )
    receipt = logs.read(root / "result.json")
    cost = earlier.cost(calls)
    check(
        {
            "reservations": cost["reserved"],
            **{k: cost[k] for k in receipt["usage"] if k != "reservations"},
        }
        == receipt["usage"],
        "all request costs",
    )
    totals = {
        "study": plan.ID,
        "test": test,
        "primary": receipt["paired"],
        "arms": {
            arm: {
                "wins": sum(x[arm + "_wins"] for x in pairs),
                "faults": sum(x[arm + "_faults"] for x in pairs),
                "n": sum(x["n"] for x in pairs),
            }
            for arm in ARMS
        },
        "same_policy_pairs": sum(x["same_policy"] for x in pairs),
        "usage": cost,
        "cost_by_arm": {a: earlier.cost([x for x in calls if x["arm"] == a]) for a in GROUPS},
        "training_replays": {k: sum(r[k] for r in diagnostics) for k in diagnostics[0]},
        "accounting": {
            s: tables.summarize([x for x in episodes if x["stage"] == s]) for s in STAGES
        },
        "panels": time,
        "programs": {a: counts([p for p in programs if p["arm"] == a]) for a in GROUPS},
        "forecasts": {
            s: {
                a: rates([p for p in forecasts if p["arm"] == a and p["panel"] == s])
                for a in GROUPS
            }
            for s in ("train", "validation")
        },
        "transitions": {
            k: {
                a: transitions([p for p in changes if p["arm"] == a and (k == "all" or p["first"])])
                for a in ARMS
            }
            for k in ("all", "first")
        },
    }
    return totals, {
        "calls": calls,
        "programs": programs,
        "trials": episodes,
        "learning": curves,
        "forecasts": forecasts,
        "responses": changes,
        "pairs": pairs,
        "milestones": events,
    }
