"""Publish immutable calls, sampled evidence and per-layout results without executing code."""

import argparse
import json
from collections import Counter
from pathlib import Path

from discovery import sensors
from discovery.design import check
from intent import markers
from retention.export import EVENTS, comparison, transfer, write
from search import logs

from . import dataset, evidence, messages, plan, signals

OUT = plan.HERE / "results"


def record(job, row, v, item):
    task = job["task"]
    marks, outcome = markers.observe(item)
    ep = item["episode"] if item else {}
    names = EVENTS[task]
    found = ep.get("milestones", {})
    check(set(found) <= set(names), "known task events")
    fault = outcome in sensors.FAULTS
    notes = item["notes"] if item else None
    own = signals.read(item) if row["arm"] != "anchor" else None
    status = own or {**dict.fromkeys(signals.read(None)), "status": "archive"}
    fault_info = item.get("fault") or {} if item else {}
    if job["stage"] == "fork":
        check(v["signals"][job["index"] - 1] == {**marks, "self": own}, "actual feedback")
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
        **status,
        "error": fault_info.get("exception"),
        "line": fault_info.get("line"),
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


def samples(req):
    """Read the actual delimited input, never a reconstructed proxy for delivery."""
    body = req["body"]
    instruction, user = body["messages"]
    prefix, found, text = user["content"].partition(messages.MARK)
    raw, mark, tail = text.partition("\n\nSource ")
    check(found and mark, "example delimiters")
    supplied = json.loads(raw)
    common = {
        **body,
        "messages": [instruction, {**user, "content": prefix + messages.MARK + "{}" + mark + tail}],
    }
    check(logs.digest(common) == req["common"], "all non-sample fields")
    check(tail.endswith(messages.LABEL + req["local"]), "recommendation boundary")
    check(set(req["sample"]) == set(plan.ARMS), "both possible samplers")
    standard, paired = (req["sample"][a] for a in plan.ARMS)
    check(
        paired["tokens"] <= standard["tokens"] <= 24000
        and paired["size"] <= standard["size"] <= 12,
        "paired length caps",
    )
    actual = req["sample"][req["arm"]]
    check(
        actual["hash"] == logs.digest(body)
        and actual["tokens"] == req["input_estimate"]
        and {k: sorted(v) for k, v in supplied.items()} == actual["indices"]
        and sum(map(len, supplied.values())) == actual["size"],
        "observed examples",
    )
    return supplied


def paired_calls(path, unit, rows, files):
    def get(label, key):
        return files[f"{path}/requests/{label}/{key}.json"]

    by_id = dataset.versions(rows)
    for pair in unit["pairs"]:
        ids = pair["send"]
        candidates = [rows[n] for n in ids]
        requests = [get(n, "request") for n in ids]
        first, second, turn = (*candidates, pair["turn"])
        if turn == 1:
            a, b = requests
            check(a["common"] == b["common"] and a["sample"] == b["sample"], "common first context")
        for i, n in enumerate(ids, 1):
            req = requests[i - 1]
            response = get(n, "response")
            row = rows[n]
            check(
                response["request"] == logs.digest(req)
                and row["response"] == logs.digest(response)
                and pair["names"][req["arm"]] == n
                and req["arm"] == row["arm"],
                "request and response",
            )
            samples(req)
            gen = response["generation"] or {}
            source, _ = by_id[row["base"]]
            standard, paired = (req["sample"][k] for k in plan.ARMS)
            check(source["arm"] in ("anchor", row["arm"]) and source["turn"] < turn, "local base")
            yield {
                **dataset.metadata(path, unit),
                "turn": turn,
                "order": i,
                "arm": row["arm"],
                "name": n,
                "recommended": req["leader"],
                "reported": row["declared"],
                "base": row["base"],
                "followed": int(req["leader"] == row["declared"]),
                "run": int(bool(row["reports"]["run"])),
                "effect": int(bool(row["reports"]["effect"])),
                "bet": int(bool(signals.bet(row["reports"]["bet"]))),
                "mentions_X": transfer(row),
                "donor_source": int("X" in req["shown"]),
                "common": req["common"],
                "context": logs.digest(req["body"]),
                "level": req["level"],
                "shown": " ".join(req["shown"]),
                "cuts": " ".join(req["cuts"]),
                "changed": int(standard["hash"] != paired["hash"]),
                "fallback": int(req["fallback"]),
                "samples": req["sample"][req["arm"]]["size"],
                "standard_n": standard["size"],
                "paired_n": paired["size"],
                "standard_tokens": standard["tokens"],
                "paired_tokens": paired["tokens"],
                "input_estimate": req["input_estimate"],
                "input_tokens": gen.get("input_tokens"),
                "output_tokens": gen.get("output_tokens"),
                "seconds": gen.get("seconds"),
                "reply": int(bool(gen)),
                "complete": int(gen.get("finish_reason") == "stop"),
                "accepted": int(bool(row["versions"])),
                "versions": len(row["versions"]),
                "duplicate": int(row["problem"].startswith("Equivalent Python syntax")),
                "vs_base": comparison(row, source),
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
