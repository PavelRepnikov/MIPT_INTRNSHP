"""Where do model-chosen variants differ physically and where is that difference visible?"""

import argparse
from collections import defaultdict

from discovery.design import check
from search import logs

from . import analysis, export, replay
from . import check as external

ASSEMBLY = ("ordered", "placement_kept")
PHYSICAL = ("success", "fault", "grasp", "lift", "next", *ASSEMBLY, "H")
AUX = ("motion", "any_own", "own", "paired", "paired_own", "dedicated")
BOTH = {f"{m}_and_{q}": (m, q) for m in ("lift", "next") for q in ("H", "own", "dedicated")}


def contrasts(samples):
    return int(0 in samples and 1 in samples)


def triple(items, offsets, probes):
    items = sorted(items, key=lambda x: x["v"])
    first = items[0]
    n = first["index"] - 1
    key = first["version"].split(".")[0]
    check(
        [x["v"] for x in items] == [0, 1, 2]
        and len({(x["unit"], x["stage"], x["seed"], x["index"]) for x in items}) == 1
        and [t["version"] for t in items] == [f"{key}.{i}" for i in range(3)],
        "three variants of the same program, same scene",
    )
    complete = all(t["outcome"] != "interrupted" for t in items)
    event = {
        **analysis.info(first),
        "arm": first["arm"],
        "stage": first["stage"],
        "name": key,
        "seed": first["seed"],
        "index": first["index"],
        "complete": int(complete),
        **{m: None for m in (*PHYSICAL, *AUX, *BOTH)},
    }
    if complete:
        for field in PHYSICAL:
            if field in ASSEMBLY and first["task"] != "assembly":
                continue
            hits = [t[field] for t in items]
            check(set(hits) <= {0, 1}, "binary observations")
            event[field] = contrasts(hits)
        if first["stage"] == "fork":
            known = [r["own"] for r in items]
            event["any_own"] = int(any(v is not None for v in known))
            event["own"] = contrasts(known)
            event["motion"] = int(any(offsets[i][n] is not None for i in (1, 2)))
            logs_for_scene = [probes[t["record"]] for t in items]
            paired = all(int(t["paired"]) for t in logs_for_scene)
            event["paired"] = int(paired)
            if paired:
                event["paired_own"] = event["own"]
                event["dedicated"] = contrasts(
                    [analysis.parse("own", row["dedicated_flag"]) for row in logs_for_scene]
                )
        for field, (m, q) in BOTH.items():
            if event[q] is not None:
                event[field] = event[m] * event[q]
    return event


def summarize(events):
    summary = {}
    for phase in ("fork", "validation"):
        summary[phase] = {}
        for task in ("peg", "assembly", "all"):
            rows = [
                r for r in events if phase == r["stage"] and (r["task"] == task or task == "all")
            ]
            metrics = {}
            for m in ("complete", *PHYSICAL, *AUX, *BOTH):
                measured = [t for t in rows if t[m] is not None]
                if not measured:
                    continue
                metrics[m] = {
                    "n": len(measured),
                    "triples": sum(t[m] for t in measured),
                    "answers": len({(t["unit"], t["name"]) for t in measured if t[m]}),
                    "eligible": len({(t["unit"], t["name"]) for t in measured}),
                }
            summary[phase][task] = metrics
    return summary


def build():
    files = logs.read(export.OUT / "journal.json")["files"]
    probes = {t["record"]: t for t in external.table(replay.OUT / "visibility.csv")}
    groups = defaultdict(list)
    for t in analysis.table(export.OUT, "trials"):
        if t["arm"] != "anchor" and t["stage"] in ("fork", "validation"):
            groups[t["unit"], t["stage"], t["version"][0], t["index"]].append(analysis.events(t))
    events = []
    for (unit, _, key, _), group in groups.items():
        fork = files[f"{unit}/fork/{group[0]['task']}/seal.json"]["data"]["rows"]
        offsets = {v["v"]: v["difference"] for v in fork[key]["versions"]}
        events.append(triple(group, offsets, probes))
    return events, summarize(events)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    events, counts = build()
    export.write(export.OUT, "variants", events, args.save)
    export.write(export.OUT, "variation", counts, args.save)
    for key in counts:
        print(key, {k: v["answers"] for k, v in counts[key]["all"].items()})


if __name__ == "__main__":
    main()
