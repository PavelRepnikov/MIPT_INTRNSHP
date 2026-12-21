"""Explore availability of the public measurements. No controller or model is run."""

import argparse
import hashlib
from pathlib import Path
from types import SimpleNamespace

from evaluator import protocol, recording, vision
from evaluator import simulator as sim
from evaluator.rollout import Episode
from experiments import records
from search import logs

from . import check, collect, evolution, movies, registry, results, sensors
from . import design as d

PLAN = d.HERE / "SENSOR_CHECK.md"
OUT = d.HERE / "estimates.json"
TABLE = results.DATA / "estimates.csv"
SUBJECTS = {
    "peg": ("peg",),
    "kits": ("piece",),
    "assembly": ("insert", "cap"),
    "hang": ("frame", "wrench"),
}
SCENE = ("kits", "test", 96, 474889433)


def availability(key, obs):
    readings = [vision.landmarks(obs, obj) or {} for obj in SUBJECTS[key]]
    poses = [r.get("pose") is not None for r in readings]
    targets = [r.get("target") is not None for r in readings]
    target = any(targets) if key == "assembly" else targets[0]
    return {
        "pose": poses[0],
        "target": targets[0],
        "pose_2": poses[1] if len(poses) > 1 else None,
        "target_2": targets[1] if len(poses) > 1 else None,
        "complete": all(poses) and target,
    }


def coverage(rows):
    test = rows[0]["phase"] == "test"
    counts = {"n": len(rows)}
    for field in ("pose", "target", "pose_2", "target_2", "complete"):
        if rows[0][field] is not None:
            counts[field] = sum(r[field] for r in rows)
    if test:
        for label, flag in (("present", True), ("incomplete", False)):
            selected = [r for r in rows if r["complete"] is flag]
            counts[label] = {
                "n": len(selected),
                **{
                    arm: {
                        "wins": sum(r[arm] == "success" for r in selected),
                        "faults": sum(r[arm] in sensors.FAULTS for r in selected),
                    }
                    for arm in d.ARMS
                },
            }
    return counts


def matched(root, key, stage, version, seed, outcome, start):
    path = collect.path_for(root / stage / key, version["policy"], seed)
    packet = logs.read(path)
    binding = packet["binding"]
    d.check(
        (binding["task"], binding["policy"], binding["seed"]) == (key, version["policy"], seed),
        "reset identity",
    )
    observed = collect.inspect(packet, binding, start)
    d.check(observed["result"] == outcome, "journal outcome")
    return packet


def scan(root):
    """Match one original execution per reset and both primary arms at test."""
    check.verify()
    plan = registry.verify(history=False)["plan"]
    journal = logs.read(results.DATA / "journal.json")
    rows, selected, groups = [], {}, {}
    for key in d.TASKS:
        versions = {
            v["name"]: v for _, v in evolution.variants(results.all_rows(journal, key).values())
        }
        first = next(v for v in versions.values() if "-prefix-" in v["name"])
        frames = root / "frames" / key
        for phase, n in d.SIZES.items():
            stage = "prefix" if phase == "train" else phase
            data = journal["decisions"][stage][key]
            seeds = plan["layouts"][key][phase]
            d.check(len(set(seeds)) == n, "all layouts")
            block = []
            for index, seed in enumerate(seeds):
                start = collect.reset(frames, seed)
                choices = data.get("selected", {})
                trials, names = {}, {}
                for arm in d.ARMS if phase == "test" else ("witness",):
                    v = versions[choices[arm]] if phase == "test" else first
                    label = arm if phase == "test" else v["name"]
                    outcomes = v["train"] if phase == "train" else data["outcomes"][label]
                    trials[arm] = matched(
                        root, key, stage, v, seed, outcomes[index]["result"], start
                    )
                    names[arm] = v["name"]
                raw = (frames / "starts" / f"{seed}.bin").read_bytes()[96:]
                d.check(hashlib.sha256(raw).hexdigest() == start[1], "measured frame")
                obs = protocol.decode(raw, False)
                row = {
                    "task": key,
                    "phase": phase,
                    "index": index,
                    "seed": seed,
                    "physical": start[0],
                    "sensor": start[1],
                    **availability(key, obs),
                    **{
                        a: trials[a]["result"]["episode"]["outcome"] if a in trials else ""
                        for a in d.ARMS
                    },
                }
                block.append(row)
                if (key, phase, index, seed) == SCENE:
                    selected = {a: (row, names[a], trials[a]) for a in d.ARMS}
            groups[f"{key}/{phase}"] = coverage(block)
            rows.extend(block)
    d.check(len({r["physical"] for r in rows}) == len(rows) == 600, "unique resets")
    d.check(tuple(selected) == d.ARMS, "planned discrepancy")
    return results.tabular(rows), groups, selected


def observe_kit(root, selected):
    env = sim.make_env(d.TASKS["kits"], False)
    streams = {}
    try:
        for arm, (_, _, packet) in selected.items():
            result = packet["result"]
            stream = []

            def observe(obs, stream=stream):
                # Apply the same numeric serialization as a policy worker.
                public = protocol.decode(protocol.encode(obs, False), False)
                reading = availability("kits", public)
                stream.append((int(reading["pose"]), int(reading["target"])))

            wrapped = movies.Instrumented(
                env, root / "frames" / "kits", SimpleNamespace(observe=observe)
            )
            recording.replay(wrapped, Episode(**result["episode"]), result["simulator"])
            streams[arm] = {
                key: "".join(str(pair[i]) for pair in stream)
                for i, key in enumerate(("pose", "target"))
            }
    finally:
        env.close()
    return streams


def discrepancy(selected, streams):
    details = {}
    actions = []
    d.check(set(streams) == set(selected) == set(d.ARMS), "both original programs")
    for arm in d.ARMS:
        row, name, packet = selected[arm]
        ep = packet["result"]["episode"]
        d.check(ep["outcome"] == "policy_error" and ep["seed"] == SCENE[3], "original worker stop")
        actions.append(ep["actions"])
        n = len(actions[-1])
        stream = streams[arm]
        d.check(set(stream) == {"pose", "target"}, "sensor channels")
        for field, bits in stream.items():
            d.check(
                type(bits) is str
                and len(bits) == n + 1
                and set(bits) <= {"0", "1"}
                and bits[0] == str(int(row[field])),
                "all kit frames from reset",
            )
        details[arm] = {
            "version": name,
            "record": logs.digest(packet),
            "actions": n,
            "frames": n + 1,
            "pose": stream["pose"].count("1"),
            "target": stream["target"].count("1"),
        }
    shared = list(zip(*actions, strict=False))
    diff = next((i for i, (a, b) in enumerate(shared) if a != b), len(shared))
    return {
        "index": SCENE[2],
        "seed": SCENE[3],
        "common_action_prefix": diff,
        "overlap": len(shared),
        "programs": details,
        "streams": streams,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--publish", action="store_true")
    mode.add_argument(
        "--verify", action="store_true", help="recompute resets, check stored streams offline"
    )
    mode.add_argument("--repeat", action="store_true", help="also replay both kit trajectories")
    args = parser.parse_args()
    if args.publish:
        d.check(not OUT.exists() and not TABLE.exists(), "fresh estimate report")
    table, groups, selected = scan(args.root)
    streams = (
        logs.read(OUT)["scene"]["streams"] if args.verify else observe_kit(args.root, selected)
    )
    report = {
        "plan": records.file_hash(PLAN),
        "code": records.file_hash(Path(__file__)),
        "evaluator": logs.code_hash(),
        "test": logs.digest(logs.read(d.RECEIPTS["test"])),
        "table": hashlib.sha256(table).hexdigest(),
        "subjects": {k: list(v) for k, v in SUBJECTS.items()},
        "groups": groups,
        "scene": discrepancy(selected, streams),
    }
    if args.publish:
        with TABLE.open("xb") as file:
            file.write(table)
        logs.write(OUT, report)
    d.check(TABLE.read_bytes() == table and logs.read(OUT) == report, "estimate report")
    print(
        "Verified 600 paired public resets.",
        "Checked stored frame counts."
        if args.verify
        else "Replayed both original kit action streams.",
    )


if __name__ == "__main__":
    main()
