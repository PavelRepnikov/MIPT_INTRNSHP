"""Recount the third pilot offline. Only Python's standard library, no model imports."""

import argparse
import csv
import hashlib
import json
import lzma
import math
import re
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from statistics import mean, median, stdev

HERE = Path(__file__).resolve().parent
TASKS = ("peg", "assembly")
ARMS = ("record", "audit")
REPEATS = (1, 2, 3)
TRAIN = ("prefix", "fork")
STAGES = (*TRAIN, "validation", "test")
SIZES = {"train": 6, "validation": 16, "test": 128}
FAULTS = {"policy_error", "policy_timeout", "invalid_action", "interrupted"}
ALLOWED = FAULTS | {"success", "truncated", "step_limit", "terminated"}
TABLES = (
    "calls",
    "programs",
    "trials",
    "forecasts",
    "responses",
    "pairs",
    "milestones",
    "learning",
)
SIGNALS = (
    "close_step",
    "close_x_mm",
    "close_y_mm",
    "close_z_mm",
    "gap5_mm",
    "min_z_mm",
    "arm_steps",
    "turn_steps",
    "close_runs",
)


def require(ok, label):
    if not ok:
        raise ValueError(f"Unverified evidence ({label})")


def digest(data):
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def read(path):
    item = json.loads(path.read_bytes())
    require(item.pop("checksum", None) == digest(item), path.name)
    return item


def table(path):
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def clean(raw):
    lines = raw.strip().splitlines()
    if len(lines) > 1 and lines[0].lower() in {"```python", "```", "```py"} and lines[-1] == "```":
        lines = lines[1:-1]
    return "\n".join(lines) + "\n"


def controller(text, v):
    prefix = (
        f"V = {v}\nmem = {{}}\n__note = ()\ndef trace(*values):\n"
        "    global __note\n    __note = values\n"
    )
    return "candidate:" + hashlib.sha256((prefix + clean(text)).encode()).hexdigest()


def history(task, arm, turn=7):
    return [f"{task}-{'prefix' if n <= 2 else arm}-{n:02d}" for n in range(1, turn)]


def score(panel, n):
    results = [x["result"] for x in panel]
    require(len(results) == n and set(results) <= ALLOWED, "complete outcomes")
    return results.count("success"), -sum(t in FAULTS for t in results)


def select(task, rows, val):
    """Both the intermediate leader and final election are recomputed from trial labels."""
    require(set(rows) == set(history(task, ARMS[0]) + history(task, ARMS[1])), "all 10 controllers")
    train, policies, ranks = {}, {}, {}
    for name in sorted(rows, key=lambda s: int(s[-2:])):
        r = rows[name]
        key, arm, turn = name.split("-")
        turn = int(turn)
        require(
            (r["name"], r["task"], r["arm"], r["turn"]) == (name, task, arm, turn)
            and key == task
            and len(r["versions"]) in (0, 1, 3)
            and bool(r["versions"]) != bool(r["problem"]),
            "controller identity",
        )
        prior = history(key, arm, turn) if turn > 2 else []
        ids = [v for v in train if v.partition(".")[0] in prior]
        best = max(ids, key=train.get, default=None)
        require(
            r["leader"] == best
            and set(r["shown"]) <= set(prior)
            and (not prior or r["shown"][0] == prior[-1]),
            "training parent",
        )
        for idx, v in enumerate(r["versions"]):
            full = name + f".{idx}"
            policies[full] = controller(r["text"], idx)
            require((v["name"], v["v"], v["policy"]) == (full, idx, policies[full]), "source hash")
            train[full] = (*score(v["train"], 6), turn, -idx)
            ranks[full] = (*score(val[full], 16), *train[full])
    require(set(val) == set(policies), "every version in validation")
    selected = {}
    for arm in ARMS:
        eligible = [v for v in ranks if v.partition(".")[0] in history(task, arm)]
        selected[arm] = max(eligible, key=ranks.get, default=None)
    return policies, selected


def verify_calls(d, files, programs, rows):
    slots = [
        f"search/repeat-{i:02d}/requests/{name}"
        for i, group in enumerate(d["order"], 1)
        for name in group
    ]
    require(
        len(slots) == len(set(slots)) == len(rows) == d["request_cap"] == 60
        and d["ledger"] == slots,
        "budget",
    )
    first = {}
    usage = {
        "reservations": 60,
        "replies": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "input_mismatches": 0,
    }
    require(
        {p for p in files if "/requests/" in p}
        == {f"{s}/{side}.json" for s in slots for side in ("request", "response")},
        "only scheduled calls",
    )
    for number, (key, csv_row) in enumerate(zip(slots, rows, strict=True), 1):
        _, part, _, name = key.split("/")
        i = int(part[-2:])
        req, reply = (files[f"{key}/{k}.json"] for k in ("request", "response"))
        row = programs[i, name]
        gen = reply["generation"]
        require(
            req["slot"] == name
            and req["shown"] == row["shown"]
            and req["leader"] == row["leader"]
            and reply["request"] == digest(req)
            and row["response"] == digest(reply)
            and row["text"] == (clean(gen["source"]) if gen else ""),
            "bound reply",
        )
        require(
            (
                int(csv_row["slot"]),
                int(csv_row["repeat"]),
                csv_row["name"],
                csv_row["reply"],
                int(csv_row["input_estimate"]),
            )
            == (number, i, name, str(bool(gen)), req["input_estimate"]),
            "billed row",
        )
        body = req["body"]
        require(
            body["model"] == d["model"]
            and body["max_tokens"] == 6144
            and len(json.dumps(body).encode()) <= 112 * 1024
            and req["input_estimate"] <= 24000,
            "model limits",
        )
        if gen:
            usage["replies"] += 1
            usage["input_mismatches"] += gen["input_tokens"] != req["input_estimate"]
            for field in ("input_tokens", "output_tokens"):
                require(int(csv_row[field]) == gen[field], "token accounting")
                usage[field] += gen[field]
        system, user = body["messages"]
        if row["turn"] <= 2:
            require(
                "context" not in req and "Kits records\n" not in user["content"],
                "no source for founders",
            )
            continue
        ctx = req["context"]
        left, right = user["content"].rsplit("\n\nPrevious local experiment\n", 1)
        block, end = right.split("End of local record.\n\n")
        source = left.rsplit("\nKits records\n", 1)[1]
        require(
            source.endswith("End of Kits records.")
            and digest(source.removesuffix("End of Kits records."))
            == ctx["source"]
            == d["source_reports"][i - 1]["digest"],
            "same Kits evidence",
        )
        require(
            ctx["previous"] == row["shown"][0]
            and digest(block) == ctx["blocks"][row["arm"]]
            and ctx["tokens"]
            == {0: 256, 1: 320, 3: 544}[len(programs[i, ctx["previous"]]["versions"])],
            "assigned local feedback",
        )
        if row["turn"] == 3:
            stripped = {**body, "messages": [system, {**user, "content": [left, end]}]}
            first.setdefault((i, row["task"]), []).append((stripped, ctx, req["input_estimate"]))
    require(
        len(first) == 6 and all(len(g) == 2 and g[0] == g[1] for g in first.values()), "first pairs"
    )
    return usage


def bindings(seal, seeds, policies, index):
    """Derive each seal's ordered digest from the published CSV and episode keys."""
    data, stage = seal["data"], seal["stage"]
    if stage in TRAIN:
        pool = {v["name"]: v["train"] for r in data["rows"].values() for v in r["versions"]}
    else:
        pool = data["validation" if stage == "validation" else "outcomes"]
    head = seal["previous"]
    seen = {}
    assigned = commands = lost = 0
    for name, labels in pool.items():
        version = data["selected"][name] if stage == "test" else name
        policy = policies.get(version, "")
        records = []
        group = index.pop((stage, name))
        for j, (seed, trial, row) in enumerate(zip(seeds, labels, group, strict=True)):
            steps = int(row["steps"])
            code = trial["result"]
            require(
                (int(row["index"]), int(row["seed"]), row["version"], row["policy"], row["outcome"])
                == (j, seed, version or "", policy, code)
                and trial.get("steps", steps) == steps,
                "trial identity",
            )
            rec = row["record"]
            key = policy, seed
            if not policy:
                require(
                    not rec and not steps and row["first_use"] == "False" and code == "interrupted",
                    "no selection",
                )
                continue
            require(re.fullmatch(r"[a-f0-9]{64}", rec), "trial hash")
            require(row["first_use"] == str(key not in seen), "unique record")
            if key not in seen:
                commands += steps
                lost += code == "interrupted"
            identity = rec, steps, code, row["motion_sha256"]
            require(seen.setdefault(key, identity) == identity, "same record")
            assigned += 1
            records.append(rec)
        if policy:
            head = digest([head, name, policy, records])
    expect = (assigned, len(seen), commands, lost, head)
    require(
        expect
        == tuple(
            seal["summary"][k]
            for k in ("assigned", "distinct", "commands", "interrupted", "episodes_digest")
        ),
        "episode digest",
    )


def claim_of(text):
    comments = []
    for line in text.split("\n"):
        line = line.strip()
        if line and not line.startswith("#"):
            break
        if tag := re.match(r"#[ \t]*expect[ \t]*:", line, re.IGNORECASE):
            comments.append(line[tag.end() :].strip())
    if len(comments) != 1:
        return None
    match = re.fullmatch(
        r"([a-z0-9_]+)[ \t]+(up|down)[ \t]+([0-9]{1,5}(?:\.[0-9]{1,3})?)(?:[ \t]*\|.*)?",
        comments[0],
        re.IGNORECASE,
    )
    if not match:
        return None
    metric, sign, floor = match.groups()
    if metric.lower() not in SIGNALS or not 0 < float(floor) <= 10000:
        return None
    return metric.lower(), sign.lower(), float(floor)


def judgment(values, direction, threshold):
    changes = [b - a for a, b in values if a is not None and b is not None]
    if not changes:
        return "unknown", 0, None
    avg = Fraction(sum(changes), len(changes))
    directed = avg if direction == "up" else -avg
    if directed == 0:
        outcome = "flat"
    elif directed < 0:
        outcome = "opposite"
    elif directed >= Fraction(str(threshold)):
        outcome = "met"
    else:
        outcome = "short"
    return outcome, len(changes), float(round(avg, 5))


def support(pairs, sign, threshold):
    """Describe coverage and concentration without changing the registered mean test."""
    effects = [
        (b - a) * (1 if sign == "up" else -1) for a, b in pairs if a is not None and b is not None
    ]
    count = sum(x >= Fraction(str(threshold)) for x in effects)
    return {
        "assigned": len(pairs),
        "eligible": len(effects),
        "reached": count,
        "complete": int(len(effects) == len(pairs)),
        "every_start": int(count == len(pairs)),
    }


def predictions(rows, forecasts, ledger):
    passed = defaultdict(Counter)
    for name, row in rows.items():
        claim = claim_of(row["text"])
        for panel in ("train", "validation"):
            entry = forecasts.pop((name, panel))
            require(
                (entry["task"], entry["arm"], int(entry["turn"]))
                == (row["task"], row["arm"], row["turn"]),
                "forecast identity",
            )
            value = row["audit"]["expect"]
            if claim:
                metric, sign, floor = claim
                require(
                    (entry["metric"], entry["direction"], float(entry["minimum"])) == claim,
                    "numeric prediction",
                )
            else:
                require(
                    not any(entry[k] for k in ("metric", "direction", "minimum")), "no forecast"
                )
            if not claim or len(row["versions"]) < 2:
                label = "no_comparison" if claim else "missing_or_malformed"
                require(
                    entry["verdict"] == value == label
                    and entry["eligible"] == "0"
                    and not entry["delta"],
                    "unmeasured forecast",
                )
                continue
            stage = ("prefix" if row["arm"] == "prefix" else "fork") if panel == "train" else panel
            x, y = [ledger[stage, name + f".{v}"] for v in (0, 1)]
            values = []
            for a, b in zip(x, y, strict=True):
                require(a["seed"] == b["seed"], "paired signal")
                values.append([int(r[metric]) if r[metric] else None for r in (a, b)])
            label, n, avg = judgment(values, sign, floor)
            require(
                (
                    entry["verdict"],
                    int(entry["eligible"]),
                    float(entry["delta"]) if entry["delta"] else None,
                )
                == (label, n, avg),
                "forecast from recorded measurements",
            )
            if label == "met":
                passed[panel].update(support(values, sign, floor))
            if panel == "train":
                require(
                    value
                    == {
                        "metric": metric,
                        "direction": sign,
                        "minimum": floor,
                        "pairs_v0_v1": values,
                        "n": n,
                        "mean_v1_minus_v0": avg,
                        "verdict": label,
                    },
                    "visible training audit",
                )
    return passed


def paired(test):
    scores = {}
    for arm in ARMS:
        successes, neg = score(test["outcomes"][arm], 128)
        scores[arm] = {"n": 128, "success": successes, "fault": -neg}
    require(scores == test["test_scores"], "test scores")
    wins = [[x["result"] == "success" for x in test["outcomes"][a]] for a in ARMS]
    counts = Counter(zip(*wins, strict=True))
    delta = counts[False, True] - counts[True, False]
    return {
        "control": "record",
        "intervention": "audit",
        "n": 128,
        "gains": counts[False, True],
        "losses": counts[True, False],
        "both": counts[True, True],
        "neither": counts[False, False],
        "difference_pp": round(100 * delta / 128, 6),
    }


def estimates(values):
    require(len(values) == 3, "three full searches")
    return {
        "difference_pp": [round(x, 6) for x in values],
        "mean_pp": round(mean(values), 6),
        "sd_pp": round(stdev(values), 6),
        "positive": sum(x > 0 for x in values),
        "negative": sum(x < 0 for x in values),
        "tied": values.count(0),
    }


def chain(home, files, lock):
    design = lock["design"]
    require(
        files["manifest.json"] == {**design, "registration": digest(lock)}, "registered experiment"
    )
    meta = files["search/manifest.json"]
    require(
        meta
        == {
            **design["search"],
            "registration": digest(lock),
            "order": design["order"],
            "source_reports": design["source_reports"],
        },
        "registered search",
    )
    require(design["arms"] == list(ARMS) and design["metrics"] == list(SIGNALS), "contrast")
    head = digest(meta)
    folders = {i: f"search/repeat-{i:02d}" for i in REPEATS}
    heads = {}
    for i, base in folders.items():
        local = files[base + "/manifest.json"]
        require(
            local["repeat"] == i and local["study"] == head and local["panels"] == meta["panels"],
            "repeat identity",
        )
        heads[i] = digest(local)
    receipts = home / "receipts"
    decisions = read(receipts / "choices.json")
    for phase in ("fork", "validation", "test"):
        layouts = {}
        for i, base in folders.items():
            for stage in TRAIN if phase == "fork" else (phase,):
                for task in TASKS:
                    path = f"{base}/{stage}/{task}/"
                    seal = files[path + "seal.json"]
                    require(
                        (seal["stage"], seal["task"], seal["previous"], seal["timing"])
                        == (stage, task, heads[i], files[path + "timing.json"]),
                        "local decision chain",
                    )
                    heads[i] = digest(seal)
                    for seed, layout in seal["summary"]["layouts"].items():
                        key = f"{stage}/{task}/{seed}"
                        require(layouts.setdefault(key, layout) == layout, "matching starts")
            if phase == "test":
                report = files[base + "/summary.json"]
                require(report["final"] == heads[i], "final per repeat")
                heads[i] = digest(report)
        receipt = read(receipts / f"{phase}.json")
        require(
            receipt
            == files[f"search/{phase}.json"]
            == {
                "phase": phase,
                "previous": head,
                "decisions": list(heads.values()),
                "layouts": digest(layouts),
            },
            "sealed phases",
        )
        head = digest(receipt)
        if phase == "validation":
            require(decisions["validation"] == head, "pretest choices")
    require(read(receipts / "result.json") == files["result.json"], "published score")
    return head, folders, decisions["choices"]


def verify(home=HERE):
    out = home / "results"
    summary = read(out / "summary.json")
    for name in ("journal.json", *(k + ".csv" for k in TABLES)):
        require(
            hashlib.sha256((out / name).read_bytes()).hexdigest() == summary["files"][name], name
        )
    lock = read(home / "registration.json")
    journal = read(out / "journal.json")
    require(journal["registration"] == digest(lock), "registration")
    files = journal["files"]
    final, folders, choices = chain(home, files, lock)
    total = files["search/summary.json"]
    require(final == total["final"] == summary["test"], "test receipt")
    frozen = {(x["repeat"], x["task"], x["arm"]): x for x in choices}
    require(len(choices) == len(frozen) == 12, "twelve choices")
    ledgers = defaultdict(lambda: defaultdict(list))
    for t in table(out / "trials.csv"):
        key = int(t["repeat"]), t["task"]
        ledgers[key][t["stage"], t["assignment"]].append(t)
    forecast = defaultdict(dict)
    forecasts = table(out / "forecasts.csv")
    require(len(forecasts) == 120, "120 forecasts")
    for t in forecasts:
        forecast[int(t["repeat"]), t["task"]][t["id"], t["panel"]] = t
    arms = {arm: {"wins": 0, "faults": 0, "n": 0} for arm in ARMS}
    effects = {}
    support_totals = {name: Counter() for name in ("train", "validation")}
    programs = {}
    pair_rows = table(out / "pairs.csv")
    require(len(pair_rows) == 6, "six paired reports")
    for i, base in folders.items():
        for task in TASKS:
            panels = lock["design"]["search"]["panels"][task]
            require(
                {k: len(v) for k, v in panels.items()} == SIZES
                and len(set().union(*panels.values())) == sum(SIZES.values()),
                "disjoint panels",
            )
            seals = {s: files[f"{base}/{s}/{task}/seal.json"] for s in STAGES}
            validation, test = (seals[s]["data"] for s in ("validation", "test"))
            rows = {k: v for s in TRAIN for k, v in seals[s]["data"]["rows"].items()}
            programs.update({(i, k): v for k, v in rows.items()})
            policies, chosen = select(task, rows, validation["validation"])
            report = files[f"{base}/summary.json"]
            require(
                chosen == validation["selected"] == test["selected"] == report["selected"][task],
                "elected using validation and training only",
            )
            for arm, version in chosen.items():
                frozen_item = frozen[i, task, arm]
                require(
                    frozen_item["version"] == version
                    and frozen_item["policy"] == policies.get(version),
                    "committed version",
                )
                wins, negative = score(test["outcomes"][arm], 128)
                arms[arm]["wins"] += wins
                arms[arm]["faults"] -= negative
                arms[arm]["n"] += 128
            layout = ledgers.pop((i, task))
            predicts = forecast.pop((i, task))
            for panel, counts in predictions(rows, predicts, layout).items():
                support_totals[panel].update(counts)
            for s, seal in seals.items():
                bindings(seal, panels["train" if s in TRAIN else s], policies, layout)
            require(not layout and not predicts, "all predictions and trials recounted")
            votes = paired(test)
            require(votes == report["paired"][task], "paired contrast")
            row = next(p for p in pair_rows if int(p["repeat"]) == i and p["task"] == task)
            require(
                all(int(row[k]) == votes[k] for k in ("n", "both", "gains", "losses", "neither")),
                "gains and losses table",
            )
            a, b = [policies.get(chosen[k]) for k in ARMS]
            require(
                all(
                    row[arm + "_version"] == (chosen[arm] or "")
                    and int(row[arm + "_wins"]) == test["test_scores"][arm]["success"]
                    and int(row[arm + "_faults"]) == test["test_scores"][arm]["fault"]
                    for arm in ARMS
                )
                and row["same_policy"] == str(bool(a) and a == b)
                and float(row["difference_pp"]) == votes["difference_pp"],
                "paired versions and scores",
            )
            effects[i, task] = 100 * (votes["gains"] - votes["losses"]) / 128
    require(not ledgers and not forecast, "all registered")
    usage = verify_calls(lock["design"], files, programs, table(out / "calls.csv"))
    require(usage == files["result.json"]["usage"], "API consumption")
    net = {k: estimates([effects[i, k] for i in REPEATS]) for k in TASKS}
    net["mean"] = estimates([mean(effects[i, k] for k in TASKS) for i in REPEATS])
    require(
        net == summary["primary"] == files["result.json"]["paired"] == total["paired"]
        and digest(total) == files["result.json"]["receipt"],
        "paired averages",
    )
    require(arms == summary["arms"], "success totals")
    return {
        "usage": usage,
        "arms": arms,
        "paired": net,
        "support_among_met": support_totals,
        "forecasts": {
            p: dict(Counter(r["verdict"] for r in forecasts if r["panel"] == p))
            for p in ("train", "validation")
        },
    }


def replay_jobs(rows):
    jobs = {}
    absent = 0
    compared = set()
    for t in rows:
        if t["outcome"] == "interrupted":
            absent += 1
            continue
        key = t["record"]
        item = {k: t[k] for k in ("stage", "task", "policy", "record", "outcome")}
        item.update({k: int(t[k]) for k in ("repeat", "index", "seed", "steps")})
        current = jobs.setdefault(
            key, {**item, "version": t["version"], "primary": "", "paired": False}
        )
        require(all(current[k] == v for k, v in item.items()), "same motion")
        family, _, v = t["version"].partition(".")
        if t["stage"] == "test":
            require(t["arm"] in ARMS and t["arm"] not in current["primary"].split(), "test use")
            current["primary"] = (current["primary"] + " " + t["arm"]).strip()
        elif v == "1":
            compared.add((item["repeat"], family, item["stage"], item["seed"]))
    for job in jobs.values():
        family, _, v = job["version"].partition(".")
        job["paired"] = (
            v in ("0", "1") and (job["repeat"], family, job["stage"], job["seed"]) in compared
        )
    return list(jobs.values()), absent


def coverage(jobs):
    index = {}
    for phase in STAGES:
        for task in TASKS:
            group = [j for j in jobs if j["stage"] == phase and j["task"] == task]
            n = len(group)
            steps = sum(j["steps"] for j in group)
            index[phase + "/" + task] = {
                "records": n,
                "commands": steps,
                "states": n + steps,
                "test_assignments": sum(len(j["primary"].split()) for j in group),
                "success": sum(j["outcome"] == "success" for j in group),
                "paired": sum(j["paired"] for j in group),
                "jobs": digest(group),
            }
    return index


def recount_policy(jobs, rows):
    fields = (
        "records",
        "matched",
        "same_success",
        "same_outcome",
        "commands",
        "repeat_commands",
        "rounded_resets",
    )
    groups = {k: Counter(dict.fromkeys(fields, 0)) for k in ("all", "primary", "wins", "paired")}
    for job, row in zip(jobs, rows, strict=True):
        require(all(row[k] == str(v) for k, v in job.items()), "ordered replays")
        repeated = row["repeat_outcome"]
        steps = int(row["repeat_steps"])
        same = (repeated == "success") == (job["outcome"] == "success")
        exact = not row["differences"]
        require(
            repeated in ALLOWED
            and str(same) == row["same_success"]
            and str(exact) == row["match"]
            and steps >= 0,
            "match flags",
        )
        if exact:
            require(steps == job["steps"] and repeated == job["outcome"], "complete repeat")
        for field, off in (("first_action_difference", 0), ("first_state_difference", 1)):
            marker = row[field]
            if marker:
                require(
                    not exact
                    and 0
                    <= int(marker)
                    < min(job["steps"], steps) + off + int(steps != job["steps"]),
                    "first difference",
                )
            else:
                require(steps == job["steps"], "difference if length changed")
        for name, keep in (
            ("all", True),
            ("primary", job["primary"]),
            ("wins", job["outcome"] == "success"),
            ("paired", job["paired"]),
        ):
            if keep:
                groups[name].update(
                    records=1,
                    matched=int(exact),
                    same_success=int(same),
                    same_outcome=int(repeated == job["outcome"]),
                    commands=job["steps"],
                    repeat_commands=steps,
                    rounded_resets=int(int(row["rounded_channels"]) > 0),
                )
    return groups


def repeat_predictions(rows, original):
    totals = {"train": Counter(), "validation": Counter()}
    for ref, now in zip(original, rows, strict=True):
        require(
            all(ref[k] == now[k] for k in ("repeat", "task", "id", "panel")), "repeated forecast"
        )
        values = json.loads(now["values"])
        if ref["verdict"] in ("missing_or_malformed", "no_comparison"):
            verdict, n, delta = ref["verdict"], 0, None
            require(not values, "no invented measurements")
        else:
            require(len(values) == SIZES[ref["panel"]], "complete repeat panel")
            verdict, n, delta = judgment(values, ref["direction"], ref["minimum"])
        require(
            verdict == now["verdict"]
            and str(n) == now["eligible"]
            and now["delta"] == ("" if delta is None else str(delta)),
            "rerun expectation",
        )
        totals[now["panel"]].update(
            all=1,
            same_verdict=int(ref["verdict"] == verdict),
            same_reading_count=int(ref["eligible"] == str(n)),
            same_mean=int(ref["delta"] == now["delta"]),
        )
    return totals


def replays(home=HERE):
    out = home / "replay"
    original = home / "results" / "trials.csv"
    jobs, missing = replay_jobs(table(original))
    groups = coverage(jobs)
    receipt = digest(read(home / "receipts/test.json"))
    for mode in ("physics", "policy"):
        report = read(out / (mode + ".json"))
        require(
            report["mode"] == mode
            and report["groups"] == groups
            and report["missing_assignments"] == missing
            and report["test"] == receipt
            and report["trials"] == hashlib.sha256(original.read_bytes()).hexdigest()
            and report["plan"] == hashlib.sha256((home / "REPLAY_RU.md").read_bytes()).hexdigest(),
            "all playback groups",
        )
    for name, k in (
        ("policy.csv", "table_sha256"),
        ("forecasts.csv", "forecasts_sha256"),
        ("policy.json.xz", "compressed_sha256"),
    ):
        path = out / name
        if name.endswith(".xz") and not path.exists():
            continue
        require(hashlib.sha256(path.read_bytes()).hexdigest() == report[k], name)
    totals = recount_policy(jobs, table(out / "policy.csv"))
    require(all(report[k] == dict(data) for k, data in totals.items()), "policy totals")
    observed = repeat_predictions(
        table(out / "forecasts.csv"), table(home / "results/forecasts.csv")
    )
    require(observed == report["forecasts"], "forecast agreement")
    result = {
        "physics": {"episodes": len(jobs), "states": sum(j["steps"] + 1 for j in jobs)},
        "policy": totals["all"],
        "forecasts": observed,
    }
    if (out / "settling.json").exists():
        stability = read(out / "settling.json")
        expected = {
            j["record"] for j in jobs if j["outcome"] == "success" and j["task"] == "assembly"
        }
        facts = table(out / "settling.csv")
        require(
            stability["test"] == receipt
            and {x["record"] for x in facts} == expected
            and len(expected) == len(facts) == len(stability["episodes"])
            and all(re.fullmatch(r"[SM]{20}", r["checks"]) for r in facts),
            "assembly coverage",
        )
        totals = stability["summary"]
        require(
            len(facts) == totals["replays"]
            and sum("M" not in r["checks"] for r in facts) == totals["every_sample"]
            and sum(r["checks"][-1] == "S" for r in facts) == totals["after_1s"],
            "stability",
        )
        result["settling"] = totals
    return result


def signal_panels(home):
    """Match the diagnostic readings to the main table and the pre-validation record."""
    saved = read(home / "receipts/signals.json")
    out = home / "diagnostics"
    summary = read(out / "summary.json")
    path = home / "results/trials.csv"
    require(
        saved["fork"] == digest(read(home / "receipts/fork.json"))
        and saved["plan"] == hashlib.sha256((home / "SIGNALS_RU.md").read_bytes()).hexdigest()
        and saved["code"] == hashlib.sha256((home / "markers.py").read_bytes()).hexdigest()
        and summary["decisions"] == digest(saved)
        and summary["test"] == digest(read(home / "receipts/test.json"))
        and summary["trials"] == hashlib.sha256(path.read_bytes()).hexdigest(),
        "diagnostic inputs",
    )
    for name in ("accuracy.csv", "signals.csv", "effects.csv", "choices.csv", "mentions.csv"):
        require(
            summary["files"][name] == hashlib.sha256((out / name).read_bytes()).hexdigest(),
            "signal table " + name,
        )
    notes = table(out / "signals.csv")
    data = {x["record"]: x for x in notes}
    trials = table(path)
    require(
        len(data) == len(notes) and set(data) == {x["record"] for x in trials if x["record"]},
        "all distinct sensor traces",
    )
    groups = defaultdict(list)
    for t in trials:
        part = "train" if t["stage"] in TRAIN else t["stage"]
        if not t["record"]:
            require(t["outcome"] == "interrupted" and not t["version"], "absent assignment")
            continue
        r = data[t["record"]]
        for k in ("repeat", "stage", "task", "seed", "index", "outcome", "steps"):
            require(t[k] == r[k], "same sensor condition")
        status = (
            "missing" if r["outcome"] == "interrupted" else "seen" if int(r["steps"]) else "empty"
        )
        prefix = "piece_1_" if t["task"] == "assembly" else ""
        flags = {s.split("=")[0] for s in t["milestones"].split()}
        require(
            r["panel"] == part
            and r["status"] == status
            and r["lifted"] == str(prefix + "lifted" in flags),
            "correct targeted object",
        )
        close, rise, hold = (int(r[k]) if r[k] else None for k in ("close", "rise", "hold"))
        require(
            (close is None or 0 <= close < int(r["steps"]))
            and (rise is None or close is not None and close + 3 <= rise <= int(r["steps"]))
            and (hold is None or rise is not None and rise <= hold <= int(r["steps"]))
            and (t["outcome"] in FAULTS or r["close"] == t["close_step"]),
            "observable times",
        )
        if part == "train":
            item = saved["readings"][t["repeat"] + "/" + t["task"]][t["version"]][int(t["index"])]
            require(
                item
                == {
                    "record": t["record"],
                    "status": status,
                    "close": close,
                    "rise": rise,
                    "hold": hold,
                },
                "frozen training measurement",
            )
        if part != "test":
            key = int(t["repeat"]), t["task"], part, t["version"]
            groups[key].append(
                {
                    "seed": t["seed"],
                    "success": t["outcome"] == "success",
                    "fault": t["outcome"] in FAULTS,
                    "lifted": prefix + "lifted" in flags,
                    "grasped": prefix + "grasped" in flags,
                    "observed": status == "seen" and t["outcome"] not in FAULTS,
                    "closed": t["close_step"] != "",
                    "multiple": int(t["close_runs"] or 0) > 1,
                    "rise": rise is not None and t["outcome"] not in FAULTS,
                    "hold": hold is not None and t["outcome"] not in FAULTS,
                }
            )
    metrics = table(out / "accuracy.csv")
    confusion_counts(metrics, notes, TASKS, SIZES)
    return saved, summary, groups


def confusion_counts(metrics, notes, tasks, panels):
    require(
        len(metrics) == len(tasks) * len(panels) * 3
        and {(m["task"], m["panel"], m["marker"]) for m in metrics}
        == {(k, p, s) for k in tasks for p in panels for s in ("close", "rise", "hold")},
        "all diagnostic panels",
    )
    for m in metrics:
        sample = [r for r in notes if (r["panel"], r["task"]) == (m["panel"], m["task"])]
        for label in ("seen", "missing", "empty"):
            require(int(m[label]) == sum(r["status"] == label for r in sample), "sensor coverage")
        counts = Counter(
            ("t" if bool(r[m["marker"]]) == (r["lifted"] == "True") else "f")
            + ("p" if r[m["marker"]] else "n")
            for r in sample
            if r["status"] == "seen"
        )
        for label in ("tp", "tn", "fp", "fn"):
            require(int(m[label]) == counts[label], "diagnostic confusion counts")


def events(a, b, row):
    require([x["seed"] for x in a] == [x["seed"] for x in b], "paired progress seeds")
    for event in ("success", "grasped", "lifted"):
        delta = [int(y[event]) - int(x[event]) for x, y in zip(a, b, strict=True)]
        require(
            int(row[event + "_gains"]) == delta.count(1)
            and int(row[event + "_losses"]) == delta.count(-1)
            and int(row[event + "_delta"]) == sum(delta),
            "physical changes after forecast or tie decision",
        )
    for group, k in ((a, "leader"), (b, "proposal")):
        require(int(row[k + "_faults"]) == sum(x["fault"] for x in group), "progress errors")


def mentions(home, groups):
    """Match literal source names to the three records actually sent to each branch."""
    raw = read(home / "results/journal.json")["files"]
    records = table(home / "diagnostics/mentions.csv")
    seen = set()
    for r in records:
        i = int(r["repeat"])
        name = r["id"]
        root = f"search/repeat-{i:02d}"
        item = raw[f"{root}/fork/{r['task']}/seal.json"]["data"]["rows"][name]
        require(
            item["arm"] == r["arm"]
            and int(r["turn"]) == item["turn"] > 2
            and (i, name) not in seen,
            "one citation row per continuation",
        )
        seen.add((i, name))
        text = item["claims"].get("transfer", "").lower()
        ids = set(re.findall(r"(?<![\w-])kits-(?:prefix|local)-\d{2}(?![\w-])", text))
        issued = raw[f"{root}/requests/{name}/request.json"]["body"]["messages"][-1]["content"]
        report = issued.rsplit("Kits records\n", 1)[1].split("End of Kits records.", 1)[0]
        available = {json.loads(s)["id"] for s in report.splitlines() if s.startswith("{")}
        require(
            len(available) == 3 and sorted(ids & available) == r["source_ids"].split(),
            "literal transfer references",
        )
        versions = item["versions"]
        panel = [v for k in versions for v in groups[i, r["task"], "train", k["name"]]]
        require(
            int(r["versions"]) == len(versions)
            and int(r["assigned"]) == len(panel)
            and int(r["measurable"]) == sum(x["observed"] for x in panel)
            and int(r["closed"]) == sum(x["closed"] for x in panel)
            and int(r["multiple_close_runs"]) == sum(x["multiple"] for x in panel)
            and int(r["wins"]) == sum(x["success"] for x in panel),
            "mentioned motion",
        )
    require(len(seen) == 48, "all inspected responses")


def one_layout(files, readings):
    """Describe the scope of one trace. This does not classify what a model believed."""
    total = Counter(
        shown=0,
        no_version=0,
        no_full_trace=0,
        no_close_on_layout=0,
        no_close_here_close_elsewhere=0,
    )
    distinct = set()
    for i in REPEATS:
        base = f"search/repeat-{i:02d}"
        for task in TASKS:
            rows = {
                k: v
                for s in TRAIN
                for k, v in files[f"{base}/{s}/{task}/seal.json"]["data"]["rows"].items()
            }
            samples = readings[f"{i}/{task}"]
            for name, row in rows.items():
                if row["arm"] == "prefix":
                    continue
                total["requests"] += 1
                request = files[f"{base}/requests/{name}/request.json"]
                previous = request["context"]["previous"]
                old = rows[previous]
                trace = old.get("execution") or {}
                versions = trace.get("versions", {})
                if not old["versions"]:
                    total["no_version"] += 1
                    continue
                if request.get("without_replay") or len(versions) != len(old["versions"]):
                    total["no_full_trace"] += 1
                    continue
                sent = request["body"]["messages"][-1]["content"]
                part = json.dumps(trace, ensure_ascii=False, separators=(",", ":"))
                for key in rows:
                    part = part.replace(key, key.replace("-" + row["arm"] + "-", "-branch-"))
                require(part in sent, "visible single-layout trace")
                layout = trace["layout"]
                total["shown"] += 1
                total["first_layout"] += int(layout == 0)
                all_missed = True
                conflicts = 0
                for item, counts in zip(old["versions"], old["audit"]["commands"], strict=True):
                    group = samples[item["name"]]
                    issued = [s["close"] is not None for s in group]
                    brief = versions[str(item["v"])]["close_commands"]
                    require(
                        (brief > 0) == issued[layout]
                        and sum(issued) == counts["starts_with_close"],
                        "same closing event in both views",
                    )
                    all_missed &= brief == 0
                    conflicts += int(brief == 0 and any(issued))
                    total["versions"] += 1
                total["at_least_one_version_only_elsewhere"] += int(conflicts > 0)
                total["variants_with_close_only_elsewhere"] += conflicts
                if all_missed:
                    total["no_close_on_layout"] += 1
                    if conflicts:
                        total["no_close_here_close_elsewhere"] += 1
                        distinct.add((i, previous))
    total["distinct_no_close_here_close_elsewhere"] = len(distinct)
    require(total["requests"] == 48, "all continuation contexts")
    return dict(total)


def compare_ties(groups, cases, choices, repeats, tasks, arms):
    rules = ("native", "rise", "hold")
    checks = {(int(r["repeat"]), r["task"], r["arm"], r["rule"]): r for r in choices}
    expected = {(i, k, a) for i in repeats for k in tasks for a in arms}
    require(
        {(c["repeat"], c["task"], c["arm"]) for c in cases} == expected
        and len(cases) == len(expected)
        and len(checks) == len(choices) == 3 * len(cases),
        "diagnostic choices",
    )
    for case in cases:
        i, task, arm = (case[k] for k in ("repeat", "task", "arm"))
        options = {}
        for (j, key, stage, v), starts in groups.items():
            name, num = v.split(".")
            if (i, task, "train") != (j, key, stage) or name.split("-")[1] not in ("prefix", arm):
                continue
            require(len(starts) == 6, "training size")
            options[v] = {
                "version": v,
                "v": int(num),
                "turn": int(name.split("-")[-1]),
                **{
                    target: sum(t[flag] for t in starts)
                    for target, flag in (
                        ("wins", "success"),
                        ("faults", "fault"),
                        ("rise", "rise"),
                        ("hold", "hold"),
                    )
                },
            }
        require(
            len(options) == len(case["options"])
            and options == {x["version"]: x for x in case["options"]},
            "training-only population",
        )
        for rule in rules:

            def rank(v, rule=rule, options=options):
                x = options[v]
                return x["wins"], -x["faults"], x.get(rule, 0), x["turn"], -x["v"]

            picked = max(options, key=rank, default=None)
            standard = case["selected"]["native"]
            r = checks.pop((i, task, arm, rule))
            require(
                picked == case["selected"][rule]
                and (picked or "") == r["candidate"]
                and (standard or "") == r["ordinary"]
                and r["changed"] == str(picked != standard)
                and r["n"] == "16",
                "training-only ranking",
            )
            if picked is not None:
                a, b = (groups[i, task, "validation", k] for k in (standard, picked))
                events(a, b, r)
                require(
                    len(b) == 16
                    and sum(x["success"] for x in b) == int(r["wins"])
                    and sum(x["lifted"] for x in b) == int(r["lifts"]),
                    "validation signal outcomes",
                )
            else:
                require(
                    r["proposal_faults"] == r["leader_faults"] == "16"
                    and r["wins"] == r["lifts"] == "0",
                    "empty population",
                )
    require(not checks, "all tie decisions")


def total_ties(choices, field):
    for rule in ("native", "rise", "hold"):
        records = [r for r in choices if r["rule"] == rule]
        for key in (
            "n",
            "changed",
            "wins",
            "lifts",
            "proposal_faults",
            "lifted_gains",
            "lifted_losses",
            "success_gains",
            "success_losses",
        ):
            require(
                field[rule][key]
                == sum(r[key] == "True" if key == "changed" else int(r[key]) for r in records),
                "tied totals",
            )


def selection_events(trials, choices):
    """Exploratory. Did a chosen controller reach a second milestone after a target lift?

    Count assignments and distinct recordings separately. A common founder can
    be picked by both branches. A milestone gives only the first matching step.
    """
    lookup = {
        (int(t["repeat"]), t["task"], t["version"], int(t["index"])): t
        for t in trials
        if t["stage"] == "validation"
    }
    result = {}
    for rule in ("native", "rise", "hold"):
        result[rule] = {}
        for task in TASKS:
            primary, secondary = (
                ("lifted", "entered")
                if task == "peg"
                else ("piece_1_lifted", "first_piece_assembled")
            )
            samples = []
            for pick in choices:
                if (pick["rule"], pick["task"]) != (rule, task):
                    continue
                panel = []
                for i in range(SIZES["validation"]):
                    if not pick["candidate"]:
                        continue
                    t = lookup[int(pick["repeat"]), task, pick["candidate"], i]
                    stamp = {
                        name: int(at)
                        for name, at in (f.split("=") for f in t["milestones"].split())
                    }
                    lifted = primary in stamp
                    next_step = lifted and secondary in stamp and stamp[primary] < stamp[secondary]
                    lost = (
                        next_step
                        and "lost_insert" in stamp
                        and stamp[secondary] < stamp["lost_insert"]
                    )
                    cap = (
                        next_step
                        and "piece_2_lifted" in stamp
                        and stamp[secondary] < stamp["piece_2_lifted"]
                    )
                    panel.append((t["record"], lifted, next_step, lost, cap))
                require(sum(x[1] for x in panel) == int(pick["lifts"]), "selected target lifts")
                samples.extend(panel)
            unique = set(samples)
            require(
                len(unique) == len({t[0] for t in samples}), "repeat use of an identical recording"
            )
            result[rule][task] = {
                "records": len(samples),
                "distinct": len(unique),
                "lifts": sum(t[1] for t in samples),
                "after_lift": sum(t[2] for t in samples),
                "later_lost": sum(t[3] for t in samples),
                "then_cap": sum(t[4] for t in samples),
                "distinct_lifts": sum(t[1] for t in unique),
                "distinct_after_lift": sum(t[2] for t in unique),
            }
    return result


def signals(home=HERE):
    saved, summary, groups = signal_panels(home)
    mentions(home, groups)
    out = home / "diagnostics"
    choices = table(out / "choices.csv")
    compare_ties(groups, saved["choices"], choices, REPEATS, TASKS, ARMS)
    field = summary["training_ties"]
    total_ties(choices, field)

    expected = {
        (f["repeat"], f["id"], f["panel"]): f
        for f in table(home / "results/forecasts.csv")
        if f["n"]
    }
    effects = table(out / "effects.csv")
    for r in effects:
        f = expected[r["repeat"], r["id"], r["panel"]]
        require(
            all(f[k] == r[k] for k in ("task", "verdict", "eligible", "metric", "arm", "n"))
            and expected[r["repeat"], r["id"], "train"]["verdict"] == r["training_verdict"],
            "effect forecast",
        )
        a, b = (
            groups[int(r["repeat"]), r["task"], r["panel"], r["id"] + "." + v] for v in ("0", "1")
        )
        require(len(a) == int(r["n"]), "forecast size")
        events(a, b, r)
    require(
        len(expected) == len(effects) == len({(r["repeat"], r["id"], r["panel"]) for r in effects}),
        "all forecast changes",
    )
    counts = defaultdict(Counter)
    for r in effects:
        m = r["metric"]
        kind = (
            "command"
            if m in ("close_step", "arm_steps", "turn_steps", "close_runs")
            else "hand"
            if m
            else ""
        )
        require(kind == r["kind"], "type of prediction")
        for group in ("all", r["arm"], kind):
            tally = counts[group, r["panel"]]
            tally["paired"] += 1
            if r["training_verdict"] == "met":
                tally["met_on_training"] += 1
                tally["also_met"] += int(r["verdict"] == "met")
                for event in ("success", "grasped", "lifted"):
                    tally[event] += int(int(r[event + "_delta"]) > 0)
    for part in ("train", "validation"):
        for subset in ("all", "command", "hand", "prefix", *ARMS):
            require(
                Counter(summary["forecast_progress"][subset][part]) == counts[subset, part],
                "progress totals",
            )
    return {
        "paired_forecast_panels": len(effects),
        "selection_events": selection_events(table(home / "results/trials.csv"), choices),
        "training_ties": field,
        "single_layout": one_layout(
            read(home / "results/journal.json")["files"], saved["readings"]
        ),
    }


def earlier(home=HERE):
    """Verify all 20 older choices and all four targets directly from both pilots' CSVs."""
    archive = home / "archives"
    folder = archive / "results"
    fixed = read(archive / "training.json")
    stats = read(folder / "summary.json")
    sources = {"discovery": "fork.json", "lessons": "receipts/fork.json"}
    require(
        fixed["previous"] == [digest(read(home.parent / s / p)) for s, p in sources.items()]
        and stats["training"] == digest(fixed)
        and all(
            fixed[k] == hashlib.sha256((home / path).read_bytes()).hexdigest()
            for k, path in (
                ("rule", "markers.py"),
                ("code", "archive_choices.py"),
                ("scope", "ARCHIVES_RU.md"),
            )
        ),
        "archived training identity",
    )
    for name in ("accuracy.csv", "readings.csv", "choices.csv"):
        require(
            stats["files"][name] == hashlib.sha256((folder / name).read_bytes()).hexdigest(),
            "archived table " + name,
        )
    sensor_rows = table(folder / "readings.csv")
    evidence = {r["record"]: r for r in sensor_rows}
    require(len(evidence) == len(sensor_rows) == 5940, "earlier distinct traces")
    labels = {"peg": "", "assembly": "piece_1_", "kits": "", "hang": "frame_"}
    confusions = table(folder / "accuracy.csv")
    choices = table(folder / "choices.csv")
    caps = 0
    used = set()
    for study, tasks, repeats, arms in (
        ("discovery", labels, (1,), ("local", "transfer")),
        ("lessons", TASKS, REPEATS, ("report", "lesson")),
    ):
        source = home.parent / study / "results/trials.csv"
        require(
            hashlib.sha256(source.read_bytes()).hexdigest() == stats["sources"][study],
            "same earlier scores",
        )
        notes = []
        groups = defaultdict(list)
        for t in table(source):
            if t["stage"] == "test":
                continue
            part = "train" if t["stage"] in TRAIN else t["stage"]
            task, v, index = t["task"], t["version"], int(t["index"])
            repeat = int(t.get("repeat", "1"))
            require(
                task in tasks and repeat in repeats and part in ("train", "validation"),
                "earlier scope",
            )
            m = evidence.pop(t["record"])
            z = int(t["steps"])
            status = "missing" if t["outcome"] == "interrupted" else "seen" if z else "empty"
            c, up, hold = (int(m[k]) if m[k] else None for k in ("close", "rise", "hold"))
            require(
                m["status"] == status
                and (c is None or 0 <= c < z)
                and (up is None or c is not None and c + 3 <= up <= z)
                and (hold is None or up is not None and up <= hold <= z),
                "earlier hand readings",
            )
            if part == "train":
                key = f"{study}/{repeat}/{v}"
                used.add(key)
                require(
                    fixed["readings"][key][index] == {**m, "close": c, "rise": up, "hold": hold},
                    "prior training record",
                )
            names = {event.split("=", 1)[0] for event in t["milestones"].split()}
            target = labels[task] + "lifted" in names
            notes.append({**m, "task": task, "panel": part, "lifted": str(target)})
            if task == "assembly" and part == "validation" and hold is not None and not target:
                caps += int("piece_2_lifted" in names)
            group = groups[repeat, task, part, v]
            require(len(group) == index, "earlier starts in order")
            fault = t["outcome"] in FAULTS
            group.append(
                {
                    "seed": t["seed"],
                    "success": t["outcome"] == "success",
                    "fault": fault,
                    "grasped": labels[task] + "grasped" in names,
                    "lifted": target,
                    "rise": up is not None and not fault,
                    "hold": hold is not None and not fault,
                }
            )
        require(
            all(len(group) == SIZES[key[2]] for key, group in groups.items()), "earlier panel sizes"
        )
        confusion_counts(
            [r for r in confusions if r["study"] == study], notes, tasks, ("train", "validation")
        )
        compare_ties(
            groups,
            [c for c in fixed["choices"] if c["study"] == study],
            [r for r in choices if r["study"] == study],
            repeats,
            tasks,
            arms,
        )
    require(
        not evidence
        and set(fixed["readings"]) == used
        and len(fixed["choices"]) == 20
        and len(confusions) == 36
        and len(choices) == 60,
        "exhaustive earlier archive",
    )
    total_ties(choices, stats["choices"])
    return {
        "recordings": len(sensor_rows),
        "selection_cap_lift_in_false_positives": caps,
        "training_ties": stats["choices"],
    }


def cpu_sample(trials):
    """Choose one first exit and one first clean finish per version when available."""
    panel = [r for r in trials if r["task"] == "assembly" and r["stage"] in TRAIN]
    found = {}
    lost = 0
    for row in panel:
        if row["worker_error"] == "CandidateExited":
            group = "lost"
            lost += 1
        elif row["outcome"] not in FAULTS:
            group = "completed"
        else:
            continue
        key = (row["repeat"], row["version"], group)
        if key not in found or int(row["index"]) < int(found[key]["index"]):
            found[key] = row
    jobs = {}
    for (_, _, group), row in found.items():
        spec = {k: row[k] for k in ("stage", "version", "record", "outcome", "policy")}
        spec.update({k: int(row[k]) for k in ("repeat", "index", "seed", "steps")})
        spec["worker_error"] = row["worker_error"] or None
        spec["policy_seconds"] = float(row["policy_seconds"]) if row["policy_seconds"] else None
        jobs.setdefault(row["record"], {"group": group, **spec})
    return {"attempts": len(panel), "lost": lost, "jobs": list(jobs.values())}


def cpu_stats(jobs, cases, limit):
    require(len(jobs) == len(cases), "CPU sample size")
    stats = {}
    for chosen, r in zip(jobs, cases, strict=True):
        group = chosen["group"]
        matched, status = r["matched"], r["status"]
        ticks, frequency = r["ticks"], r["ticks_per_s"]
        require(
            all(r[k] == v for k, v in chosen.items())
            and type(matched) is int
            and 0 <= matched <= r["steps"]
            and type(r["returncode"]) is int
            and min(r["child_cpu_s"], r["wall_s"]) >= 0
            and status
            in {
                "finished",
                "exit",
                "one_more_reply",
                "invalid",
                "diverged",
                "timeout",
                "forced_stop",
            }
            and (status != "finished" or group == "completed" and matched == r["steps"])
            and (status != "one_more_reply" or group == "lost" and matched == r["steps"]),
            "CPU sample binding and actions",
        )
        require(
            type(frequency) is int
            and frequency > 0
            and len(ticks) == matched + 1 + (status == "one_more_reply")
            and all(type(t) is int and t >= 0 for t in ticks)
            and sorted(ticks) == ticks,
            "CPU readings at matching replies",
        )
    for name in ("completed", "lost"):
        rows = [r for r in cases if r["group"] == name]
        seconds = [r["ticks"][-1] / r["ticks_per_s"] for r in rows]
        stats[name] = {
            "n": len(rows),
            "status": dict(Counter(r["status"] for r in rows)),
            "last_cpu_min": min(seconds, default=None),
            "last_cpu_max": max(seconds, default=None),
            "exits_near_limit": sum(
                r["status"] == "exit"
                and 10 * abs(r["ticks"][-1] - limit * r["ticks_per_s"]) <= r["ticks_per_s"]
                for r in rows
            ),
        }
    return stats


def timing(home=HERE):
    choice = read(home / "receipts/runtime.json")
    data = read(home / "runtime.json")
    limit = read(home / "registration.json")["design"]["sandbox"]["cpu_seconds"]
    checks = {
        "code": home / "runtime.py",
        "plan": home / "RUNTIME_RU.md",
        "observer": home.parent / "discovery/runtime.py",
        "sampling": home.parent / "lessons/runtime.py",
    }
    require(
        choice["fork"] == digest(read(home / "receipts/fork.json"))
        and data["training"] == digest(choice)
        and data["test"] == digest(read(home / "receipts/test.json"))
        and choice["cpu_limit"] == limit
        and all(
            choice[k] == hashlib.sha256(path.read_bytes()).hexdigest() for k, path in checks.items()
        ),
        "CPU diagnostic inputs",
    )
    panel = cpu_sample(table(home / "results/trials.csv"))
    require(all(v == choice[k] for k, v in panel.items()), "first eligible training episodes")
    stats = cpu_stats(choice["jobs"], data["cases"], limit)
    require(stats == data["summary"], "CPU sample totals")
    return stats


TERMS = {
    "peg": ("depth", "y", "z"),
    "assembly": ("insert_xy", "cap_xy", "cap_z", "free_insert", "free_cap"),
}
COMBINATIONS = {
    "peg": {"lateral": (1, 2), "deep": (0,)},
    "assembly": {
        "insert": (0, 3),
        "insert_xy_cap": (0, 3, 1),
        "insert_z_cap": (0, 3, 2),
        "insert_free_cap": (0, 3, 4),
        "insert_cap_position": (0, 3, 1, 2),
        "insert_xy_free": (0, 3, 1, 4),
        "insert_z_free": (0, 3, 2, 4),
    },
}


def condition_flags(task, frame):
    """The input is signed metric excess in metres, then the two release indicators for D2."""
    require(
        len(frame) == len(TERMS[task])
        and all(type(x) is float and math.isfinite(x) for x in frame[:3]),
        "finite geometry",
    )
    if task == "peg":
        return tuple(v <= 0 for v in frame)
    require(all(type(v) is bool for v in frame[3:]), "two release flags")
    return (frame[0] < 0, frame[1] < 0, frame[2] < 0, frame[3], frame[4])


def checkpoint(task, milestones):
    if task == "peg":
        return milestones.get("lifted")
    t = milestones.get("piece_2_lifted")
    first = milestones.get("first_piece_assembled")
    lost = milestones.get("lost_insert")
    if t and first and first < t and (not lost or t < lost):
        return t
    return None


def condition_episode(trial, steps):
    """Retain the earliest step for each conjunction and least excess for a sole failure."""
    task = trial["task"]
    marks = {key: int(value) for key, value in (s.split("=") for s in trial["milestones"].split())}
    start = checkpoint(task, marks)
    require(
        len(steps) == int(trial["steps"]) and all(0 < t <= len(steps) for t in marks.values()),
        "measured trajectory length",
    )
    data = {
        name: trial[name]
        for name in (
            "repeat",
            "task",
            "arm",
            "index",
            "seed",
            "version",
            "record",
            "outcome",
            "steps",
        )
    }
    data["checkpoint"] = start
    # Fixed columns across tasks. Blank means absent or inapplicable.
    labels = dict.fromkeys(("success", *COMBINATIONS["peg"], *COMBINATIONS["assembly"]))
    for keys in TERMS.values():
        for i, k in enumerate(keys):
            labels["only_" + k] = None
            if i < 3:
                labels[k + "_mm"] = None
    sections = {"all": labels.copy(), "after": labels.copy()}
    first = lost = None
    for step, frame in enumerate(steps, 1):
        flags = condition_flags(task, frame)
        if task == "assembly":
            if flags[0] and flags[3]:
                if first is None:
                    first = step
            elif first and lost is None:
                lost = step
        fulfilled = all(flags)
        require(
            fulfilled == (step == len(steps) and trial["outcome"] == "success"),
            "native criterion at every step",
        )
        hits = [k for k, ids in COMBINATIONS[task].items() if all(flags[j] for j in ids)]
        if fulfilled:
            hits.append("success")
        for panel in ("all", "after") if start and step >= start else ("all",):
            part = sections[panel]
            for k in hits:
                if part[k] is None:
                    part[k] = step
            if flags.count(False) != 1:
                continue
            i = flags.index(False)
            key = TERMS[task][i]
            previous = part["only_" + key]
            if previous is None or (i < 3 and frame[i] < steps[previous - 1][i]):
                part["only_" + key] = step
                if i < 3:
                    part[key + "_mm"] = 1000 * frame[i]
    if task == "assembly":
        require(
            first == marks.get("first_piece_assembled") and lost == marks.get("lost_insert"),
            "first placement and first loss",
        )
    for section, detail in sections.items():
        data.update({section + "_" + name: value for name, value in detail.items()})
    return data


def condition_counts(rows):
    result = {}
    for task in TASKS:
        for arm in ARMS:
            for scope in ("all", "after"):
                selected = [
                    s
                    for s in rows
                    if s["task"] == task and s["arm"] == arm and (scope == "all" or s["checkpoint"])
                ]

                def count(key, group=selected, part=scope):
                    return sum(s[part + "_" + key] is not None for s in group)

                item = {
                    "n": len(selected),
                    "faults": sum(s["outcome"] in FAULTS for s in selected),
                    "success": count("success"),
                    **{k: count(k) for k in COMBINATIONS[task]},
                    "only": {k: count("only_" + k) for k in TERMS[task]},
                }
                mm = {}
                for k in TERMS[task][:3]:
                    deltas = [
                        s[scope + "_" + k + "_mm"]
                        for s in selected
                        if s[scope + "_" + k + "_mm"] is not None
                    ]
                    require(len(deltas) == item["only"][k], "sole distance problem")
                    mm[k] = median(deltas) if deltas else None
                item["median_mm"] = mm
                item["by_repeat"] = []
                for repeat in REPEATS:
                    group = [s for s in selected if int(s["repeat"]) == repeat]
                    item["by_repeat"].append(
                        {
                            "n": len(group),
                            "faults": sum(s["outcome"] in FAULTS for s in group),
                            "only": {k: count("only_" + k, group) for k in TERMS[task]},
                        }
                    )
                result[f"{task}/{arm}/{scope}"] = item
    return result


def condition_rows(trials, stream):
    for trial, line in zip(trials, stream, strict=True):
        sample = json.loads(line)
        require(sample["record"] == trial["record"], "same assignment for every measurement")
        yield condition_episode(trial, sample["values"])


def conditions(home=HERE, directory=None):
    out = directory or home / "conditions"
    meta = read(out / "summary.json")
    files = {
        "design": home / "CONDITIONS_RU.md",
        "observer": home / "conditions.py",
        "measurements": home / "check.py",
        "trials": home / "results/trials.csv",
        "observations": out / "margins.jsonl.xz",
        "episodes": out / "episodes.csv",
    }
    require(
        all(meta[k] == hashlib.sha256(path.read_bytes()).hexdigest() for k, path in files.items())
        and meta["test"] == digest(read(home / "receipts/test.json")),
        "condition records and score identity",
    )
    trials = [r for r in table(files["trials"]) if r["stage"] == "test"]
    require(
        len(trials) == len({t["record"] for t in trials}) == 1536
        and sum(int(t["steps"]) for t in trials) == meta["steps"],
        "all recorded test cases",
    )
    with lzma.open(files["observations"], "rb") as stream:
        values = list(condition_rows(trials, stream))
    for observation, row in zip(values, table(files["episodes"]), strict=True):
        require(
            row == {k: str(v) if v is not None else "" for k, v in observation.items()},
            "per-trial geometric summary",
        )
    timing = meta["timing"]
    require(
        timing["running"] is False and type(timing["partial"]) is bool and timing["active_s"] > 0,
        "duration for post-test observations",
    )
    summary = condition_counts(values)
    require(summary == meta["counts"], "simultaneous outcomes")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replays", action="store_true")
    parser.add_argument("--signals", action="store_true")
    parser.add_argument("--runtime", action="store_true")
    parser.add_argument("--archives", action="store_true")
    parser.add_argument("--conditions", action="store_true")
    args = parser.parse_args()
    result = verify()
    if args.replays:
        result["replays"] = replays()
    if args.signals:
        result["signals"] = signals()
    if args.runtime:
        result["runtime"] = timing()
    if args.archives:
        result["archives"] = earlier()
    if args.conditions:
        result["conditions"] = conditions()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
