"""Independent recount with the standard library. Run with python3 -I -S lessons/check.py."""

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, stdev

HERE = Path(__file__).resolve().parent
TASKS = ("peg", "assembly")
ARMS = ("report", "lesson")
REPEATS = (1, 2, 3)
TRAIN = ("prefix", "fork")
STAGES = (*TRAIN, "validation", "test")
ERRORS = {"interrupted", "policy_error", "policy_timeout", "invalid_action"}
ALLOWED = ERRORS | {"terminated", "step_limit", "truncated", "success"}
LENGTHS = {"train": 6, "validation": 16, "test": 128}


def require(ok, label):
    if not ok:
        raise ValueError(f"Unverified evidence ({label})")


def digest(item):
    raw = json.dumps(item, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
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
    if len(lines) > 1 and lines[0].lower() in {"```python", "```py", "```"} and lines[-1] == "```":
        lines = lines[1:-1]
    return "\n".join(lines) + "\n"


def policy(text, v):
    header = (
        f"V = {v}\nmem = {{}}\n__note = ()\ndef trace(*values):\n"
        "    global __note\n    __note = values\n"
    )
    return "candidate:" + hashlib.sha256((header + clean(text)).encode()).hexdigest()


def score(trials, n):
    outcomes = [x["result"] for x in trials]
    require(len(outcomes) == n and set(outcomes) <= ALLOWED, "complete outcome panel")
    return {
        "success": outcomes.count("success"),
        "fault": sum(x in ERRORS for x in outcomes),
        "n": n,
    }


def rank(trials, n):
    counts = score(trials, n)
    return counts["success"], -counts["fault"]


def lineage(task, arm):
    return [f"{task}-{'prefix' if i < 4 else arm}-{i:02d}" for i in range(1, 7)]


def recount(task, rows, validation):
    expected = set().union(*(lineage(task, arm) for arm in ARMS))
    require(expected == set(rows), "nine controller calls")
    train, ranks, policies = {}, {}, {}
    for name in sorted(rows, key=lambda x: int(x[-2:])):
        item = rows[name]
        key, arm, n = name.split("-")
        turn = int(n)
        require(
            (item["task"], item["arm"], item["turn"], item["name"]) == (key, arm, turn, name),
            "program ID",
        )
        prior = set(lineage(task, arm)[: turn - 1]) if turn > 2 else set()
        pool = [v for v in train if v.split(".")[0] in prior]
        best = max(pool, key=train.get, default=None)
        require(item["leader"] == best and set(item["shown"]) <= prior, "parent from training")
        require(bool(item["versions"]) != bool(item["problem"]), "empty programs")
        for i, v in enumerate(item["versions"]):
            label = f"{name}.{i}"
            require(i < 3 and v["v"] == i and v["name"] == label, "variant")
            policies[label] = policy(item["text"], i)
            require(v["policy"] == policies[label], "model source bytes")
            train[label] = (*rank(v["train"], 6), turn, -i)
            ranks[label] = (*rank(validation[label], 16), *train[label])
    require(set(policies) == set(validation), "full validation")
    selected = {}
    for arm in ARMS:
        pool = [n for n in policies if n.split(".")[0] in lineage(task, arm)]
        selected[arm] = max(pool, key=ranks.get, default=None)
    return policies, selected


def pairing(test):
    a, b = ARMS
    scores = {k: score(test["outcomes"][k], 128) for k in ARMS}
    require(scores == test["test_scores"], "test counts")
    for k in ARMS:
        if not test["selected"][k]:
            require(all(t["result"] == "interrupted" for t in test["outcomes"][k]), "empty choice")
    pairs = Counter(
        (x["result"] == "success", y["result"] == "success")
        for x, y in zip(test["outcomes"][a], test["outcomes"][b], strict=True)
    )
    gains, losses = pairs[False, True], pairs[True, False]
    return {
        "control": a,
        "intervention": b,
        "n": 128,
        "both": pairs[True, True],
        "neither": pairs[False, False],
        "gains": gains,
        "losses": losses,
        "difference_pp": round(100 * (gains - losses) / 128, 6),
    }


def statistics(values):
    require(len(values) == 3, "three repeat estimates")
    return {
        "difference_pp": [round(x, 6) for x in values],
        "mean_pp": round(mean(values), 6),
        "sd_pp": round(stdev(values), 6),
        "positive": sum(v > 0 for v in values),
        "negative": sum(v < 0 for v in values),
        "tied": values.count(0),
    }


def stage_rows(seal):
    data = seal["data"]
    if seal["stage"] in TRAIN:
        return {v["name"]: v["train"] for r in data["rows"].values() for v in r["versions"]}
    return data["validation" if seal["stage"] == "validation" else "outcomes"]


def bindings(seal, starts, index, policies):
    """Match the CSV rows and recompute the ordered hash of all assigned raw records."""
    summary = seal["summary"]
    stage = seal["stage"]
    prefix = seal["previous"]
    seen = {}
    total = interrupted = commands = 0
    for name, items in stage_rows(seal).items():
        version = seal["data"]["selected"][name] if stage == "test" else name
        pid = policies[version] if version else ""
        records = []
        for j, (seed, item, row) in enumerate(
            zip(starts, items, index.pop((stage, name)), strict=True)
        ):
            record, steps = row["record"], int(row["steps"])
            require(
                (int(row["index"]), int(row["seed"]), row["version"], row["policy"], row["outcome"])
                == (j, seed, version or "", pid, item["result"])
                and item.get("steps", steps) == steps,
                "assignment matches sealed decision",
            )
            if not pid:
                require(not record and not steps and row["first_use"] == "False", "no episode")
                continue
            require(re.fullmatch(r"[a-f0-9]{64}", record), "episode SHA256")
            records.append(record)
            total += 1
            key = pid, seed
            first = key not in seen
            require(row["first_use"] == str(first), "deduplication")
            value = record, steps, item["result"], row["motion_sha256"]
            require(seen.setdefault(key, value) == value, "reused episode")
            if first:
                commands += steps
                interrupted += item["result"] == "interrupted"
        if pid:
            prefix = digest([prefix, name, pid, records])
    require(
        (total, len(seen), commands, interrupted, prefix)
        == tuple(
            summary[k]
            for k in ("assigned", "distinct", "commands", "interrupted", "episodes_digest")
        ),
        "CSV to simulation journal",
    )


def apart_from_source(req, block):
    """Keep the text on each side so moving the source block cannot pass unnoticed."""
    messages = req["body"]["messages"]
    require([m["role"] for m in messages] == ["system", "user"], "two messages")
    text = messages[-1]["content"]
    require(bool(block) and text.count(block) == 1, "one copy of the assigned evidence")
    return {
        "body": {
            **req["body"],
            "messages": [messages[0], {**messages[-1], "content": text.split(block)}],
        },
        "tokens": req["input_estimate"],
    }


def calls(design, files, programs):
    memory = files["memory.json"]
    editors = iter(memory["calls"])
    ledger = design["ledger"]
    first = {}
    require(len(ledger) == len(set(ledger)) == design["request_cap"] == 60, "reservations")
    require(
        {p.removesuffix("/request.json") for p in files if p.endswith("/request.json")}
        == set(ledger),
        "call set",
    )
    totals = {
        "reservations": 60,
        "replies": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "input_mismatches": 0,
    }
    for path in ledger:
        role, part, _, slot = path.split("/")
        i = int(part[-2:])
        req, reply = (files[f"{path}/{label}.json"] for label in ("request", "response"))
        require(req["slot"] == slot and digest(req) == reply["request"], "request binding")
        require(0 < req["input_estimate"] <= 24000, "input budget")
        body = req["body"]
        require(
            body["model"] == design["model"]
            and body["temperature"] == 0.6
            and body["thinking"] == {"type": "disabled"}
            and body["max_tokens"] == (3072 if role == "memory" else 6144),
            "fixed provider settings",
        )
        gen = reply["generation"]
        if gen:
            totals["replies"] += 1
            totals["input_mismatches"] += gen["input_tokens"] != req["input_estimate"]
            for field in ("input_tokens", "output_tokens"):
                totals[field] += gen[field]
        usage = {k: v for k, v in gen.items() if k != "source"} if gen else None
        if role == "memory":
            entry = next(editors)
            require(
                (entry["role"], entry["repeat"], entry["reply"], entry["usage"])
                == (slot, i, digest(reply), usage),
                "two editors per repeat",
            )
            continue
        row = programs.pop((i, slot))
        require(
            (row["response"], row["shown"], row["leader"], row["usage"])
            == (digest(reply), req["shown"], req["leader"], usage),
            "search transcript",
        )
        require(row["text"] == (clean(gen["source"]) if gen else ""), "unmodified model response")
        if row["arm"] == "prefix":
            require("memory" not in req and "reuse" not in row, "common history")
        else:
            views = memory["repeats"][i - 1]["views"]
            block = views["text"][row["arm"]]
            require(
                req["memory"] == {"digest": digest(block), "tokens": views["tokens"]},
                "assigned source view",
            )
            masked = apart_from_source(req, block)
            if row["turn"] == 4:
                first[i, row["task"], row["arm"]] = masked
    require(len(first) == 12, "first requests in both arms")
    for i in REPEATS:
        for task in TASKS:
            require(
                first[i, task, "lesson"] == first[i, task, "report"],
                "identical first continuation outside the evidence block",
            )
    require(not programs and next(editors, None) is None, "complete transcript")
    return totals


def verify(home=HERE):
    out = home / "results"
    summary = read(out / "summary.json")
    for name in (
        "calls.csv",
        "trials.csv",
        "pairs.csv",
        "transfer.csv",
        "milestones.csv",
        "programs.csv",
        "learning.csv",
        "journal.json",
    ):
        require(
            hashlib.sha256((out / name).read_bytes()).hexdigest() == summary["files"][name], name
        )
    require(digest(read(home / "probe.json")) == summary["probe"], "switch probe file")
    receipts = home / "receipts"
    choices = read(receipts / "choices.json")
    chosen = {(x["repeat"], x["task"], x["arm"]): x for x in choices["choices"]}
    require(len(chosen) == len(choices["choices"]) == 12, "twelve choices")
    lock = read(home / "registration.json")
    design = lock["design"]
    data = read(out / "journal.json")
    require(data["registration"] == digest(lock), "protocol")
    f = data["files"]
    require(f["manifest.json"] == {"registration": digest(lock), **design}, "study")
    memory = read(receipts / "memory.json")
    require(
        f["memory.json"] == memory and memory["previous"] == digest(f["manifest.json"]), "memory"
    )
    meta = f["search/manifest.json"]
    require(
        meta
        == {
            **design["search"],
            "registration": digest(lock),
            "memory": digest(memory),
            "order": design["order"],
        },
        "search",
    )
    head = digest(meta)
    heads = {}
    bases = {i: f"search/repeat-{i:02d}" for i in REPEATS}
    for i, folder in bases.items():
        local = f[folder + "/manifest.json"]
        require(
            local["study"] == head and local["repeat"] == i and local["panels"] == meta["panels"],
            "same panels",
        )
        heads[i] = digest(local)

    ledgers = defaultdict(lambda: defaultdict(list))
    for row in table(out / "trials.csv"):
        key = int(row["repeat"]), row["task"]
        ledgers[key][row["stage"], row["assignment"]].append(row)
    programs = {}
    contrasts = {}
    totals = {a: Counter() for a in ARMS}
    for phase in ("fork", "validation", "test"):
        mark = read(receipts / (phase + ".json"))
        require(f[f"search/{phase}.json"] == mark and mark["previous"] == head, "published order")
        layouts = {}
        for i, folder in bases.items():
            for stage in TRAIN if phase == "fork" else (phase,):
                for task in TASKS:
                    path = f"{folder}/{stage}/{task}/"
                    seal = f[path + "seal.json"]
                    require(
                        (seal["stage"], seal["task"], seal["previous"], seal["timing"])
                        == (stage, task, heads[i], f[path + "timing.json"]),
                        "local decision chain",
                    )
                    heads[i] = digest(seal)
                    for seed, value in seal["summary"]["layouts"].items():
                        key = f"{stage}/{task}/{seed}"
                        require(layouts.setdefault(key, value) == value, "physical starts")
            if phase == "test":
                report = f[folder + "/summary.json"]
                require(report["final"] == heads[i], "test panel binding")
                heads[i] = digest(report)
        require(
            mark
            == {
                "phase": phase,
                "previous": head,
                "decisions": list(heads.values()),
                "layouts": digest(layouts),
            },
            "all repeats complete",
        )
        head = digest(mark)
        if phase == "validation":
            require(choices["validation"] == head, "decision receipt")
    require(summary["test"] == head == f["search/summary.json"]["final"], "final receipt")
    for i, folder in bases.items():
        report = f[folder + "/summary.json"]
        for task in TASKS:
            panels = meta["panels"][task]
            require(
                {k: len(v) for k, v in panels.items()} == LENGTHS
                and len(set().union(*panels.values())) == sum(LENGTHS.values()),
                "disjoint scenes",
            )
            seals = {s: f[f"{folder}/{s}/{task}/seal.json"] for s in STAGES}
            validation, test = (seals[s]["data"] for s in STAGES[2:])
            rows = {k: r for s in TRAIN for k, r in seals[s]["data"]["rows"].items()}
            programs.update({(i, k): r for k, r in rows.items()})
            policies, selected = recount(task, rows, validation["validation"])
            require(
                selected == validation["selected"] == test["selected"] == report["selected"][task],
                "selection before test",
            )
            for arm, winner in selected.items():
                item = chosen[i, task, arm]
                require(
                    item["version"] == winner and item["policy"] == policies.get(winner),
                    "frozen controller",
                )
                totals[arm].update(score(test["outcomes"][arm], 128))
            for stage, seal in seals.items():
                starts = panels["train" if stage in TRAIN else stage]
                bindings(seal, starts, ledgers[i, task], policies)
            require(not ledgers.pop((i, task)), "no extra trials")
            counts = pairing(test)
            require(counts == report["paired"][task], "held-out comparison")
            contrasts[i, task] = 100 * (counts["gains"] - counts["losses"]) / 128
    require(not ledgers, "no unregistered trials")
    usage = calls(design, f, programs)
    require(usage == f["result.json"]["usage"], "call budget")
    primary = {task: statistics([contrasts[i, task] for i in REPEATS]) for task in TASKS}
    primary["mean"] = statistics([mean(contrasts[i, task] for task in TASKS) for i in REPEATS])
    require(
        primary
        == f["result.json"]["paired"]
        == f["search/summary.json"]["paired"]
        == summary["primary"]
        and f["result.json"]["receipt"] == digest(f["search/summary.json"]),
        "equal-weight estimates",
    )
    arms = {k: {"wins": v["success"], "faults": v["fault"], "n": v["n"]} for k, v in totals.items()}
    require(arms == summary["arms"], "total observed wins")
    return {"usage": usage, "arms": arms, "paired": primary}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
