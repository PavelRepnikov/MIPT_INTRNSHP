"""Choose phase editing or fresh sampling solely from the three founder arrival counts."""

import argparse
from collections import Counter
from pathlib import Path

from study import design, register

from . import diagnostics
from .check_main import require, rows

HERE = Path(__file__).resolve().parent
BRANCH = HERE / "branch"
CHOICES = BRANCH / "choices.csv"
PROPOSALS = HERE / "results" / "registered" / "proposals.csv"
PUBLIC = HERE / "results" / "diagnostics" / "opportunities.csv"
METHODS = ("phase", "fresh")
FOUNDERS = (1, 2, 3)


def choose(counts):
    """Missing programs earn no credit. Never combine arrivals of different founders."""
    require(
        len(counts) == 3 and all(c is None or (type(c) is int and 0 <= c <= 8) for c in counts),
        "three public arrival counts",
    )
    return "phase" if any(c is not None and c >= 2 for c in counts) else "fresh"


def pairs(proposals, opportunities):
    founders = {}
    for p in proposals:
        key = (p["task"], int(p["repetition"]), p["method"], int(p["slot"]))
        task, _, method, slot = key
        if task not in design.PRIMARY or method not in METHODS or slot not in FOUNDERS:
            continue
        require(p["operation"] == "initialize" and key not in founders, "unique founder")
        founders[key] = p

    public = {}
    for o in opportunities:
        key = o["job"], int(o["slot"])
        if key[1] in FOUNDERS:
            require(key not in public, "one public record per evaluated founder")
            public[key] = o["policy"], int(o["arrivals"])

    def view(p):
        key = p["job"], int(p["slot"])
        if p["status"] != "evaluated":
            require(key not in public, "unavailable founder has no public count")
            return None
        require(key in public and public[key][0] == p["policy"] != "", "matching public count")
        return public[key][1]

    positions = sorted({key[:2] for key in founders})
    result = []
    for task, rep in positions:
        base = {"task": task, "repetition": rep}
        mismatch = False
        for slot in FOUNDERS:
            a, b = [founders[task, rep, arm, slot] for arm in METHODS]
            require(
                a["request_sha256"]
                and a["request_sha256"] == b["request_sha256"]
                and a["policy"] == b["policy"],
                "same request and generated source",
            )
            mismatch |= a["status"] != b["status"] or a["successes"] != b["successes"]
        for arm in METHODS:
            group = [founders[task, rep, arm, slot] for slot in FOUNDERS]
            require(len({p["job"] for p in group}) == 1, "same search")
            counts = [view(p) for p in group]
            base[arm + "_job"] = group[0]["job"]
            for slot, count in zip(FOUNDERS, counts, strict=True):
                base[f"{arm}_{slot}"] = count if count is not None else "-"
            base[arm + "_view"] = choose(counts)
        base["different"] = int(
            mismatch or any(base[f"phase_{s}"] != base[f"fresh_{s}"] for s in FOUNDERS)
        )
        result.append(base)
    return result


def derive():
    result = pairs(rows(PROPOSALS), rows(PUBLIC))
    require(
        [(r["task"], r["repetition"]) for r in result]
        == sorted((t, i) for t in design.PRIMARY for i in range(1, 31)),
        "60 pairs",
    )
    return result


def verify():
    expected = derive()
    require(rows(CHOICES) == [{k: str(v) for k, v in r.items()} for r in expected], "branch lock")
    commit = register.publication(CHOICES)
    for dependency in (BRANCH / "README.md", PUBLIC, PROPOSALS):
        register.git("merge-base", "--is-ancestor", register.publication(dependency), commit + "^")
    register.git("merge-base", "--is-ancestor", register.publication(Path(__file__)), commit)
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("lock", "verify"))
    args = parser.parse_args()
    if args.action == "lock":
        require(not CHOICES.exists(), "choices already recorded")
        result = derive()
        diagnostics._csv(CHOICES, result)
    else:
        result = verify()
    print(Counter((r["task"], r["phase_view"]) for r in result))


if __name__ == "__main__":
    main()
