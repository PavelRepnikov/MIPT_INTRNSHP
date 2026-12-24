"""Views of challenge wins, opportunity costs and paired deployments for the review."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from statistics import median

from . import check, planning
from .scoring import FAULTS, PRESENT, WIN, require
from .sourcecheck import HERE, compressed, digest, read


def assessed(base):
    """Expand identical physical runs to logical roles, grouping within a parent."""
    if base == HERE:
        groups = read(base / "deployment.json")["data"]["assignments"]
        labels = planning.LABELS
    else:
        d = read(base / "registration.json")
        labels = d["roles"]
        groups = [
            {
                "slot": d["slot"],
                "entries": d["policies"],
                "programs": [{"policy": p, "name": k} for k, p in d["policies"].items()],
            }
        ]
    values = defaultdict(list)
    for r in check.table(base / "results" / "test.csv.xz"):
        values[int(r["slot"]), r["role"]].append(check.row(r))
    for group in groups:
        yield group["slot"], check.panels(group, labels, values)


def tags(base):
    return {
        int(r["scene"]): check.stratum(int(r["target"]), int(r["square"]))
        for r in check.table(base / "results" / "frames.csv.xz")
    }


def opportunities(series, flags):
    out = Counter()
    for seq in series:
        shape = Counter()
        for r in seq:
            if r["outcome"] == WIN:
                shape["present" if flags[r["scene"]] in PRESENT else "missing"] += 1
        out.update(shape)
        out["parents"] += 1
        out["with_win"] += bool(shape)
        out["only_present"] += bool(shape["present"] and not shape["missing"])
        out["any_missing"] += bool(shape["missing"])
    keys = ("parents", "with_win", "only_present", "any_missing", "present", "missing")
    return {k: out[k] for k in keys}


def curve(parents, decisions, calls):
    """Diagnostic selection after every prefix. Never use a test outcome for this curve."""
    data = []
    for rule in planning.RULES:
        arm = "focused" if rule == "focused" else "open"
        for k in range(planning.ROUNDS + 1):
            counts = Counter()
            for decision in decisions:
                slot = decision["slot"]
                before = parents[slot]
                offered = decision["proposals"]
                masked = {
                    name: row if int(name[-1]) <= k else {"policy": None, "outcomes": []}
                    for name, row in offered.items()
                }
                choice = planning.choose(before, masked)[rule]
                if k == planning.ROUNDS:
                    require(choice == decision["choices"][rule], "final prefix deployment")
                after = offered[f"{rule}{choice}"]["outcomes"] if choice else before
                require(
                    not any(a == WIN and b != WIN for a, b in zip(before, after, strict=True)),
                    "prefix retention",
                )
                counts.update(
                    adopted=int(choice > 0),
                    wins=after.count(WIN),
                    original_wins=before.count(WIN),
                    faults=sum(y in FAULTS for y in after),
                    newly_inserted=sum(
                        y == WIN and x != WIN for x, y in zip(before, after, strict=True)
                    ),
                    conversions=sum(
                        y == WIN and x in FAULTS for x, y in zip(before, after, strict=True)
                    ),
                    episodes=sum(len(offered[f"{rule}{j}"]["outcomes"]) for j in range(1, k + 1)),
                )
            used = [r for r in calls if r["arm"] == arm and r["round"] <= k]
            data.append(
                {
                    "rule": rule,
                    "opportunities": k,
                    "requests": len(used),
                    "live": sum(r["origin"] == "live" for r in used),
                    "valid": sum(r["status"] == "accepted" for r in used),
                    "input_tokens": sum(r["usage"]["input_tokens"] for r in used if r["usage"]),
                    "output_tokens": sum(r["usage"]["output_tokens"] for r in used if r["usage"]),
                    "positions": 8 * len(used),
                    **counts,
                }
            )
    return data


def order(calls, archive):
    rows = defaultdict(list)
    examples = defaultdict(list)
    for i, (r, item) in enumerate(zip(calls, archive["records"], strict=True)):
        rows[r["arm"], 1 + i % 2].append(r)
        if item["definition"]:
            examples[r["arm"]].append((r["slot"], digest(item["definition"])))
    return {
        arm: {
            "accepted": len(examples[arm]),
            "distinct": len(set(examples[arm])),
            "order": [
                {
                    "position": j,
                    "slots": len(rs),
                    "accepted": sum(r["status"] == "accepted" for r in rs),
                    "known": sum(r["usage"] is not None for r in rs),
                    **{
                        k: sum(r["usage"][k] for r in rs if r["usage"])
                        for k in ("input_tokens", "output_tokens", "seconds")
                    },
                    "median_s": median(times)
                    if (times := [r["usage"]["seconds"] for r in rs if r["usage"]])
                    else None,
                }
                for j, rs in ((1, rows[arm, 1]), (2, rows[arm, 2]))
            ],
        }
        for arm in planning.ARMS
    }


def progress(base):
    flags = tags(base)
    report = {"assessment_wins": opportunities((v["parent"] for _, v in assessed(base)), flags)}
    if base == HERE:
        enrolled = read(base / "pairs.json")["data"]
        repairs = read(base / "deployment.json")["data"]
        parents = {
            r["slot"]: r["outcomes"]
            for r in enrolled["screen"]
            if r["slot"] in enrolled["selected"]
        }
        panels = defaultdict(list)
        for r in check.table(base / "results" / "parents.csv.xz"):
            if int(r["slot"]) in parents:
                panels[int(r["slot"])].append(check.row(r))
        archive = compressed(base / "results" / "sources.json.xz")
        report.update(
            challenge_wins=opportunities(panels.values(), flags),
            provider=order(repairs["calls"], archive),
            curve=curve(parents, repairs["decisions"], repairs["calls"]),
            chosen={
                k: dict(Counter(str(row["choices"][k]) for row in repairs["decisions"]))
                for k in planning.RULES
            },
        )
    return report


def report():
    return {k: progress(base) for k, base in (("case", HERE / "case"), ("main", HERE))}


def verify():
    expected = report()
    require(
        expected == json.loads((HERE / "progress.json").read_bytes()),
        "search and opportunity counts",
    )
    with (HERE / "progress.csv").open(newline="") as file:
        require(
            list(csv.DictReader(file))
            == [{k: str(v) for k, v in row.items()} for row in expected["main"]["curve"]],
            "prefix analysis",
        )
    return expected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    if args.save:
        summary = report()
        with (HERE / "progress.json").open("x") as file:
            json.dump(summary, file, indent=2, allow_nan=False)
            file.write("\n")
        with (HERE / "progress.csv").open("x", newline="") as file:
            rows = summary["main"]["curve"]
            writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print("Verified", len(verify()["main"]["curve"]), "prefixes")
