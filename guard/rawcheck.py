"""Stream the published archives and link each score, program and worker to the ordered journal.

Standard Python only. No extraction, generated-code import, simulator, network or credentials.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from recovery.rawcheck import TASK, chain, members, record, sha

from . import check
from .analysis import EVENTS
from .scoring import GAP, require
from .sourcecheck import HERE, compressed, digest, read

LOST = {"interrupted": True}


def job(slot, name):
    return f"{TASK}/{slot:04}/{name}"


def order(stage, values, trial_rows):
    """Reservations are ordered by scheduled calls and declared variant order, never by outcome."""
    if stage == "parents":
        jobs = [(r["slot"], "parent", None) for r in values["screen"]]
    elif stage == "repairs":
        jobs = []
        for call in values["calls"]:
            arm, i = call["arm"], call["round"]
            jobs.append((call["slot"], f"{arm}{i}", call))
            if arm == "open":
                jobs.append((call["slot"], f"wrapped{i}", None))
    else:
        jobs = [(r["slot"], r["name"], None) for r in values["jobs"]]
    for slot, name, call in jobs:
        path = job(slot, name)
        if call:
            yield path + "/request.json", None
            yield path + "/response.json", call["request"] if call["origin"] == "live" else None
        seq = trial_rows[slot, name]
        code = seq[0]["policy"]
        if code:
            yield path + "/program.py", None
        for r in seq:
            if r["outcome"] != "unavailable":
                s = r["scene"]
                yield f"{path}/{s}.json", digest([path, s, code, stage != "test"])
        yield path + ("/panel.json" if stage == "test" else "/decision.json"), None


def trace(r, raw, stamp, original_steps):
    if r["outcome"] == GAP:
        require(raw == LOST, "lost attempt")
        return
    ep = raw["episode"]
    moves, states = ep["actions"], ep["state_hashes"]
    cap = raw["capture"]
    before = original_steps[r["slot"], r["scene"]]
    prefix = digest([moves[:before], states[: before + 1]]) if before is not None else None
    require(
        stamp == r["record"]
        and raw["policy"] == r["policy"]
        and ep["task"] == TASK
        and (ep["seed"], ep["outcome"]) == (r["scene"], r["outcome"])
        and raw["success"] is (ep["outcome"] == "success")
        and ep["layout_hash"] == r["layout"]
        and ep["reset_sensor_hash"] == r["reset"]
        and ep["limit"] == 100
        and len(moves) == r["steps"] == len(states) - 1
        and r["state"] == states[0]
        and digest([moves, states]) == r["motion"]
        and prefix == r["prefix"]
        and all(ep[k] == r[k] for k in ("elapsed_s", "policy_s"))
        and all(ep["milestones"].get(k) == r[k] for k in EVENTS)
        and all((raw.get("fault") or {}).get(k) == r[k] for k in ("line", "exception"))
        and (cap["rounded_channels"], cap["raw_sensor_sha256"]) == (r["rounded"], r["raw_sensor"]),
        "full raw episode",
    )


def dispatch(entries, stage, rows, received, expected):
    """Verify worker output checksums and require every durable trial to match its worker."""
    impl = entries.pop("implementation.json")
    require(
        impl
        == {
            "width": 8,
            "sources": {
                name: check.sha(HERE.parent / "collection" / name)
                for name in ("__init__.py", "__main__.py", "pool.py")
            },
        },
        "worker implementation",
    )
    totals = defaultdict(int)
    intents = sorted(n for n in entries if n.endswith("/intent.json"))
    for name in intents:
        block = name.removesuffix("/intent.json")
        path, offset = block.rsplit("/", 1)
        task, slot, role = path.split("/")
        seq = rows[int(slot), role]
        start = int(offset.removeprefix("batch-"))
        seeds = [r["scene"] for r in seq[start : start + 8]]
        intent = entries.pop(name)
        require(
            task == TASK
            and path == job(int(slot), role)
            and offset == f"batch-{start:03d}"
            and start % 8 == 0
            and seeds
            and intent["batch"]
            == {
                "path": path,
                "key": path,
                "stage": stage,
                "search": stage != "test",
                "policy": seq[0]["policy"],
                "scenes": seeds,
            },
            "dispatch inputs",
        )
        totals["batches"] += 1
        token = digest(intent)
        done = entries.pop(block + "/complete.json", None)
        if done:
            require(
                done["batch"] == token
                and set(done["results"]) == set(map(str, seeds[int(intent["skip_first"]) :])),
                "batch receipt",
            )
            totals["complete"] += 1
            totals["seconds"] += done["seconds"]
        else:
            totals["partial"] += 1
        interrupted = False
        for s in seeds:
            file = f"{path}/{s}.json"
            packet = entries.pop(f"{block}/{s}.json", None)
            if packet:
                require(
                    packet["batch"] == token
                    and (not done or done["results"][str(s)] == packet["stamp"]),
                    "worker checksum",
                )
            else:
                require(
                    not done or (s == seeds[0] and intent["skip_first"]), "missing worker output"
                )
            if interrupted:
                require(file not in received, "discarded trial")
                totals["discarded" if packet else "missing"] += 1
            else:
                require(
                    received.pop(file) == (packet["stamp"] if packet else digest(LOST)),
                    "worker versus serial",
                )
                totals["confirmed" if packet else "lost"] += 1
                interrupted = not packet and stage != "test"
    if received:
        require(all(v == digest(LOST) for v in received.values()), "unbound episode")
        totals["lost_before_dispatch"] = len(received)
    require(not entries and dict(totals) == expected, "dispatch coverage")


def stage_check(base, stage, receipt, manifest, lock, data, frames, original_steps, archive):
    meta = receipt["data"]
    rows = defaultdict(list)
    lookup = {}
    policies = {}
    named = {}
    if stage == "survey":
        plan = lock["plan"]
        settings = read(HERE.parent / "recovery/registration.json")["simulators"][TASK]
        resets = {v["seed"]: v for v in meta["measurements"]}
        seeds = [*map(int, plan["controls"]), *plan["survey"]]
        schedule = [(f"resets/{s}.json", digest([s, settings])) for s in seeds]
        named = {f"resets/{s}.json": resets.get(s, LOST) for s in seeds}
    else:
        actual = (
            {}
            if stage != "test"
            else {
                g["slot"]: g["entries"]["parent"]
                for g in data.get("repairs", {}).get("assignments", [])
            }
        )
        for item in check.table(base / "results" / f"{stage}.csv.xz"):
            r = check.row(item)
            s, name, seed = r["slot"], r["role"], r["scene"]
            path = job(s, name)
            rows[s, name].append(r)
            if stage != "repairs" and (name == "parent" or r["policy"] == actual.get(s)):
                original_steps[s, seed] = r["steps"]
            if r["outcome"] != "unavailable":
                lookup[f"{path}/{seed}.json"] = r
            if r["policy"]:
                policies[path + "/program.py"] = r["policy"]
        schedule = list(order(stage, meta, rows))
        if stage == "repairs":
            for entry in archive["records"]:
                req = entry["request"]
                path = job(req["slot"], req["arm"] + str(req["round"]))
                named[path + "/request.json"] = req
                named[path + "/response.json"] = entry["response"]
        if stage == "test":
            for j in meta["jobs"]:
                path = job(j["slot"], j["name"])
                seq = rows[j["slot"], j["name"]]
                named[path + "/panel.json"] = {**j, "outcomes": [r["outcome"] for r in seq]}
    first = stage == next(iter(data))
    initial = read(base / "evidence" / (stage + ".json"))
    require(
        initial["study"] == lock["id"]
        and initial["manifest"] == manifest
        and initial["registration"] == digest(lock)
        and initial["seal"] == digest(receipt["seal"]),
        "archive binding",
    )
    hashes, workers, starts, received, system = {}, {}, {}, {}, {}
    for path, raw in members(base / "evidence", stage, receipt, manifest=first):
        if path == "manifest.json":
            info = record(raw)
            require(
                first
                and digest(info) == manifest
                and info["identity"]["registration"] == digest(lock),
                "manifest",
            )
            first = False
            continue
        if path.startswith("dispatch/"):
            name = path.removeprefix(f"dispatch/{stage}/")
            obj = record(raw)
            if Path(name).stem.isdigit():
                obj = {"batch": obj["batch"], "stamp": digest(obj["record"])}
            workers[name] = obj
            continue
        name = path.removeprefix(stage + "/")
        if name.endswith(".bin"):
            seed = int(Path(name).stem)
            require(
                name == f"{TASK}/starts/{seed}.bin"
                and sha(raw[32:]) == raw[:32].hex()
                and frames[seed]["sensor"] == sha(raw[96:])
                and frames[seed]["reset"] == raw[32:96].decode(),
                "raw public reset",
            )
            starts[seed] = name
        elif name.endswith(".py"):
            hashes[name] = sha(raw)
            require("candidate:" + hashes[name] == policies.pop(name), "source bytes")
        elif name in ("cursor.json", "seal.json", "timing.json"):
            system[name] = record(raw)
        else:
            obj = record(raw)
            stamp = hashes[name] = digest(obj)
            if name in named:
                require(obj == named.pop(name), "model or panel record")
            elif name.endswith("/decision.json"):
                seq = rows[obj["slot"], obj["name"]]
                require(
                    name == job(obj["slot"], obj["name"]) + "/decision.json"
                    and obj["policy"] == seq[0]["policy"]
                    and [(t["seed"], t["feedback"]["outcome"]) for t in obj["trials"]]
                    == [
                        (r["scene"], r["outcome"])
                        for r in seq
                        if r["outcome"] not in (GAP, "unavailable")
                    ],
                    "diagnostic outcomes",
                )
            else:
                r = lookup.pop(name)
                trace(r, obj, stamp, original_steps)
                received[name] = stamp
    if stage in ("parents", "repairs"):
        needed = {s for group in data["survey"]["panels"] for s in group if s in frames}
    else:
        needed = {s for s, f in frames.items() if f["panel"] == stage}
    require(
        not first
        and not lookup
        and not named
        and not policies
        and starts.keys() == needed
        and system["timing.json"] == meta["timing"]
        and chain(receipt["previous"], schedule, hashes) == system["cursor.json"]
        and {**system["cursor.json"], "summary": digest(meta)}
        == system["seal.json"]
        == receipt["seal"],
        "stage and serial coverage",
    )
    if stage != "survey":
        dispatch(workers, stage, rows, received, meta["dispatch"])
    else:
        require(not workers, "survey dispatch")
    return {
        "ordered_records": len(schedule),
        "traces": meta.get("executions", {}).get("episodes", 0),
        "frames": len(starts),
    }


def verify(base):
    check.verify(base)
    lock, data, _ = check.receipts(base)
    frames = check.frames(base / "results" / "frames.csv.xz", data)[0]
    archive = compressed(base / "results" / "sources.json.xz")
    first = read(base / (check.RECEIPTS[next(iter(data))] + ".json"))["previous"]
    lengths = {}
    result = {}
    for stage in data:
        receipt = read(base / (check.RECEIPTS[stage] + ".json"))
        result[stage] = stage_check(
            base, stage, receipt, first, lock, data, frames, lengths, archive
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=("case", "main"))
    args = parser.parse_args()
    print(json.dumps(verify(HERE / "case" if args.study == "case" else HERE), indent=2))
