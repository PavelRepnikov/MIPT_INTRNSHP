"""Recount the published experiment using only the Python standard library.

No imports from the search engine, simulator or model client. Treat all generated
source as plain text. The archive audit additionally checks every physical trial.
"""

import argparse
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=HERE)
    args = parser.parse_args()
    scores = verify(args.home)
    print("Verified 60 request slots, 24 selections and 3,072 held-out assignments.")
    for key, values in scores.items():
        print(key, " ".join(f"{a}={v['success']}/128" for a, v in values.items()))


if __name__ == "__main__":
    main()
