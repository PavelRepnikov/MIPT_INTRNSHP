"""Descriptive analysis of the experiment. No imports from this file enter the search."""

from collections import Counter, defaultdict

from discovery import evolution, results, sensors
from discovery.design import STAGES, check
from search import logs

from . import journal, plan, probe, tables

ARMS = plan.SPEC.arms
EVENTS = ("changed", "length_only", "same", "unavailable")
OUTCOMES = ("n", "both", "gains", "losses", "neither", "faults_0", "faults_1")
PREDICTION = (
    "metric",
    "direction",
    "paired",
    "missing",
    "higher",
    "lower",
    "mean_change",
    "verdict",
)
PROBE = ("condition", "condition_at", "entered", "entered_at", "read", "direct_one_site")


def generations(root):
    """Report all sixty slots, including lost responses and rejected code."""
    for order, entry in enumerate(plan.slots(plan.orders()), 1):
        role, part, _, name = entry.split("/")
        repeat = int(part[-2:])
        req = logs.read(root / entry / "request.json")
        answer = logs.read(root / entry / "response.json")
        gen = answer["generation"] or {}
        check(answer["request"] == logs.digest(req), "provider binding")
        if role == "memory":
            task, arm, turn = "kits", name, None
        else:
            task, arm, turn = name.split("-")
            turn = int(turn)
        yield {
            "slot": order,
            "repeat": repeat,
            "task": task,
            "name": name,
            "arm": arm,
            "turn": turn,
            "reply": bool(gen),
            "complete": gen.get("finish_reason") == "stop",
            "abridged": req.get("abridged"),
            "without_replay": req.get("without_replay", False),
            "source_tokens": req.get("memory", {}).get("tokens", 0),
            "input_estimate": req["input_estimate"],
            "input_tokens": gen.get("input_tokens"),
            "output_tokens": gen.get("output_tokens"),
            "seconds": gen.get("seconds"),
        }


def program(row, trials):
    versions = row["versions"]
    codes, motions = [], set()
    for v in versions:
        seq = trials[v["name"]]
        codes.append(
            "".join(
                "S" if x["outcome"] == "success" else "E" if x["outcome"] in sensors.FAULTS else "M"
                for x in seq
            )
        )
        if all(x["motion_sha256"] for x in seq):
            motions.add(tuple(x["motion_sha256"] for x in seq))
    if versions:
        result = "admitted"
    elif not row["usage"]:
        result = "missing"
    elif row["usage"]["finish_reason"] != "stop":
        result = "incomplete"
    elif row["problem"].startswith("Equivalent Python syntax to "):
        result = "duplicate"
    else:
        result = "invalid"
    return {
        "id": row["name"],
        "task": row["task"],
        "arm": row["arm"],
        "turn": row["turn"],
        "leader": row["leader"],
        "outcome": result,
        "versions": len(versions),
        "distinct_motions": len(motions),
        "training": " ".join(codes),
        "wins": sum(c.count("S") for c in codes),
        "faults": sum(c.count("E") for c in codes),
        "steps": sum(t["steps"] for v in versions for t in trials[v["name"]]),
        "instrumented": bool(row["code"].get("probe")),
    }


def learning(rows, val, repeat, task, arm):
    """One path per arm. Charge the common prefix on both paths, once in study totals."""
    steps = runs = versions = 0
    best = checked = None
    for turn in range(1, plan.SPEC.rounds + 1):
        family = f"{task}-{'prefix' if turn <= plan.SPEC.common else arm}-{turn:02d}"
        for v in rows[family]["versions"]:
            versions += 1
            runs += len(v["train"])
            steps += sum(t["steps"] for t in v["train"])
            best = max(best or 0, evolution.score(v["train"])["success"])
            checked = max(checked or 0, evolution.score(val[v["name"]])["success"])
        yield {
            "repeat": repeat,
            "task": task,
            "arm": arm,
            "call": turn,
            "id": family,
            "versions": versions,
            "training_assignments": runs,
            "training_steps": steps,
            "best_training": best,
            "best_validation_posthoc": checked,
        }


def contrast(row, reuse, train, val, measurement):
    """Recover the command differences even for validation, for which only outcomes were returned."""
    info = row["reuse"]
    claim = row["claims"].get("transfer", "")
    cited, _, reason = claim.partition("|")
    exact = cited.strip() in info["offered"] and bool(reason.strip())
    result = {
        "id": row["name"],
        "task": row["task"],
        "arm": row["arm"],
        "turn": row["turn"],
        "entries": len(info["offered"]),
        "reply": bool(row["usage"]),
        "exact_header": cited.strip() if exact else "",
        "status": info["status"],
        "source": info.get("source"),
    }
    prediction = info.get("prediction", {})
    signals = {}
    observed = {}
    check((measurement is not None) == (info["status"] == "paired"), "switch observation coverage")
    if measurement is not None:
        signals = probe.interpret(measurement)
        signals["scene"] = measurement["job"]["scene"]
        signals["steps"] = measurement["steps"]
        a, b = [v["name"] for v in row["versions"][:2]]
        observed["train"] = tables.paired(train[a], train[b])
        observed["validation"] = tables.paired(val[a], val[b])
        check(observed["train"] == info["training"], "training comparison")
        check(
            {k: observed["validation"][k] for k in OUTCOMES} == reuse["validation"],
            "validation comparison",
        )
        if prediction:
            tables.forecasts(train[a], train[b], prediction)
    for panel in ("train", "validation"):
        for key in (*OUTCOMES, *EVENTS):
            result[f"{panel}_{key}"] = observed.get(panel, {}).get(key)
    for key in PREDICTION:
        result["forecast_" + key] = prediction.get(key)
    for key in ("scene", "status", "steps", *PROBE):
        result["probe_" + key] = signals.get(key)
    return result


def group_by(rows, key):
    groups = defaultdict(list)
    for x in rows:
        groups[key(x)].append(x)
    return groups


def uptake(records):
    paired = [x for x in records if x["status"] == "paired"]
    predicted = [x for x in paired if x["forecast_metric"]]
    report = {
        "offered": len(records),
        "replies": sum(x["reply"] for x in records),
        "exact_headers": sum(bool(x["exact_header"]) for x in records),
        "status": dict(Counter(x["status"] for x in records)),
        "tested": len(paired),
        "by_source": dict(Counter(x["source"] for x in paired)),
        "probe_status": dict(Counter(x["probe_status"] for x in paired)),
        "probe": {
            k: {
                "yes": sum(x["probe_" + k] is True for x in paired),
                "no": sum(x["probe_" + k] is False for x in paired),
                "unknown": sum(x["probe_" + k] is None for x in paired),
            }
            for k in ("condition", "entered", "read", "direct_one_site")
        },
        "forecasts": {
            "issued": len(predicted),
            "available": sum(x["forecast_paired"] for x in predicted),
            "missing": sum(x["forecast_missing"] for x in predicted),
            "by_metric": dict(Counter(x["forecast_metric"] for x in predicted)),
            "verdict": dict(Counter(x["forecast_verdict"] for x in predicted)),
        },
    }
    for panel in ("train", "validation"):
        totals = {k: sum(x[f"{panel}_{k}"] for x in paired) for k in (*OUTCOMES, *EVENTS)}
        totals.update(
            programs_changed=sum(x[f"{panel}_changed"] > 0 for x in paired),
            programs_helped=sum(x[f"{panel}_gains"] > x[f"{panel}_losses"] for x in paired),
            programs_hurt=sum(x[f"{panel}_gains"] < x[f"{panel}_losses"] for x in paired),
        )
        report[panel] = totals
    return report


def paired_outcomes(repeat, task, choices, data, report):
    a, b = ARMS
    records = {arm: data[arm] for arm in ARMS}
    check([x["seed"] for x in records[a]] == [x["seed"] for x in records[b]], "test panel")
    pair = report["paired"][task]
    wins = {arm: sum(x["outcome"] == "success" for x in records[arm]) for arm in ARMS}
    check(wins[b] - wins[a] == pair["gains"] - pair["losses"], "paired count")
    return {
        "repeat": repeat,
        "task": task,
        **{arm + "_version": choices[arm] for arm in ARMS},
        "same_policy": records[a][0]["policy"] == records[b][0]["policy"],
        **{arm + "_wins": wins[arm] for arm in ARMS},
        **{
            arm + "_faults": sum(x["outcome"] in sensors.FAULTS for x in records[arm])
            for arm in ARMS
        },
        **{k: pair[k] for k in ("n", "both", "gains", "losses", "neither", "difference_pp")},
    }


def milestones(repeat, task, test):
    for arm in ARMS:
        members = test[arm]
        events = [{e.split("=")[0] for e in r["milestones"].split()} for r in members]
        for key in results.FLAGS[task]:
            yield {
                "repeat": repeat,
                "task": task,
                "arm": arm,
                "event": key,
                "ever": sum(key in s for s in events),
                "n": len(members),
            }


def cost(items):
    def total(k):
        return sum(x[k] or 0 for x in items)

    return {
        "reserved": len(items),
        "replies": total("reply"),
        "input_tokens": total("input_tokens"),
        "output_tokens": total("output_tokens"),
        "model_seconds": round(total("seconds"), 6),
        "input_mismatches": sum(
            x["input_estimate"] != x["input_tokens"] for x in items if x["reply"]
        ),
        "abridged": total("abridged"),
        "without_replay": total("without_replay"),
    }


def describe(root, measurements):
    journal.receipt(root)
    measured = probe.verify(root, measurements)
    probes = {(x["job"]["repeat"], x["job"]["program"]): x for x in measurements["results"]}
    calls = list(generations(root))
    trials = tables.trials(root)
    cases = group_by(trials, lambda x: (x["repeat"], x["task"]))
    programs, curves, transfers, comparisons, events = [], [], [], [], []
    sums = {}
    diagnostics = []
    for repeat in journal.REPEATS:
        base = journal.folder(root, repeat)
        report = logs.read(base / "summary.json")
        diagnostics.append(report["diagnostics"])
        for task in plan.SPEC.tasks:
            by_stage = group_by(cases[repeat, task], lambda x: x["stage"])
            train = group_by(by_stage["prefix"] + by_stage["fork"], lambda x: x["version"])
            val = group_by(by_stage["validation"], lambda x: x["version"])
            test = group_by(by_stage["test"], lambda x: x["arm"])
            rows = journal.proposals(base, task)
            selection = journal.stage(base, "validation", task)["data"]
            choices = selection["selected"]
            for name, row in rows.items():
                programs.append({"repeat": repeat, **program(row, train)})
                if row["arm"] != "prefix":
                    measure = probes.pop((repeat, name), None)
                    item = contrast(row, report["reuse"][name], train, val, measure)
                    item["selected_version"] = choices[row["arm"]]
                    transfers.append({"repeat": repeat, **item})
            for arm in ARMS:
                curves.extend(learning(rows, selection["validation"], repeat, task, arm))
            events.extend(milestones(repeat, task, test))
            comparisons.append(paired_outcomes(repeat, task, choices, test, report))
            for stage in STAGES:
                seal = journal.stage(base, stage, task)
                sums[f"{repeat}/{task}/{stage}"] = {
                    **tables.summarize(by_stage[stage]),
                    **{
                        k: seal["summary"][k]
                        for k in ("episode_seconds", "probe_seconds", "probes", "lost_probes")
                    },
                    "active_seconds": seal["timing"]["active_s"],
                }
    check(
        (len(transfers), len(programs), len(calls), len(curves), len(comparisons))
        == (36, 54, 60, 72, 6)
        and not probes,
        "registered counts",
    )
    receipt = logs.read(root / "result.json")
    expenses = cost(calls)
    check(
        {
            "reservations": expenses["reserved"],
            **{k: expenses[k] for k in receipt["usage"] if k != "reservations"},
        }
        == receipt["usage"],
        "complete cost of all sixty requests",
    )
    report = {
        "study": plan.ID,
        "test": journal.receipt(root),
        "primary": receipt["paired"],
        "arms": {
            a: {
                "wins": sum(x[a + "_wins"] for x in comparisons),
                "faults": sum(x[a + "_faults"] for x in comparisons),
                "n": sum(x["n"] for x in comparisons),
            }
            for a in ARMS
        },
        "same_policy_pairs": sum(x["same_policy"] for x in comparisons),
        "memory": [r["views"]["entries"] for r in logs.read(root / "memory.json")["repeats"]],
        "usage": expenses,
        "usage_by_role": {k: cost(v) for k, v in group_by(calls, lambda x: x["arm"]).items()},
        "search": dict(Counter(x["outcome"] for x in programs)),
        "training_replays": {k: sum(d[k] for d in diagnostics) for k in diagnostics[0]},
        "switch_probes": {
            **measured,
            "seconds": sum(x["seconds"] for x in measurements["results"]),
        },
        "uptake": {
            "all": uptake(transfers),
            **{a: uptake([x for x in transfers if x["arm"] == a]) for a in ARMS},
        },
        "panels": sums,
        "accounting": {s: tables.summarize([x for x in trials if x["stage"] == s]) for s in STAGES},
    }
    return report, {
        "calls": calls,
        "trials": trials,
        "programs": programs,
        "learning": curves,
        "transfer": transfers,
        "pairs": comparisons,
        "milestones": events,
    }
