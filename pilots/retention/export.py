"""Convert sealed records to audit tables without executing model code."""

import argparse
import re
from collections import Counter
from pathlib import Path

from discovery import sensors
from discovery.design import check
from intent import markers
from search import logs

from . import archive, credit, dataset, evidence, messages, plan

OUT = plan.HERE / "results"
EVENTS = {
    "peg": ("near", "grasped", "lifted", "entered"),
    "assembly": (
        "piece_1_near",
        "piece_1_grasped",
        "piece_1_lifted",
        "first_piece_assembled",
        "piece_2_near",
        "piece_2_grasped",
        "piece_2_lifted",
        "lost_insert",
    ),
}
# Common endpoints encode events at any time. They never imply a sequence.
METRICS = ("success", "fault", "H", "grasp", "lift", "next", "second_grasp", "second_lift")


def record(job, row, v, item):
    task = job["task"]
    marks, outcome = markers.observe(item)
    ep = item["episode"] if item else {}
    names = EVENTS[task]
    found = ep.get("milestones", {})
    check(set(found) <= set(names), "known task events")
    fault = outcome in sensors.FAULTS
    notes = item["notes"] if item else None
    own = credit.flag(item) if row["arm"] != "anchor" else None
    if job["stage"] == "fork":
        check(v["signals"][job["index"] - 1] == {**marks, "flag": own}, "actual feedback")
    data = {
        **job,
        "distinct": int(job["distinct"]),
        "outcome": outcome,
        "success": int(outcome == "success"),
        "fault": int(fault),
        "steps": len(ep.get("actions", [])),
        "H": int(marks["hold"] is not None and not fault),
        "grasp": int(names[1] in found),
        "lift": int(names[2] in found),
        "next": int(names[3] in found),
        "second_grasp": int("piece_2_grasped" in found) if task == "assembly" else None,
        "second_lift": int("piece_2_lifted" in found) if task == "assembly" else None,
        "close": marks["close"],
        "rise": marks["rise"],
        "hold": marks["hold"],
        "own": own,
        "probe": notes["status"] if notes else None,
        "seconds": ep.get("elapsed_s"),
        "policy_s": ep.get("policy_s"),
        "layout": ep.get("layout_hash"),
        "reset": ep.get("reset_sensor_hash"),
        "motion": logs.digest(ep["actions"]) if item else None,
        "states": logs.digest(ep["state_hashes"]) if item else None,
    }
    for key in dict.fromkeys(k for group in EVENTS.values() for k in group):
        data["step_" + key] = found.get(key)
    return data


def comparison(a, b):
    if not a["code"] or not b["code"]:
        return "missing"
    if a["code"]["identity"] == b["code"]["identity"]:
        return "same"
    if a["code"]["without_numbers"] == b["code"]["without_numbers"]:
        return "numeric"
    return "structural"


def parent(row, prior):
    p = row["reports"]["parent"]
    if p in prior:
        return p
    if p.lower() == "none":
        return "none"
    return "unknown"


def transfer(row):
    """Count explicit donor ID positions only. Ignore +X and descriptions of a tool X axis."""
    text = row["claims"].get("transfer", "")
    return int(bool(re.search(r"(?:^|[,;|]\s*|\bfrom\s+)X\b(?![-\s]+axis\b)", text)))


def contrast(requests):
    bodies = []
    leaders = []
    for req in requests:
        body = req["body"]
        first, last = body["messages"]
        stem, found, leader = last["content"].rpartition(messages.LABEL)
        check(
            found and leader == req["leader"] and logs.digest(stem) == req["context"],
            "recommendation boundary",
        )
        bodies.append({**body, "messages": [first, {**last, "content": stem}]})
        leaders.append(leader)
    check(len(bodies) == 2 and bodies[0] == bodies[1], "only the recommendation may differ")
    return int(leaders[0] != leaders[1])


def paired_calls(path, unit, rows, files):
    def get(label, key):
        return files[f"{path}/requests/{label}/{key}.json"]

    for pair in unit["pairs"]:
        ids = pair["send"]
        candidates = [rows[n] for n in ids]
        requests = [get(n, "request") for n in ids]
        different = contrast(requests)
        first, second, turn = (*candidates, pair["turn"])
        by_id = dataset.versions({k: v for k, v in rows.items() if v["turn"] < turn})
        for i, n in enumerate(ids, 1):
            req = requests[i - 1]
            response = get(n, "response")
            row = rows[n]
            check(
                response["request"] == logs.digest(req)
                and row["response"] == logs.digest(response),
                "request and response",
            )
            gen = response["generation"] or {}
            reported = parent(row, by_id)
            source, _ = by_id[req["leader"]]
            yield {
                **dataset.metadata(path, unit),
                "turn": turn,
                "order": i,
                "arm": row["arm"],
                "name": n,
                "recommended": req["leader"],
                "different": different,
                "reported": reported,
                "followed": int(req["leader"] == reported),
                "skill": int(bool(row["reports"]["skill"])),
                "mentions_X": transfer(row),
                "donor_source": int("X" in req["shown"]),
                "context": req["context"],
                "level": req["level"],
                "shown": " ".join(req["shown"]),
                "cuts": " ".join(req["cuts"]),
                "input_estimate": req["input_estimate"],
                "input_tokens": gen.get("input_tokens"),
                "output_tokens": gen.get("output_tokens"),
                "seconds": gen.get("seconds"),
                "reply": int(bool(gen)),
                "complete": int(gen.get("finish_reason") == "stop"),
                "accepted": int(bool(row["versions"])),
                "versions": len(row["versions"]),
                "duplicate": int(row["problem"].startswith("Equivalent Python syntax")),
                "vs_parent": comparison(row, source),
                "vs_pair": comparison(first, second),
                "probe": int(row["code"].get("probe", False)),
                "response": row["response"],
            }


def tables(root, through="test"):
    digest = dataset.chain(root, through)
    phases = plan.PHASES[: plan.PHASES.index(through) + 1]
    names = set.union(*(evidence.fixed(p) for p in phases))
    files = {k: logs.read(root / k) for k in sorted(names) if k.endswith(".json")}
    journal = {"head": digest, "files": files}
    calls = []
    timing = []
    for path, unit, seal, rows in dataset.panels(root, through):
        if seal["phase"] == "fork":
            for call in paired_calls(path, unit, rows, files):
                calls.append({"slot": len(calls) + 1, **call})
        summary = seal["summary"]
        timing.append(
            {
                **dataset.metadata(path, unit),
                "stage": seal["phase"],
                **seal["timing"],
                **{k: v for k, v in summary.items() if k not in ("layouts", "simulator")},
            }
        )
    check(len(calls) == plan.CAP, "all reservations")
    trials = [record(*items) for items in dataset.stream(root, through)]
    check(sum(r["distinct"] for r in trials) == len({r["record"] for r in trials}), "unique keys")
    return journal, {"calls": calls, "timing": timing, "trials": trials}


def write(directory, name, data, save):
    is_json = isinstance(data, dict)
    target = directory / (name + (".json" if is_json else ".csv"))
    if save:
        directory.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            if is_json:
                logs.write(target, data)
            else:
                target.write_bytes(archive.csv_bytes(data))
    ok = logs.read(target) == data if is_json else target.read_bytes() == archive.csv_bytes(data)
    check(ok, "unchanged output " + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--through", choices=plan.PHASES, default="test")
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    check(args.through == "test" or args.out.resolve() != OUT, "publish the whole trial")
    journal, data = tables(args.root, args.through)
    for name, value in {"journal": journal, **data}.items():
        write(args.out, name, value, args.save)
    print("Hash", logs.digest(journal), "records", len(journal["files"]))
    print("Assignments", dict(Counter(t["stage"] for t in data["trials"])))
    print("Unique runs", sum(t["distinct"] for t in data["trials"]))


if __name__ == "__main__":
    main()
