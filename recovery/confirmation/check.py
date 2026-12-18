"""Standard-library audit and prespecified analysis for the four fixed programs."""

import csv
import hashlib
import json
import lzma
import math
import random
from collections import Counter
from pathlib import Path
from statistics import NormalDist

HERE = Path(__file__).resolve().parent
ROLES = ("parent", "subset", "full", "other")
FAULTS = {"policy_timeout", "policy_error", "invalid_action"}
GAP = "interrupted"
WIN = "success"
KNOWN = FAULTS | {WIN, "truncated", "step_limit", "terminated"}
N = 2048


def require(ok, label):
    if not ok:
        raise ValueError(f"Case check failed for {label}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(values):
    return sha(json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def read(path):
    item = json.loads(path.read_bytes())
    require(item.pop("checksum") == digest(item), path.name)
    return item


def wilson(k, n):
    """Descriptive interval in percent, conditional on observed starts at risk."""
    require(0 <= k <= n, "interval counts")
    if n == 0:
        return None
    z = NormalDist().inv_cdf(0.975)
    centre = k + z * z / 2
    radius = z * math.sqrt(k * (1 - k / n) + z * z / 4)
    return [
        0 if not k else 100 * (centre - radius) / (n + z * z),
        100 if k == n else 100 * (centre + radius) / (n + z * z),
    ]


def compare(before, after):
    """A retained win and a conversion from a fault are separate events."""
    totals = Counter()
    for a, b in zip(before, after, strict=True):
        x, y = a["outcome"], b["outcome"]
        require(x in KNOWN | {GAP} and y in KNOWN | {GAP}, "outcomes")
        totals["assigned"] += 1
        if GAP in (x, y):
            totals["incomplete"] += 1
            continue
        same = b["motion"] == a["motion"]
        prefix = b["prefix"] == a["motion"] and 0 < int(a["steps"]) < int(b["steps"])
        totals.update(
            observed=1,
            wins=int(y == WIN),
            faults=int(y in FAULTS),
            identical=int(same),
            original_wins=int(x == WIN),
            original_faults=int(x in FAULTS),
            original_key_errors=int(
                x == "policy_error" and a["exception"] == "KeyError" and a["line"] == "151"
            ),
        )
        if x == WIN:
            totals["kept" if y == WIN else "lost"] += 1
            totals["kept_identical"] += int(y == WIN and same)
        elif y == WIN:
            totals["gained"] += 1
        if x in FAULTS and y not in FAULTS:
            totals["cleared"] += 1
            totals["continued"] += int(prefix)
            totals["fault_to_win" if y == WIN else "fault_to_miss"] += 1
        if x not in FAULTS and y in FAULTS:
            totals["new_faults"] += 1
    keys = (
        "assigned",
        "observed",
        "incomplete",
        "wins",
        "faults",
        "identical",
        "original_wins",
        "original_faults",
        "original_key_errors",
        "kept",
        "lost",
        "kept_identical",
        "gained",
        "cleared",
        "new_faults",
        "continued",
        "fault_to_win",
        "fault_to_miss",
    )
    item = {k: totals[k] for k in keys}
    enough = not item["incomplete"] and item["original_wins"] and item["original_key_errors"]
    item["complete_repair"] = not (item["faults"] or item["lost"]) if enough else None
    for target, denominator in (
        ("faults", "observed"),
        ("kept", "original_wins"),
        ("fault_to_win", "original_faults"),
    ):
        item[target + "_wilson_95_pct"] = wilson(item[target], item[denominator])
    return item


def inputs(root):
    lock, receipt = read(root / "registration.json"), read(root / "assessment.json")
    prior = read(root.parent / "subsets" / "assessment.json")
    schedule = lock["schedule"]
    order = list(ROLES)
    random.Random(2026121815).shuffle(order)
    data = receipt["data"]
    require(
        lock["id"] == receipt["study"] == "peg-repair-case-v1"
        and receipt["stage"] == "test"
        and receipt["seal"]["summary"] == digest(data)
        and not receipt["seal"]["pending"]
        and lock["primary"] == "subset"
        and lock["slot"] == 170
        and lock["pair"] == 38
        and lock["exception"] == "KeyError"
        and lock["line"] == 151
        and lock["new_calls"] == 0
        and lock["masks"] == {"parent": 0, "subset": 1, "full": 15, "other": 11}
        and lock["positions"] == data["positions"] == 4 * N
        and schedule["order"] == order
        and schedule["seeds"] == {"layouts": 2026121814, "order": 2026121815}
        and schedule["scenes"] == data["scenes"]
        and len(set(data["scenes"])) == N
        and len(set(data["layouts"])) == len(data["layouts"]) == N
        and lock["original_assessment"] == digest(prior),
        "registered case and panel",
    )
    previous = prior["data"]["assignments"][37]
    original = read(root.parent / "registration.json")["plan"]
    transfer = read(root.parent / "transfer" / "assessment.json")["data"]
    require(
        previous["slot"] == 170
        and set(data["scenes"]).isdisjoint(
            original["survey"] + original["test"] + prior["data"]["scenes"] + transfer["scenes"]
        )
        and set(data["layouts"]).isdisjoint(prior["data"]["layouts"] + transfer["layouts"]),
        "separate panels",
    )
    for role, job in zip(order, data["jobs"], strict=True):
        raw = (root / "programs" / (role + ".py.txt")).read_bytes()
        policy = "candidate:" + sha(raw)
        label = role if role == "parent" else "context_" + role
        require(
            lock["policies"][role] == policy == previous["entries"][label]
            and job == {"slot": 170, "name": role, "policy": policy, "reason": ""},
            "unchanged program",
        )
    require(len(set(lock["policies"].values())) == 4, "four programs")
    return lock, receipt


def derive(directory, root=HERE):
    lock, receipt = inputs(root)
    data = receipt["data"]
    panels, matched = {}, {}
    totals = Counter()
    path = directory / "episodes.csv.xz"
    with lzma.open(path, "rt", newline="") as stream:
        rows = csv.DictReader(stream)
        for role in ROLES:
            values = panels[role] = []
            for i, (seed, layout) in enumerate(
                zip(data["scenes"], data["layouts"], strict=True), 1
            ):
                row = next(rows)
                require(
                    row["role"] == role
                    and int(row["scene"]) == seed
                    and int(row["index"]) == i
                    and row["policy"] == lock["policies"][role],
                    "assignment",
                )
                outcome = row["outcome"]
                values.append(row)
                if outcome == GAP:
                    require(
                        not any(row[k] for k in ("layout", "motion", "reset", "steps", "prefix")),
                        "gap",
                    )
                    totals["lost_attempts"] += 1
                    continue
                require(
                    row["layout"] == layout
                    and len(row["reset"]) == len(row["motion"]) == 64
                    and matched.setdefault(seed, row["reset"]) == row["reset"],
                    "matched starts",
                )
                n = int(row["steps"])
                require(0 <= n <= 100 and (not row["line"] or outcome == "policy_error"), "episode")
                totals.update(episodes=1, native=int(outcome == WIN), actions=n, state_hashes=n + 1)
        require(
            next(rows, None) is None and Counter(data["executions"]) == totals, "execution count"
        )
    for panel in panels.values():
        for a, b in zip(panels["parent"], panel, strict=True):
            if GAP in (a["outcome"], b["outcome"]):
                continue
            if int(b["steps"]) <= int(a["steps"]):
                require(b["prefix"] == b["motion"], "short prefix")
            else:
                require(len(b["prefix"]) == 64, "long prefix")
    summaries = {role: compare(panels["parent"], panel) for role, panel in panels.items()}
    return {
        "registration": digest(lock),
        "assessment": digest(receipt),
        "episodes_sha256": sha(path.read_bytes()),
        "cost": {"test": {k: data[k] for k in ("positions", "executions", "timing", "dispatch")}},
        "primary": summaries["subset"]["complete_repair"],
        "programs": summaries,
    }


def verify(directory=HERE / "results", root=HERE):
    result = derive(directory, root)
    require(result == json.loads((directory / "summary.json").read_bytes()), "case estimates")
    return result


if __name__ == "__main__":
    result = verify()
    print("Observed complete repair", result["primary"])
    for name, row in result["programs"].items():
        print(
            name, row["wins"], "wins,", row["faults"], "faults,", row["fault_to_win"], "conversions"
        )
