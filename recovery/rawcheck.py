"""Independent streaming check of the four sealed journals using only the standard library.

Run from the full checkout with python3 -I -S recovery/rawcheck.py. This never extracts
a program, imports project modules, calls a model or invokes the simulator.
"""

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


def members(archive, stage, receipt):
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
                        or (stage == "survey" and name == "manifest.json")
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


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
