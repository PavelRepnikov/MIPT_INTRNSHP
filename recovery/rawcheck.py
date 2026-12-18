"""Check the four original journals or all nine with --all-studies, using the standard library.

Run from the full checkout with python3 -I -S recovery/rawcheck.py. This never extracts
a program, imports project modules, calls a model or invokes the simulator.
"""

import argparse
import csv
import hashlib
import json
import lzma
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = "PegInsertionSide-v1"
STAGES = {"survey": "panels", "parents": "pairs", "repairs": "deployment", "test": "assessment"}


def require(ok, label):
    if not ok:
        raise ValueError(f"Different or incomplete {label}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(obj):
    return sha(json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def record(raw):
    obj = json.loads(raw)
    require(obj.pop("checksum", None) == digest(obj), "record checksum")
    return obj


def table(folder, name):
    with (folder / f"{name}.csv").open(newline="") as stream:
        return list(csv.DictReader(stream))


def members(archive, stage, receipt, *, manifest=False):
    index = record((archive / f"{stage}.json").read_bytes())
    require(index["receipt"] == digest(receipt) and index["stage"] == stage, "receipt")
    seen = set()
    for i, part in enumerate(index["parts"], 1):
        path = archive / f"{stage}-{i:03}.tar.xz"
        require(
            path.name == part["name"]
            and path.stat().st_size == part["compressed"] <= 45 * 1024**2
            and sha(path.read_bytes()) == part["sha256"],
            "archive " + path.name,
        )
        h = hashlib.sha256()
        total = number = 0
        with tarfile.open(path, "r|xz") as stream:
            for info in stream:
                name = info.name
                require(
                    info.type == tarfile.REGTYPE
                    and 0 < info.size <= 16 * 1024**2
                    and name not in seen
                    and (
                        name.startswith((stage + "/", "dispatch/" + stage + "/"))
                        or ((manifest or stage == "survey") and name == "manifest.json")
                    ),
                    "archive member",
                )
                seen.add(name)
                raw = stream.extractfile(info).read()
                h.update(name.encode("ascii") + b"\0" + hashlib.sha256(raw).digest())
                total += len(raw)
                number += 1
                yield name, raw
        require(
            (number, total, h.hexdigest())
            == (part["files"], part["bytes"], part["content_sha256"]),
            "member list",
        )


def trace(row, obj, layout):
    if row["outcome"] == "interrupted":
        require(obj == {"interrupted": True}, "charged gap")
        return
    ep = obj["episode"]
    require(
        ep["task"] == TASK
        and ep["seed"] == int(row["scene"])
        and obj["policy"] == row["policy"]
        and ep["outcome"] == row["outcome"]
        and obj["success"] == (ep["outcome"] == "success")
        and ep["layout_hash"] == layout["layout"]
        and ep["reset_sensor_hash"] == layout["sensor"],
        "episode " + row["raw"],
    )
    require(
        len(ep["actions"]) == int(row["steps"]) == len(ep["state_hashes"]) - 1
        and sum(any(v != 0 for v in a[:6]) for a in ep["actions"]) == int(row["arm_steps"]),
        "commands",
    )
    for field in ("near", "grasped", "lifted", "entered"):
        require(row[field] == str(ep["milestones"].get(field, "")), field)
    for field in ("exception", "line"):
        require(row[field] == str(obj["fault"].get(field, "")), "fault " + field)


def chain(previous, ordered, hashes):
    """Reconstruct the original record order, even when dispatch completed out of order."""
    head = digest(previous)
    for name, binding in ordered:
        value = hashes.pop(name)
        head = digest([head, name, binding or value, value])
    require(not hashes, "unaccounted records")
    return {"head": head, "count": len(ordered), "pending": None}


def expected(stage, identity, data, proposals, trials):
    plan = identity["plan"]
    if stage == "survey":
        for scene in plan["survey"]:
            yield f"resets/{scene}.json", digest([scene, identity["simulators"][TASK]])
        return
    if stage == "test":
        order = [(b["slot"], arm) for b in data["parents"]["pairs"] for arm in b["test_order"]]
    else:
        order = [k for k, r in proposals.items() if r["stage"] == stage]
    for key in order:
        slot, arm = key
        job = f"{TASK}/{slot:04}/{arm}"
        row = proposals[key]
        if stage != "test":
            yield job + "/request.json", None
            yield job + "/response.json", row["request"] if row["origin"] == "live" else None
            if row["policy"]:
                yield job + "/program.py", None
        for scene in trials.get(key, []):
            yield f"{job}/{scene}.json", digest([job, scene, row["policy"], stage != "test"])
        yield job + ("/panel.json" if stage == "test" else "/decision.json"), None


def verify(directory=HERE, *, results=None, archive=None, demo=False):
    results = results or directory / "results"
    archive = archive or directory / "evidence"
    sources = json.loads(lzma.decompress((results / "sources.json.xz").read_bytes()))
    driver = (results / "driver.py.txt").read_text()
    proposals = {(int(r["slot"]), r["arm"]): r for r in table(results, "proposals")}
    layouts = {r["scene"]: r for r in table(results, "layouts")}
    episodes = {}
    for name in ("diagnostics", "assessment"):
        if (results / (name + ".csv")).exists():
            for r in table(results, name):
                if r["outcome"] != "unavailable":
                    require(r["raw"] and r["raw"] not in episodes, "episode address")
                    episodes[r["raw"]] = r
    data, totals = {}, {}
    identity = None
    for stage, file in STAGES.items():
        receipt = record((directory / f"{file}.json").read_bytes())
        data[stage] = receipt["data"]
        ordered_trials = {}
        for path, row in episodes.items():
            if path.startswith(stage + "/"):
                key = (int(row["slot"]), row["arm"])
                ordered_trials.setdefault(key, []).append(int(row["scene"]))
        hashes, workers, starts, required = {}, {}, {}, {}
        cursor = seal = None
        canonical_hashes = {}
        for path, raw in members(archive, stage, receipt):
            if path == "manifest.json":
                manifest = record(raw)
                require(digest(manifest) == receipt["previous"], "initial binding")
                identity = manifest["identity"]
                require(
                    identity["plan"]["demo"] is demo
                    and identity["registration"]
                    == (
                        None
                        if demo
                        else digest(record((directory / "registration.json").read_bytes()))
                    ),
                    "registered experiment",
                )
                continue
            if path.startswith("dispatch/"):
                if Path(path).stem.isdigit():
                    parts = path.split("/")
                    canonical = "/".join([*parts[1:-2], parts[-1]])
                    require(canonical not in workers, "duplicate worker record")
                    workers[canonical] = digest(record(raw)["record"])
                continue
            name = path.removeprefix(stage + "/")
            if name.endswith(".bin"):
                scene = Path(name).stem
                require(
                    sha(raw[32:]) == raw[:32].hex()
                    and sha(raw[96:]) == layouts[scene]["sensor"]
                    and raw[32:96].decode() == layouts[scene]["reset"],
                    "reset bytes",
                )
                starts[scene] = sha(raw[96:])
                continue
            if name == "seal.json":
                seal = record(raw)
                continue
            if name == "cursor.json":
                cursor = record(raw)
                continue
            if name == "timing.json":
                require(record(raw) == receipt["data"]["timing"], "timer")
                continue
            if name.endswith("program.py"):
                proposal = proposals[int(name.split("/")[1]), name.split("/")[2]]
                obj = sources[proposal["source"]]
                require(
                    raw == (obj["definitions"] + driver).encode()
                    and "candidate:" + sha(raw) == proposal["policy"],
                    "program",
                )
                hashes[name] = sha(raw)
                continue
            obj = record(raw)
            hashes[name] = digest(obj)
            if stage == "survey":
                if "sensor" in obj:
                    required[str(obj["seed"])] = obj["sensor"]
            elif Path(name).stem.isdigit():
                row = episodes.pop(path)
                trace(row, obj, layouts[row["scene"]])
                if row["outcome"] != "interrupted":
                    required[row["scene"]] = obj["episode"]["reset_sensor_hash"]
                    canonical_hashes[path] = hashes[name]
            elif name.endswith(("request.json", "response.json")):
                proposal = proposals[int(name.split("/")[1]), name.split("/")[2]]
                item = sources[proposal["source"]]
                expected_data = (
                    item["request"]
                    if name.endswith("request.json")
                    else {"request": proposal["request"], "generation": item["generation"]}
                )
                require(obj == expected_data, "generation")
        require(required.items() <= starts.items(), "reset coverage")
        observed = len(canonical_hashes)
        require(
            canonical_hashes.items() <= workers.items()
            and len(workers) == observed + data[stage].get("dispatch", {}).get("discarded", 0),
            "worker correspondence",
        )
        ordered = list(expected(stage, identity, data, proposals, ordered_trials))
        calculated = chain(receipt["previous"], ordered, hashes)
        require(
            calculated == cursor
            and seal == {**cursor, "summary": digest(data[stage])} == receipt["seal"],
            "ordered " + stage + " seal",
        )
        require(observed == data[stage].get("executions", {}).get("episodes", 0), "count")
        totals[stage] = {
            "ordered_records": len(ordered),
            "executions": observed,
            "reset_frames": len(starts),
        }
    require(not episodes, "episode coverage")
    return totals


# The two screen publication commits enter the recorded assessment bindings. A full
# checkout also verifies their place in history. Here they identify inputs only.
SCREENS = {
    "subsets": "6b02a3ef39904171c63fcfee05126142e9c5e8dc",
    "transfer": "c4bc74da2fb7fc5f2d2d5f2fe19549a7d00d148e",
    "confirmation": None,
}


def supplementary_rows(folder, study, stage):
    """Expand the phase screen and key all remaining tables by execution address."""
    if study == "subsets" and stage == "screen":
        survey = record((folder.parent / "panels.json").read_bytes())["data"]
        frames = {row["seed"]: row for row in survey["measurements"]}
        for row in table(folder / "results", "screen"):
            slot = int(row["slot"])
            scenes = survey["panels"][survey["assignments"][slot - 1]]
            errors = iter(row["exceptions"].split())
            for i, (scene, outcome) in enumerate(
                zip(scenes, row["outcomes"].split(), strict=True), 1
            ):
                yield {
                    "slot": slot,
                    "name": row["arm"] + f"{int(row['mask']):02d}",
                    "index": i,
                    "policy": row["policy"],
                    "scene": scene,
                    "outcome": outcome,
                    "exception": next(errors) if outcome == "policy_error" else "",
                    "reset": frames[scene]["sensor"],
                    "layout": frames[scene]["layout"],
                }
            require(next(errors, None) is None, "phase exceptions")
        return
    filename = stage if study == "transfer" else "episodes"
    parent_steps = {}
    with lzma.open(folder / "results" / f"{filename}.csv.xz", "rt", newline="") as stream:
        for row in csv.DictReader(stream):
            if study == "confirmation":
                row.update(slot=170, name=row["role"])
                if row["role"] == "parent":
                    parent_steps[row["scene"]] = int(row["steps"])
                row["original_steps"] = parent_steps[row["scene"]]
            yield row


def supplementary_trace(row, obj, stamp):
    """Match the exported result and, where supplied, exact actions and state prefixes."""
    ep = obj["episode"]
    moves, states = ep["actions"], ep["state_hashes"]
    require(
        obj["policy"] == row["policy"]
        and ep["task"] == TASK
        and ep["seed"] == int(row["scene"])
        and ep["outcome"] == row["outcome"]
        and obj["success"] is (ep["outcome"] == "success")
        and ep["layout_hash"] == row["layout"]
        and ep["reset_sensor_hash"] == row["reset"]
        and len(moves) == len(states) - 1 == int(row.get("steps", len(moves)))
        and row.get("record", stamp) == stamp,
        "supplementary episode",
    )
    for k in ("line", "exception"):
        if k in row:
            require(row[k] == str(obj["fault"].get(k, "")), "reported " + k)
    if "motion" in row:
        require(digest([moves, states]) == row["motion"], "motion")
    if "prefix" in row:
        n = row["original_steps"]
        require(digest([moves[:n], states[: n + 1]]) == row["prefix"], "motion prefix")
    if "arm_steps" in row:
        require(
            int(row["arm_steps"]) == sum(any(v != 0 for v in m[:6]) for m in moves),
            "arm commands",
        )
        for field in ("grasped", "lifted"):
            require(row[field] == str(ep["milestones"].get(field, "")), field)
    return digest([obj["simulator"], ep["layout_hash"], states[0]]), ep["reset_sensor_hash"]


def supplementary_schedule(study, stage, receipt, rows):
    """Use recorded program order and the actual starts assigned to each job."""
    data = receipt["data"]
    by_job, panels, ordered = {}, {}, []
    for row in rows:
        key = int(row["slot"]), row["name"]
        group = by_job.setdefault(key, [])
        require(int(row["index"]) == len(group) + 1, "start order")
        group.append(row)
    trials = {}
    for job in data["jobs"]:
        slot, name = job["slot"], job["name"]
        policy = job["policy"]
        key = f"{TASK}/{slot:04d}/{name}"
        group = by_job.pop((slot, name))
        scenes = [int(r["scene"]) for r in group]
        if stage == "test":
            require(
                scenes == data["scenes"] and [r["layout"] for r in group] == data["layouts"],
                "fresh panel",
            )
        elif study == "transfer":
            require(scenes == data["panels"][slot - 1], "transfer validation")
            if name == "policy000":
                ordered.extend((f"{TASK}/starts/{seed}.bin", None) for seed in scenes)
        require(policy and all(r["policy"] == policy for r in group), "job identity")
        ordered.append((key + "/program.py", None))
        for scene, trial in zip(scenes, group, strict=True):
            path = f"{key}/{scene}.json"
            require(path not in trials, "unique execution")
            trials[path] = trial
            ordered.append((path, digest([key, scene, policy, stage == "screen"])))
        leaf = key + ("/panel.json" if stage == "test" else "/decision.json")
        panels[leaf] = {**job, "outcomes": [r["outcome"] for r in group]}
        ordered.append((leaf, None))
    require(not by_job, "unassigned rows")
    return ordered, trials, panels


def supplementary_stage(folder, study, stage, receipt, registration, initial):
    rows = supplementary_rows(folder, study, stage)
    ordered, trials, panels = supplementary_schedule(study, stage, receipt, rows)
    first = stage == "screen" or study == "confirmation"
    data = receipt["data"]
    hashes, workers, observed, starts, required = {}, {}, {}, {}, {}
    actions = wins = 0
    seal = cursor = manifest = timing = None
    for path, raw in members(folder / "evidence", stage, receipt, manifest=first):
        if path == "manifest.json":
            manifest = record(raw)
            require(
                digest(manifest) == initial
                and manifest["identity"]["registration"] == registration,
                "registration and manifest",
            )
            continue
        if path.startswith("dispatch/"):
            if Path(path).stem.isdigit():
                parts = path.split("/")
                address = "/".join([*parts[2:-2], parts[-1]])
                require(address not in workers, "unique worker record")
                workers[address] = digest(record(raw)["record"])
            continue
        name = path.removeprefix(stage + "/")
        if name.endswith(".bin"):
            require(sha(raw[32:]) == raw[:32].hex(), "public reset bytes")
            starts[int(Path(name).stem)] = (raw[32:96].decode(), sha(raw[96:]))
            if study == "transfer" and stage == "screen":
                hashes[name] = sha(raw)
        elif name.endswith("/program.py"):
            stamp = hashes[name] = sha(raw)
            leaf = name.removesuffix("program.py") + (
                "panel.json" if stage == "test" else "decision.json"
            )
            require("candidate:" + stamp == panels[leaf]["policy"], "program identity")
        elif name == "seal.json":
            seal = record(raw)
        elif name == "cursor.json":
            cursor = record(raw)
        elif name == "timing.json":
            timing = record(raw)
        else:
            obj = record(raw)
            stamp = hashes[name] = digest(obj)
            if name in panels:
                require(obj == panels[name], "panel results")
                continue
            row = trials.pop(name)
            frame = supplementary_trace(row, obj, stamp)
            scene = int(row["scene"])
            require(required.setdefault(scene, frame) == frame, "matched reset")
            observed[name] = stamp
            wins += int(obj["success"])
            actions += len(obj["episode"]["actions"])
    n = len(observed)
    require(
        first == (manifest is not None)
        and not trials
        and observed == workers
        and starts == required
        and timing == data["timing"]
        and data["executions"]
        == {"episodes": n, "actions": actions, "state_hashes": n + actions, "native": wins},
        "supplementary coverage",
    )
    require(
        chain(receipt["previous"], ordered, hashes) == cursor
        and seal == {**cursor, "summary": digest(data)} == receipt["seal"],
        "ordered supplementary seal",
    )
    return {"ordered_records": len(ordered), "executions": n, "reset_frames": len(starts)}


def verify_followups(directory=HERE):
    totals = {}
    for study, publication in SCREENS.items():
        folder = directory / study
        lock = record((folder / "registration.json").read_bytes())
        plan = [("screen", "choices")] if publication else []
        initial = binding = None
        for stage, file in [*plan, ("test", "assessment")]:
            receipt = record((folder / f"{file}.json").read_bytes())
            if initial is None:
                initial = binding = receipt["previous"]
            require(
                receipt["stage"] == stage
                and receipt["study"] == lock["id"]
                and receipt["previous"] == binding,
                "supplementary receipt",
            )
            totals[f"{study}/{stage}"] = supplementary_stage(
                folder, study, stage, receipt, digest(lock), initial
            )
            binding = digest([receipt, publication])
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all-studies", action="store_true", help="Check all nine stage journals")
    args = parser.parse_args()
    totals = verify()
    if args.all_studies:
        totals.update(verify_followups())
    print(json.dumps(totals, indent=2))
