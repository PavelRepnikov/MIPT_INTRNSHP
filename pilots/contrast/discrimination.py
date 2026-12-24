"""Do reports distinguish variants of the same model response on the same initial scene?"""

import argparse
from collections import Counter, defaultdict
from itertools import combinations

from discovery.design import check

from . import analysis, export, exposure, plan, stats

SIGNS = ("H", "R", "W", "L")
OUTCOMES = ("different_lift", "different_next")
KNOWN = ("forward", "reverse", "both", "neither")
UNKNOWN = ("positive_gap", "negative_gap", "no_checks")


def assess(a, b):
    """First argument comes from the variant where the physical event happened."""
    if a is None or b is None:
        if a is b:
            return "no_checks"
        return "positive_gap" if 1 in (a, b) else "negative_gap"
    if a == b:
        return "both" if a else "neither"
    return "forward" if a else "reverse"


def labels(t):
    return {"H": t["H"], "R": t["run"], "W": t["witness"], "L": t["effect"]}


def contrast(a, b):
    check(
        all(a[k] == b[k] for k in ("unit", "stage", "seed", "index", "arm", "turn"))
        and a["version"][0] == b["version"][0]
        and a["v"] < b["v"],
        "siblings on one start",
    )
    group = exposure.comparison(a, b)
    target = {"different_lift": "lift", "different_next": "next"}.get(group)
    xy = labels(a), labels(b)
    if target and b[target]:
        xy = xy[::-1]
    result = {
        "left": a["version"],
        "right": b["version"],
        "group": group,
        "more": None if not target else (a if a[target] else b)["version"],
        "exact_commands": int(a["motion"] == b["motion"]) if group != "fault" else None,
        "exact_states": int(a["states"] == b["states"]) if group != "fault" else None,
    }
    for key in SIGNS:
        x, y = (t[key] for t in xy)
        result[key] = assess(x, y) if target else None
        result["unequal_" + key] = int(x != y) if x is not None and y is not None else None
    return result


def compare(trials):
    """One unordered pair per shared scene, even for identical action sequences."""
    groups = defaultdict(list)
    keys = ("stage", *analysis.SCOPE, "arm", "turn", "index")
    for t in trials:
        if t["stage"] in ("fork", "validation") and t["arm"] != "anchor":
            groups[tuple(t[k] for k in keys)].append(t)
    for key, group in groups.items():
        check(len(group) in (1, 3), "one version or complete triple")
        group.sort(key=lambda t: t["v"])
        for a, b in combinations(group, 2):
            yield {**dict(zip(keys, key, strict=True)), **contrast(a, b)}


def summarize(rows):
    for stage in ("fork", "validation"):
        for task, items in stats.groups([r for r in rows if r["stage"] == stage]):
            for arm in (*plan.ARMS, "all"):
                bucket = [r for r in items if arm == "all" or r["arm"] == arm]
                clean = [r for r in bucket if r["group"] != "fault"]
                exact = [r for r in clean if r["exact_commands"]]
                for group in OUTCOMES:
                    seen = [r for r in bucket if r["group"] == group]
                    for sign in SIGNS:
                        counts = Counter(r[sign] for r in seen)
                        known = sum(counts[k] for k in KNOWN)
                        gap = sum(counts[k] for k in UNKNOWN)
                        check(known + gap == len(seen), "all sibling comparisons")
                        yield {
                            "stage": stage,
                            "task": task,
                            "arm": arm,
                            "group": group,
                            "sign": sign,
                            "pairs": len(bucket),
                            "clean": len(clean),
                            "exact": len(exact),
                            "exact_unequal": sum(r["unequal_" + sign] == 1 for r in exact),
                            "cases": len({r["unit"] for r in seen}),
                            "responses": len({(r["unit"], r["arm"], r["turn"]) for r in seen}),
                            "scenes": len({(r["unit"], r["index"]) for r in seen}),
                            "n": len(seen),
                            "known": known,
                            "gap": gap,
                            "separated": counts["forward"] + counts["reverse"],
                            **{k: counts[k] for k in (*KNOWN, *UNKNOWN)},
                        }


def derive(trials):
    pairs = list(compare(trials))
    return {"siblings": pairs, "discrimination": list(summarize(pairs))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    for name, value in derive(analysis.table(export.OUT, "trials")).items():
        export.write(export.OUT, name, value, args.save)
        print(name, len(value))


if __name__ == "__main__":
    main()
