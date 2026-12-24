"""Replay each D2 success and ask whether the parts stay aligned without the robot."""

import argparse
import math
import multiprocessing
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from evaluator import recording
from evaluator.rollout import Episode
from search import logs
from search.resets import MatchedStarts
from study import register

from . import check, collect, examples, results
from . import design as d

KEY = "assembly"
PARTS = ("base", "piece_1", "piece_2")
PLAN = d.HERE / "ASSEMBLY_CHECK.md"
OUT = d.HERE / "settling.json"
CSV = results.DATA / "settling.csv"
STEPS = 500
STRIDE = 25


def distances(positions, axes, height):
    """Report goal margins in millimetres and the unoriented angle of the local X axes."""
    base, first, second = positions
    cosine = abs(float(np.dot(axes[1], axes[2])))
    return {
        "base_insert_mm": float(np.linalg.norm(base[:2] - first[:2])) * 1000,
        "insert_cap_mm": float(np.linalg.norm(first[:2] - second[:2])) * 1000,
        "cap_error_mm": float(second[2] - (base[2] + 0.08)) * 1000,
        "insert_z_mm": float(first[2] - height) * 1000,
        "angle_deg": math.degrees(math.acos(min(1.0, cosine))),
    }


def aligned(values):
    return (
        values["base_insert_mm"] < 20.0
        and values["insert_cap_mm"] < 20.0
        and abs(values["cap_error_mm"]) < 20.0
    )


def measure(native):
    sim = native.sim
    ids = [native.obj_body_id[k] for k in PARTS]
    poses = sim.data._data.xpos[ids]
    normals = sim.data._data.xmat[ids].reshape(3, 3, 3)[:, :, 0]
    values = distances(poses, normals, native.table_offset[2])
    d.check(all(math.isfinite(x) for x in values.values()), "finite assembly measurements")
    d.check(aligned(values) == bool(native._check_success()), "native D2 agreement")
    return values


def settle(native):
    """Only for a disposable environment. Its next reset rebuilds the entire model."""
    import mujoco

    model, state = native.sim.model._model, native.sim.data._data
    root = model.body(native.robots[0].robot_model.root_body).id
    robot = model.body_rootid[model.geom_bodyid] == root
    d.check(
        model.npair == 0
        and root > 0
        and robot.any()
        and model.opt.timestep == 0.002
        and model.opt.gravity[2] < 0
        and not any(root == model.body_rootid[native.obj_body_id[k]] for k in PARTS),
        "D2 dynamics",
    )
    # Remove robot collision pairs. Preserve the three free bodies, table, gravity,
    # positions and velocities. This does not execute a policy or call env.step.
    model.geom_contype[robot] = 0
    model.geom_conaffinity[robot] = 0
    state.ctrl[:] = 0.0
    state.qfrc_applied[:] = 0.0
    state.xfrc_applied[:] = 0.0
    start = state.time
    sample = []
    mujoco.mj_forward(model, state)
    for i in range(1, STEPS + 1):
        mujoco.mj_step(model, state)
        d.check(not np.any(robot[state.contact.geom]), "robot-free contacts")
        if i % STRIDE == 0:
            mujoco.mj_forward(model, state)
            d.check(not np.any(robot[state.contact.geom]), "no sampled robot contacts")
            sample.append(measure(native))
    d.check(abs(state.time - start - 1.0) < 1e-8, "one second of free dynamics")
    return sample


def jobs(root):
    """Verify coverage against every successful assignment, including repeated test choices."""
    check.verify()
    journal = logs.read(results.DATA / "journal.json")
    versions = {
        v["name"]: v["policy"]
        for row in results.all_rows(journal, KEY).values()
        for v in row["versions"]
    }
    layouts = logs.read(d.LOCK)["plan"]["layouts"][KEY]
    expected = {}
    for stage in d.STAGES:
        rows = journal["decisions"][stage][KEY]
        assignments = (
            {v["name"]: v["train"] for r in rows["rows"].values() for v in r["versions"]}
            if stage in ("prefix", "fork")
            else rows["outcomes"]
        )
        panel = "train" if stage in ("prefix", "fork") else stage
        for label, trials in assignments.items():
            name = rows["selected"][label] if stage == "test" else label
            for i, t in enumerate(trials):
                if t["result"] == "success":
                    expected[stage, label, i] = (name, versions[name], layouts[panel][i])
    distinct = {}
    for t in examples.load():
        if t["task"] != KEY or t["outcome"] != "success":
            continue
        stage, index, seed = t["stage"], int(t["index"]), int(t["seed"])
        d.check(
            expected.pop((stage, t["assignment"], index), None)
            == (t["version"], t["policy"], seed),
            "successful D2 assignment",
        )
        record = t["record"]
        item = {
            "stage": stage,
            "record": record,
            "policy": t["policy"],
            "index": index,
            "seed": seed,
            "commands": int(t["steps"]),
            "version": t["version"],
        }
        if record not in distinct:
            path = collect.path_for(root / stage / KEY, t["policy"], seed)
            packet = logs.read(path)
            ep = packet["result"]["episode"]
            d.check(
                logs.digest(packet) == record
                and packet["result"]["policy"] == t["policy"]
                and ep["task"] == d.TASKS[KEY]
                and ep["seed"] == seed
                and ep["outcome"] == "success"
                and len(ep["actions"]) == item["commands"],
                "successful D2 record",
            )
            distinct[record] = {**item, "assignments": []}
        current = distinct[record]
        d.check(
            all(current[k] == v for k, v in item.items() if k != "version"),
            "one replay per success",
        )
        current["assignments"].append(t["assignment"])
    d.check(not expected, "complete D2 coverage")
    return list(distinct.values())


def replay(root, job):
    original = logs.read(collect.path_for(root / job["stage"] / KEY, job["policy"], job["seed"]))
    d.check(logs.digest(original) == job["record"], "replay receipt")
    item = original["result"]
    env = MatchedStarts(collect._env, root / "frames" / KEY, replay=True)
    recording.replay(env, Episode(**item["episode"]), item["simulator"])
    before = measure(env.native)
    d.check(aligned(before), "recorded goal")
    return {**job, "before": before, "samples": settle(env.native)}


def simulate(root, schedule, workers, cache):
    with (
        logs.locked(root),
        ProcessPoolExecutor(
            max_workers=workers,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=collect.initialize,
            initargs=(KEY,),
        ) as pool,
    ):
        folder = root / "settling"
        if cache:
            folder.mkdir(exist_ok=True)
        used = {}
        todo = []
        for job in schedule:
            path = folder / (job["record"] + ".json")
            if cache and path.exists():
                used[job["record"]] = logs.read(path)
            else:
                todo.append(job)
        for i in range(0, len(todo), workers):
            if (root / "PAUSE").exists():
                raise collect.Paused("Paused between diagnostic replays")
            futures = [pool.submit(replay, root, job) for job in todo[i : i + workers]]
            for f in futures:
                value = f.result()
                print(value["version"], value["index"], pattern(value), flush=True)
                used[value["record"]] = value
                if cache:
                    logs.write(folder / (value["record"] + ".json"), value)
        return [used[job["record"]] for job in schedule]


def pattern(row):
    return "".join("S" if aligned(s) else "M" for s in row["samples"])


def tabulate(schedule, observations):
    table = []
    for job, row in zip(schedule, observations, strict=True):
        d.check(
            {k: row[k] for k in job} == job
            and len(row["samples"]) == STEPS // STRIDE
            and aligned(row["before"]),
            "diagnostic identity and length",
        )
        for sample in [row["before"], *row["samples"]]:
            d.check(
                all(math.isfinite(x) for x in sample.values()) and 0 <= sample["angle_deg"] <= 90,
                "finite observations",
            )
        status = pattern(row)
        table.append(
            {
                **job,
                "assignments": " ".join(job["assignments"]),
                "checks": status,
                "first_loss_ms": (status.index("M") + 1) * 50 if "M" in status else None,
                "after_1s": status[-1] == "S",
                "every_sample": "M" not in status,
                **{
                    f"{name}_{label}": round(v, 5)
                    for label, sample in (("start", row["before"]), ("end", row["samples"][-1]))
                    for name, v in sample.items()
                },
            }
        )
    return table


def summary(table):
    return {
        "replays": len(table),
        "commands": sum(r["commands"] for r in table),
        "additional_physics_steps": len(table) * STEPS,
        "after_1s": sum(r["after_1s"] for r in table),
        "every_sample": sum(r["every_sample"] for r in table),
        "by_stage": dict(Counter(r["stage"] for r in table)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=3)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--verify", action="store_true", help="Recount saved measurements without physics"
    )
    mode.add_argument(
        "--repeat", action="store_true", help="Reproduce the measurements in simulation"
    )
    args = parser.parse_args()
    digest = logs.digest(logs.read(d.RECEIPTS["test"]))
    schedule = jobs(args.root)
    writing = not (args.verify or args.repeat)
    if writing:
        register.publication(d.RECEIPTS["test"])
        register.publication(PLAN)
        d.check(not OUT.exists() and not CSV.exists(), "new settling outputs")
    observations = (
        logs.read(OUT)["episodes"]
        if args.verify
        else simulate(args.root, schedule, args.workers, cache=writing)
    )
    table = tabulate(schedule, observations)
    content = {"test": digest, "episodes": observations, "summary": summary(table)}
    if writing:
        logs.write(OUT, content)
        with CSV.open("xb") as file:
            file.write(results.tabular(table))
    d.check(
        logs.read(OUT) == content and CSV.read_bytes() == results.tabular(table),
        "settling reconstruction",
    )
    print(content["summary"])


if __name__ == "__main__":
    main()
