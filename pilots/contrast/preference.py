"""Freeze and audit within-reply tie breaks using training data alone. No simulation."""

import argparse
import csv
import io
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__" and not __package__:
    sys.path.append(str(HERE.parent))

from contrast import check as verify

RULES = ("L", "S", "H")
METRICS = ("success", "fault", "lift", "next", "L")
N = verify.SIZES["validation"]


def training(v):
    wins, minus_faults = verify.score(v["train"], "fork")
    counts = dict.fromkeys(RULES, 0)
    for trial, m in zip(v["train"], v["signals"], strict=True):
        if trial["result"] in verify.FAULTS:
            continue
        counts["H"] += int(m["hold"] is not None)
        r = m["self"]
        if r["effect"] == 1:
            verify.require(r["run_at"] < r["effect_at"], "ordered evidence")
            counts["L"] += 1
            counts["S"] += int(r["witness_at"] > r["run_at"])
    return {"success": wins, "fault": -minus_faults, "v": v["v"], **counts}


def choose(versions):
    scores = {v["name"]: training(v) for v in versions}

    def pick(metric):
        def rank(k):
            s = scores[k]
            return s["success"], -s["fault"], s.get(metric, 0), -s["v"]

        return max(scores, key=rank, default=None)

    return {"scores": scores, "base": pick(None), **{m: pick(m) for m in RULES}}


def decisions(home, journal=None):
    lock, _ = verify.design(home)
    d = lock["design"]
    receipt = verify.read(home / "receipts/fork.json")
    verify.require(receipt["previous"] == verify.digest(lock), "training chain")
    if journal is None:
        root = home.parent / "runs" / d["study"]
        verify.require(verify.read(root / "fork.json") == receipt, "published training")
        for stage in ("validation", "test"):
            verify.require(
                not any(root.glob("case-*/repeat-*/" + stage))
                and not (root / f"{stage}.json").exists()
                and not (home / "receipts" / f"{stage}.json").exists(),
                "unopened " + stage,
            )
    history = {}
    for p in d["order"]:
        u = d["units"][p]
        seal = (
            verify.stamp(journal, p, u, "fork")
            if journal is not None
            else verify.read(root / p / "fork" / u["task"] / "seal.json")
        )
        verify.require(verify.digest(seal) == receipt["seals"][p], "training only")
        history[p] = seal["data"]["rows"]

    slots = []
    for i, folder in enumerate(d["ledger"], 1):
        p, name = folder.split("/requests/")
        row = history[p][name]
        slots.append(
            {
                "slot": i,
                "unit": p,
                "task": d["units"][p]["task"],
                "name": name,
                "arm": row["arm"],
                **choose(row["versions"]),
            }
        )
    return {"fork": verify.digest(receipt), "slots": slots}


def flags(t):
    fault = int(t["fault"])
    return {
        **{k: int(t[k]) for k in METRICS[:-1]},
        "L": int(not fault and t["effect"] == "1"),
    }


def compare(a, b):
    verify.require(len(a) == len(b) == N, "complete comparison")
    verify.require([r["seed"] for r in a] == [r["seed"] for r in b], "matched starts")
    pairs = [(flags(x), flags(y)) for x, y in zip(a, b, strict=True)]
    out = {}
    for k in METRICS:
        out[k + "_base"] = sum(x[k] for x, _ in pairs)
        out[k + "_alternative"] = sum(y[k] for _, y in pairs)
        out[k + "_plus"] = sum(y[k] > x[k] for x, y in pairs)
        out[k + "_minus"] = sum(y[k] < x[k] for x, y in pairs)
    return out


def evaluate(slots, trials, units):
    groups = defaultdict(list)
    for t in trials:
        if t["stage"] == "validation":
            groups[t["unit"], t["version"]].append(t)
    keys = {(s["unit"], v) for s in slots for v in s["scores"]}
    verify.require(groups.keys() == keys, "all and only eligible programs")
    for (p, _), runs in groups.items():
        starts = [int(x["seed"]) for x in runs]
        verify.require(starts == units[p]["panels"]["validation"], "validation order")

    empty = {
        k + suffix: 0 for k in METRICS for suffix in ("_base", "_alternative", "_plus", "_minus")
    }
    for s in slots:
        unit, a = s["unit"], s["base"]
        for rule in RULES:
            b = s[rule]
            verify.require((a is None) == (b is None) == (not s["scores"]), "matched eligibility")
            results = compare(groups[unit, a], groups[unit, b]) if a else empty
            yield {
                **{k: s[k] for k in ("slot", "unit", "task", "name", "arm")},
                "rule": rule,
                "base": a,
                "alternative": b,
                "changed": int(a != b),
                "missing": N if a is None else 0,
                "n": N,
                **results,
            }


def aggregate(rows):
    for rule in RULES:
        group = [r for r in rows if r["rule"] == rule]
        for col, names in (("all", ("all",)), ("task", ("peg", "assembly")), ("arm", verify.ARMS)):
            for name in names:
                sub = [r for r in group if name == "all" or r[col] == name]
                counts = {
                    k: sum(r[k] for r in sub)
                    for k, v in group[0].items()
                    if type(v) is int and k != "slot"
                }
                yield {"rule": rule, "group": col, "name": name, "slots": len(sub), **counts}


def output(path, rows, save):
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    raw = buf.getvalue().encode("utf-8")
    if save and not path.exists():
        with path.open("xb") as f:
            f.write(raw)
    verify.require(raw == path.read_bytes(), "same " + path.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--save", action="store_true")
    args = parser.parse_args()
    path = HERE / "preference.json"
    if args.freeze:
        plan = decisions(HERE)
        with path.open("x", encoding="utf-8") as f:
            json.dump({**plan, "checksum": verify.digest(plan)}, f, indent=2)
            f.write("\n")
        print("Training only", verify.digest(plan), len(plan["slots"]))
        return
    folder = HERE / "results"
    files = verify.read(folder / "journal.json")["files"]
    plan = decisions(HERE, files)
    verify.require(plan == verify.read(path), "unchanged decisions")
    units = verify.design(HERE)[0]["design"]["units"]
    rows = list(evaluate(plan["slots"], verify.table(folder / "trials.csv"), units))
    totals = list(aggregate(rows))
    output(folder / "preference.csv", rows, args.save)
    output(folder / "preference_totals.csv", totals, args.save)
    for row in totals:
        if row["group"] == "all":
            print(row)


if __name__ == "__main__":
    main()
