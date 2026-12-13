"""Audit the measured tip at placement onset using only replayed public observations."""

import argparse
import json
from pathlib import Path
from statistics import median

import numpy as np

from evaluator import recording, robot, vision
from evaluator import simulator as sim
from evaluator.rollout import run_episode
from experiments import records
from search import logs, variation
from search.repair import rules, tracking

from .repair_pilot import ContactAudit


def boundaries(driver, actions):
    """The source caches FK at the last of several consecutive hold-close commands."""
    close = robot.gripper(robot.CLOSE).tolist()
    holds = [
        i
        for i, (phase, command) in enumerate(zip(driver, actions, strict=True))
        if phase == 1 and command == close
    ]
    ends = [i for i in holds if i - 1 in holds and i + 1 not in holds]
    if len(ends) != 1 or 3 not in driver or ends[0] >= driver.index(3):
        raise ValueError("Expected the registered closure followed by placement")
    return ends[0], driver.index(3)


def _tip(pose, size, target):
    point = pose[:3, 3] + pose[:3, 0] * size[0]
    offset = target[:3, :3].T @ (point - target[:3, 3])
    return [round(1000 * float(x), 2) for x in offset]


def observe(env, path, policy, *, compare=False, entry=False):
    saved, meta = recording.read(path, expected_policy=policy)
    if meta != sim.metadata(env, False):
        raise ValueError("Replay needs matching simulator settings")
    original = logs.read(path)
    grip, place = boundaries(original["driver"], saved.actions)
    observer = tracking.Diagnosis(sim.PEG, camera=True, entry=entry) if compare or entry else None
    frames = {}
    index = 0

    def capture(obs):
        nonlocal index
        if observer:
            if index:
                observer.phases.append(original["driver"][index - 1])
            observer(obs)
        if index == 0:
            frames["start"] = vision.landmarks(obs, "peg")
        if index == grip:
            frames["closure"] = robot.fk(obs.qpos)
        if index == place:
            start = frames["start"]
            if start is not None and start["target"] is not None:
                relative = np.linalg.inv(frames["closure"]) @ start["pose"]
                predicted = robot.fk(obs.qpos) @ relative
                held = vision.track_peg(obs, predicted, start["half"])
                if held is None:
                    held = vision.peg.rear(obs, predicted, start["half"])
                frames["predicted"] = _tip(predicted, start["half"], start["target"])
                if held is not None:
                    frames["measured"] = _tip(held, start["half"], start["target"])
        index += 1

    stream = iter(saved.actions)
    check = run_episode(
        env,
        lambda obs: next(stream, None),
        seed=saved.seed,
        max_steps=saved.limit,
        physics_only=False,
        on_frame=capture,
    )
    for field in (
        "actions",
        "layout_hash",
        "state_hashes",
        "reset_sensor_hash",
        "milestones",
        "outcome",
    ):
        if getattr(saved, field) != getattr(check, field):
            raise ValueError(f"{field} diverged on scene {saved.seed}")
    result = {
        "scene": saved.seed,
        "closure_tick": grip,
        "placement_tick": place,
        "predicted_mm": frames.get("predicted"),
        "measured_mm": frames.get("measured"),
        "first_fixture_contacts": dict(env.touches),
    }
    if observer:
        # Reuse the actual executed phase tags. The two observers see the
        # same public frames. Private contacts only enter the audit output.
        if observer.phases != original["driver"]:
            raise ValueError(f"Driver tags diverged on scene {saved.seed}")
        updated, cost = observer.finish(saved.outcome, original["monitor"])
        old = original["diagnosis"]
        if entry and updated["first"] == "place":
            if updated["entry_tick"] != place:
                raise ValueError(f"Placement frame diverged on scene {saved.seed}")
            result["entry"] = {
                "stable": updated["stable"],
                "result": updated["clearance"]["result"],
                "grasp_mm": updated.get("grasp_mm"),
                "ik_calls": cost["ik_calls"],
            }
            # Recompute the terminal comparator from the same unmodified track.
            terminal, cost["ik_calls"] = observer.track.result(
                observer.profile, observer.phases, camera=True
            )
            if terminal["first"] != updated["first"]:
                raise ValueError(f"Failure phase changed on scene {saved.seed}")
            updated = {**terminal, "driver_steps": updated["driver_steps"]}
        if {k: v for k, v in old.items() if k != "clearance"} != {
            k: v for k, v in updated.items() if k != "clearance"
        }:
            raise ValueError(f"The public diagnosis changed on scene {saved.seed}")
        result.update(
            outcome=saved.outcome,
            first=updated["first"],
            stable=updated.get("stable", False),
            fingers=old.get("clearance", {}).get("result"),
            camera=updated.get("clearance", {}).get("result"),
            ik_calls=cost["ik_calls"],
        )
    return result


def summarize(rows):
    seen = [r["measured_mm"] for r in rows if r["measured_mm"] is not None]
    centers = [round(median(v), 2) for v in zip(*seen, strict=True)] if seen else None
    return {"visible": len(seen), "median_mm": centers, "trials": rows}


def review(rows, field):
    """Apply the original voting rule without sending anything to a model."""
    trials = [
        {
            "seed": row["scene"],
            "feedback": {
                "outcome": row["outcome"],
                "diagnosis": {
                    "reached": [],
                    "first": row["first"],
                    "stable": row.get("entry", {}).get("stable")
                    if field == "entry"
                    else row["stable"],
                    "clearance": row.get("entry", {})
                    if field == "entry"
                    else {"result": row[field]},
                },
            },
        }
        for row in rows
    ]
    evidence = rules.review(trials)
    return {k: evidence[k] for k in ("phase", "grasp_votes", "redirect")}


def audit(root, method, slots, *, compare=False, entry=False):
    manifest, result = records.results(root)
    if (
        method not in variation.METHODS
        or method == "postlift"
        or manifest.get("parent") != variation.PARENT
    ):
        raise ValueError("Choose a local closure-based measurement sweep")
    jobs = [j for j in result["jobs"] if j["task"] == sim.PEG and j["method"] == method]
    if len(jobs) != 1:
        raise ValueError("Expected one search for the requested method")
    job = jobs[0]
    if len(set(slots)) != len(slots) or any(not 1 <= s <= len(job["variants"]) for s in slots):
        raise ValueError("Use distinct slots within the recorded sweep")
    folder = root / "searches" / job["key"]
    env = ContactAudit(sim.make_env(sim.PEG, False), folder, replay=True)
    data = {"design": manifest["spec"]["id"], "method": method, "slots": {}}
    try:
        for slot in slots:
            policy = job["variants"][slot - 1]["policy"]
            rows = [
                observe(
                    env,
                    logs.folder(folder, slot) / f"{s}.json",
                    policy,
                    compare=compare,
                    entry=entry,
                )
                for s in manifest["spec"]["tasks"][sim.PEG]["search"]
            ]
            data["slots"][str(slot)] = summarize(rows)
            if compare or entry:
                fields = ["fingers", "camera"]
                if entry:
                    fields.append("entry")
                data["slots"][str(slot)]["permissions"] = {
                    body: review(rows, body) for body in fields
                }
            print(f"Verified {method} slot {slot}", flush=True)
    finally:
        env.close()
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--method", default="closure")
    parser.add_argument("--slots", type=int, nargs="+", default=[4, 8])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument(
        "--placement-entry",
        action="store_true",
        help="compare terminal and pre-placement camera checks on the same observations",
    )
    parser.add_argument(
        "--compare-clearance",
        action="store_true",
        help="also recompute geometry with the camera housing",
    )
    args = parser.parse_args()
    data = audit(
        args.root,
        args.method,
        args.slots,
        compare=args.compare_clearance,
        entry=args.placement_entry,
    )
    if args.reference and data != json.loads(args.reference.read_text()):
        parser.error("Sensor measurements differ from the reference")
    if args.output:
        recording.write_json(args.output, data)
    for k, item in data["slots"].items():
        print(
            f"Slot {k} · {item['visible']}/{len(item['trials'])} visible · median XYZ in mm {item['median_mm']}"
        )


if __name__ == "__main__":
    main()
