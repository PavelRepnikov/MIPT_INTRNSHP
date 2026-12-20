"""Inspect or replay one sealed episode. Neither the model nor its policy runs here."""

import argparse
import json
from pathlib import Path

from evaluator import recording
from evaluator import simulator as sim
from evaluator.rollout import Episode
from search import logs
from search.resets import MatchedStarts

from . import collect, evolution, registry, run, sensors
from . import design as d


def resolve(rows, decisions, stage, label, index):
    """Test assignments use a pool label. All earlier assignments use the exact version."""
    panel = "train" if stage in ("prefix", "fork") else stage
    d.check(0 <= index < d.SIZES[panel], "zero-based layout index")
    if panel == "train":
        rows = decisions["rows"]
    versions = {v["name"]: v for _, v in evolution.variants(rows.values())}
    if panel == "test":
        d.check(label in d.CHOICES, "test pool")
        name = decisions["selected"][label]
    else:
        name = label
    d.check(name in versions, "executed version in this stage")
    version = versions[name]
    if panel == "train":
        outcome = version["train"][index]
    else:
        outcome = decisions["outcomes"][label][index]
    d.check(outcome["result"] != "interrupted", "recorded action stream")
    return panel, version, outcome


def load(root, key, stage, label, index):
    context = registry.context(stage, history=False)
    plan, parent, prior = context
    receipt = logs.read(d.RECEIPTS[stage])
    d.check(receipt["previous"] == parent, "receipt chain")
    # Bind this file to the published per-task decision and episode digest chain.
    # This reconstructs requests and decisions from data without executing model code.
    d.check(run.once(context, root, stage, key) == receipt["tasks"][key], "task journal")
    decisions = registry.load(root, stage, key, {stage: receipt})
    rows = registry.history_for(root, stage, key, prior)
    panel, version, expected = resolve(rows, decisions, stage, label, index)
    seed = plan["layouts"][key][panel][index]
    path = collect.path_for(root / stage / key, version["policy"], seed)
    item = logs.read(path)
    result = item["result"]
    public = sensors.public(result)
    d.check(
        item["binding"]["previous"] == parent
        and result["policy"] == version["policy"]
        and result["episode"]["seed"] == seed
        and {k: public[k] for k in expected} == expected,
        "recorded episode",
    )
    return version["name"], result


def timeline(result):
    """Each action is aligned with the hand state and optional reading before that action."""
    ep = result["episode"]
    notes = result["notes"] or {}
    readings = {
        event[0]: event[1:] for event in notes.get("events", []) if notes.get("status") == "matched"
    }
    states = result["hand"]
    d.check(len(states) == len(ep["actions"]) + 1, "one more state than actions")
    sequence = []
    for i, hand in enumerate(states):
        row = {
            "step": i,
            "hand_and_gap_mm": hand,
            "milestones_at_state": [k for k, t in ep["milestones"].items() if t == i],
        }
        if i < len(ep["actions"]):
            row["action"] = ep["actions"][i]
            if i in readings:
                row["model_tag_and_values"] = readings[i]
        sequence.append(row)
    return sequence


def simulate(root, key, result, video):
    env = sim.make_env(d.TASKS[key], False)
    try:
        frozen = MatchedStarts(env, root / "frames" / key, replay=True)
        recording.replay(frozen, Episode(**result["episode"]), result["simulator"], video)
    finally:
        env.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=d.TASKS)
    parser.add_argument("label", help="Test pool, or full version ID for earlier stages")
    parser.add_argument("--stage", choices=d.STAGES, default="test")
    parser.add_argument("--index", type=int, default=0, help="Zero-based layout index")
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--timeline", type=Path, help="New JSON file of all steps, including reset")
    parser.add_argument("--simulate", action="store_true", help="Check all simulator states")
    parser.add_argument("--video", type=Path, help="New MP4 file, implies --simulate")
    args = parser.parse_args()
    version, result = load(args.root, args.task, args.stage, args.label, args.index)
    ep = result["episode"]
    summary = {
        "stage": args.stage,
        "task": args.task,
        "assignment": args.label,
        "index": args.index,
        "seed": ep["seed"],
        "version": version,
        "policy": result["policy"],
        "execution": sensors.public(result),
        "private_milestones": ep["milestones"],
    }
    if args.timeline:
        d.check(args.timeline.suffix == ".json", "timeline file extension")
        recording.write_json(args.timeline, {**summary, "timeline": timeline(result)})
    if args.simulate or args.video:
        simulate(args.root, args.task, result, args.video)
        summary["replayed_actions"] = len(ep["actions"])
    print(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
