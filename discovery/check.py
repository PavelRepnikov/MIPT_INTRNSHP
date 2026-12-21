"""Recount the published experiment using only the Python standard library.

No imports from the search engine, simulator or model client. Treat all generated
source as plain text. The archive audit additionally checks every physical trial.
"""

import argparse
import csv
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGES = ("prefix", "fork", "validation", "test")
TASKS = ("peg", "kits", "assembly", "hang")
ARMS = ("initial", "prefix", "local", "transfer", "local_v0", "transfer_v0")
MISTAKES = {"policy_error", "invalid_action", "policy_timeout", "interrupted"}
ALLOWED = MISTAKES | {"step_limit", "success", "terminated", "truncated"}


def require(ok, field):
    if not ok:
        raise ValueError(f"Unverified discovery evidence ({field})")


def digest(data):
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def read(path):
    item = json.loads(path.read_bytes())
    require(item.pop("checksum", None) == digest(item), path.name)
    return item


def lineage(task, choice):
    arm = choice.removesuffix("_v0")
    count = {"initial": 2, "prefix": 5, "local": 10, "transfer": 10}[arm]
    return [f"{task}-{'prefix' if turn <= 5 else arm}-{turn:02d}" for turn in range(1, count + 1)]


def score(trials, n):
    values = [t["result"] for t in trials]
    require(len(values) == n and all(v in ALLOWED for v in values), "trial panel")
    return {"success": values.count("success"), "fault": sum(v in MISTAKES for v in values), "n": n}


def rank(trials, n):
    data = score(trials, n)
    return data["success"], -data["fault"]


def source(text, v):
    """Independently reproduce the sole non-model prefix."""
    return (
        "V = " + str(v) + "\nmem = {}\n__note = ()\ndef trace(*values):\n"
        "    global __note\n    __note = values\n" + text
    ).encode()


def clean(raw):
    lines = raw.strip().splitlines()
    if len(lines) > 1 and lines[0].lower() in {"```", "```python", "```py"} and lines[-1] == "```":
        lines = lines[1:-1]
    return "\n".join(lines) + "\n"


def recount(task, rows, val, test):
    names = set(lineage(task, "local") + lineage(task, "transfer"))
    require(names == set(rows), "each family exactly once")
    ranks = {}
    for name, row in rows.items():
        key, arm, turn = name.split("-")
        require(
            (row["name"], row["task"], row["arm"], row["turn"]) == (name, key, arm, int(turn)),
            "experiment ID",
        )
        require(bool(row["problem"]) == (not row["versions"]), "rejected family")
        prior = lineage(task, arm)[: int(turn) - 1]
        if int(turn) <= 2:
            require(row["leader"] is None and not row["shown"], "blank start")
        else:
            active = [
                ((*rank(v["train"], 6), rows[n]["turn"], -v["v"]), v["name"])
                for n in prior
                for v in rows[n]["versions"]
            ]
            leader = max(active)[1] if active else None
            require(
                row["leader"] == leader and set(row["shown"]) <= set(prior),
                "training-only selection",
            )
        for idx, v in enumerate(row["versions"]):
            ident = f"{name}.{idx}"
            require(idx == v["v"] and v["name"] == ident and idx < 3, "version ID")
            expected = "candidate:" + hashlib.sha256(source(row["text"], idx)).hexdigest()
            require(v["policy"] == expected, "original source")
            ranks[ident] = (
                *rank(val["outcomes"][ident], 16),
                *rank(v["train"], 6),
                int(turn),
                -idx,
            )
    require(set(ranks) == set(val["outcomes"]), "all versions assessed")
    require(set(test["outcomes"]) == set(ARMS), "all controls reported")
    choices = {}
    for arm in ARMS:
        eligible = [
            n
            for n in ranks
            if n.split(".")[0] in lineage(task, arm)
            and (not arm.endswith("_v0") or n.endswith(".0"))
        ]
        choices[arm] = max(eligible, key=ranks.get, default=None)
    require(choices == val["selected"] == test["selected"], "independent selection")
    policy_trials = {}
    scores = {}
    for arm, winner in choices.items():
        outcomes = test["outcomes"][arm]
        scores[arm] = score(outcomes, 128)
        if winner is None:
            require(scores[arm]["fault"] == 128, "empty pool")
            continue
        name, v = winner.rsplit(".", 1)
        pid = rows[name]["versions"][int(v)]["policy"]
        require(policy_trials.setdefault(pid, outcomes) == outcomes, "same policy same starts")
    require(scores == test["test_scores"], "test successes")
    return scores


def verify(home=HERE):
    registration = read(home / "registration.json")
    plan = registration["plan"]
    require(
        plan["max_requests"] == 60 and len(set(plan["slots"])) == len(plan["slots"]) == 60, "budget"
    )
    record = read(home / "results" / "journal.json")
    parent = digest(registration)
    seals = {}
    for stage in STAGES:
        receipt = read(home / (stage + ".json"))
        require(
            (receipt["id"], receipt["stage"], receipt["previous"])
            == (registration["id"], stage, parent),
            "stage order",
        )
        parent = digest(receipt)
        seals[stage] = receipt["tasks"]
        for k in TASKS:
            item = record["decisions"][stage][k]
            require(digest(item) == seals[stage][k]["decision_digest"], "published decision")
    require(parent == record["receipt"], "journal assessment")
    require(set(record["calls"]) == set(plan["slots"]), "all model requests")
    totals = {}
    for key in TASKS:
        rows = {}
        for stage in ("prefix", "fork"):
            items = record["decisions"][stage][key]["rows"]
            require(len(items) == (5 if stage == "prefix" else 10), "fork budget")
            usage = []
            for name, row in items.items():
                call = record["calls"][name]
                req = call["request"]
                reply = call["response"]
                require(
                    req["slot"] == name
                    and digest(req) == reply["request"]
                    and digest(reply) == row["response"],
                    "model transcript",
                )
                require(
                    req["leader"] == row["leader"] and req["shown"] == row["shown"],
                    "prompt history",
                )
                gen = reply["generation"]
                if gen is None:
                    require(row["usage"] is None and not row["text"], "missing generation")
                else:
                    require(clean(gen["source"]) == row["text"], "unmodified generated source")
                    require(
                        row["usage"] == {k: v for k, v in gen.items() if k != "source"},
                        "model metadata",
                    )
                    usage.append(gen)
                if row["turn"] <= 2:
                    require(
                        digest(req["body"]) == registration["initial_prompts"][key],
                        "independent prompt",
                    )
            seal = seals[stage][key]
            require((seal["requests"], seal["replies"]) == (len(items), len(usage)), "calls")
            for metric in ("input_tokens", "output_tokens"):
                require(sum(g[metric] for g in usage) == seal[metric], "usage")
            rows.update(items)
        val, test = [record["decisions"][s][key] for s in ("validation", "test")]
        scores = recount(key, rows, val, test)
        require(
            val["selected"] == seals["validation"][key]["selected"]
            and scores == seals["test"][key]["test_scores"],
            "results agree with published receipts",
        )
        totals[key] = scores
    return totals


def read_table(path):
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def replay_jobs(home):
    """Reconstruct the physical and controller panels independently from the CSV."""
    plan = read(home / "registration.json")["plan"]
    decisions = read(home / "results/journal.json")["decisions"]
    panel, repeats = {}, {}
    for r in read_table(home / "results/trials.csv"):
        task, phase, label = r["task"], r["stage"], r["assignment"]
        i = int(r["index"])
        block = decisions[phase][task]
        split = "train" if phase in ("prefix", "fork") else phase
        seeds = plan["layouts"][task][split]
        require(0 <= i < len(seeds) and int(r["seed"]) == seeds[i], "replay layout")
        selected = block["selected"][label] if phase == "test" else label
        if not selected:
            require(not r["record"] and not r["version"], "absent selection")
            continue
        family, variant = selected.rsplit(".", 1)
        history = "prefix" if "-prefix-" in family else "fork"
        v = decisions[history][task]["rows"][family]["versions"][int(variant)]
        outcomes = v["train"] if split == "train" else block["outcomes"][label]
        require(
            (r["version"], r["policy"], r["outcome"])
            == (selected, v["policy"], outcomes[i]["result"]),
            "replay identity",
        )
        key = r["record"]
        job = {k: r[k] for k in ("task", "stage", "policy", "record", "outcome")}
        job.update(seed=seeds[i], steps=int(r["steps"]))
        require(key and panel.setdefault(key, job) == job, "one trajectory per record")
        primary = phase == "test" and label in ("local", "transfer")
        if primary or job["outcome"] == "success":
            case = {**job, "version": selected, "index": i, "primary": ""}
            shared = repeats.setdefault(key, case)
            if primary:
                require(not shared["primary"], "distinct primary records")
                shared["primary"] = label
    return list(panel.values()), repeats


def check_physics(home, panel):
    audit = read(home / "physics.json")
    ref = read(home / "reference.json")
    require(audit["reference"] == digest(ref), "paired reference")
    groups = dict(audit["groups"])
    for stage in STAGES:
        receipt = read(home / (stage + ".json"))
        for task in TASKS:
            cases = [r for r in panel if r["stage"] == stage and r["task"] == task]
            row = groups.pop(stage + "/" + task)
            sealed = receipt["tasks"][task]
            n = len(cases)
            steps = sum(r["steps"] for r in cases)
            faults = sum(r["outcome"] in MISTAKES for r in cases)
            require(
                (n, steps, faults) == (sealed["distinct"], sealed["commands"], sealed["faults"])
                and row
                == {
                    "records": n,
                    "actions": steps,
                    "states": n + steps,
                    "success": sum(r["outcome"] == "success" for r in cases),
                    "fault_prefixes": faults,
                    "jobs": digest(cases),
                },
                "replay coverage",
            )
    reference = groups.pop("reference/peg")
    require(
        not groups
        and ref["test"] == audit["test"] == digest(read(home / "test.json"))
        and reference["records"] == ref["n"] == len(ref["seeds"])
        and reference["success"] == ref["wins"] == ref["status"].count("S")
        and reference["actions"] == ref["commands"]
        and reference["states"] == ref["n"] + ref["commands"]
        and reference["fault_prefixes"] == ref["faults"],
        "reference coverage",
    )
    return audit


def summarize_repeats(rows):
    return {
        "records": len(rows),
        "matched": sum(r["match"] == "True" for r in rows),
        "same_success": sum(
            (r["outcome"] == "success") == (r["repeat_outcome"] == "success") for r in rows
        ),
        "same_outcome": sum(r["outcome"] == r["repeat_outcome"] for r in rows),
        "commands": sum(int(r["steps"]) for r in rows),
        "repeat_commands": sum(int(r["repeat_steps"]) for r in rows),
        "rounded_resets": sum(int(r["rounded_channels"]) > 0 for r in rows),
    }


def check_difference(row, *, states=False):
    """Include the reset in state indices. A missing suffix differs at the first missing item."""
    field, index = (
        ("state_hashes", "first_state_difference")
        if states
        else ("actions", "first_action_difference")
    )
    a, b = int(row["steps"]), int(row["repeat_steps"])
    require(min(a, b) >= 0, "valid command counts")
    i = row[index]
    changed = field in row["differences"].split()
    require(bool(i) == changed, "first difference agrees with the changed fields")
    if not changed:
        require(a == b, "identical sequences have the same length")
        return
    common = min(a, b) + int(states)
    require(0 <= int(i) < common or (a != b and int(i) == common), "first difference index")


def check_replays(home=HERE):
    """Check coverage and agreement from the review package, without re-running physics."""
    panel, repeats = replay_jobs(home)
    physical = check_physics(home, panel)
    report = read(home / "closed_loop.json")
    require(
        physical["test"] == report["test"] and report["jobs"] == digest(list(repeats.values())),
        "controller panel",
    )
    rows = read_table(home / "results/closed_loop.csv")
    for r in rows:
        job = repeats.pop(r["record"], None)
        require(job and all(str(v) == r[k] for k, v in job.items()), "controller identity")
        check_difference(r)
        check_difference(r, states=True)
        require(
            r["same_success"]
            == str((r["outcome"] == "success") == (r["repeat_outcome"] == "success"))
            and r["repeat_outcome"] in ALLOWED
            and r["match"] == str(not r["differences"])
            and (
                r["differences"]
                or (
                    r["steps"] == r["repeat_steps"]
                    and r["outcome"] == r["repeat_outcome"]
                    and not r["first_action_difference"]
                    and not r["first_state_difference"]
                )
            ),
            "trajectory agreement",
        )
    primary = [r for r in rows if r["primary"]]
    wins = [r for r in rows if r["outcome"] == "success"]
    require(
        not repeats
        and len(primary) == 1024
        and len(wins) == 62
        and report["all"] == summarize_repeats(rows)
        and report["primary"] == summarize_repeats(primary)
        and report["wins"] == summarize_repeats(wins),
        "all repeated records",
    )
    for task in TASKS:
        for arm in ("local", "transfer"):
            subset = [r for r in primary if r["task"] == task and r["primary"] == arm]
            require(
                len(subset) == 128
                and report["by_arm"][task + "/" + arm] == summarize_repeats(subset),
                "primary panel by arm",
            )
    return physical, report, rows


def by_task(physical, rows):
    """Aggregate the two audits separately, keeping all reference starts in the first."""
    groups = physical["groups"]
    result = {}
    for task in TASKS:
        recorded = [v for k, v in groups.items() if k.endswith("/" + task)]
        result[task] = {
            "recorded": {
                k: sum(v[k] for v in recorded)
                for k in ("records", "actions", "states", "success", "fault_prefixes")
            },
            "standalone": summarize_repeats([r for r in rows if r["task"] == task]),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=HERE)
    parser.add_argument("--replays", action="store_true", help="Recount both replay panels")
    args = parser.parse_args()
    scores = verify(args.home)
    print("Verified 60 request slots, 24 selections and 3,072 held-out assignments.")
    for key, values in scores.items():
        print(key, " ".join(f"{a}={v['success']}/128" for a, v in values.items()))
    if args.replays:
        for path in ("physics.json", "closed_loop.json", "results/closed_loop.csv"):
            if not (args.home / path).is_file():
                parser.error(f"Recounting the extra checks requires the published {path}")
        physical, report, rows = check_replays(args.home)
        n = sum(g["records"] for g in physical["groups"].values())
        print(f"Recorded-command coverage {n:,} episodes including the reference.")
        s = report["all"]
        print(
            f"Repeated source {s['matched']}/{s['records']} exact, {s['same_success']} same success flag."
        )
        for task, counts in by_task(physical, rows).items():
            saved, live = counts["recorded"], counts["standalone"]
            print(
                task,
                f"{saved['states']:,} states after resets and commands,",
                f"{live['matched']}/{live['records']} controller runs matched.",
            )
        for r in rows:
            if r["match"] != "True":
                print(
                    r["version"],
                    "index",
                    r["index"],
                    r["steps"],
                    "->",
                    r["repeat_steps"],
                    r["differences"],
                )


if __name__ == "__main__":
    main()
