"""Tie a prospective Step 8 prediction to both journals and reproduce the assigned trials."""

import argparse
import csv
import json
import tempfile
from collections import Counter
from copy import deepcopy
from pathlib import Path

from evaluator import recording
from evaluator import simulator as sim
from experiments import branches, parents, records
from search import evaluation, logs
from search.resets import MatchedStarts

from . import evidence


def _prompt_hashes(prompts):
    """Check that the *only* change is the final permission, including model settings."""
    alternate = deepcopy(prompts["grasp"])
    message = alternate["messages"][-1]
    head, name, tail = message["content"].rpartition("grasp")
    if not name or tail not in (
        "(obs, mem, tick, cycle):",
        ". Preserve all other functions exactly.",
    ):
        raise ValueError("Missing grasp permission")
    message["content"] = head + "place" + tail
    if alternate != prompts["place"]:
        raise ValueError("Branch requests differ beyond the editable phase")
    return {phase: logs.digest(request) for phase, request in prompts.items()}


def _receipt(sample, root, design):
    """Include every search and commit to the exact prompts without duplicating their text."""
    manifest, _ = records.results(sample)
    frozen, _ = branches._inputs(root)
    if frozen["design"] != design or manifest["spec"] != design["collection"]:
        raise ValueError("Sampling or branch design changed")
    if manifest["code"] != frozen["code"]:
        raise ValueError("Sampling and branching used different implementations")
    cohort = parents.collect(sample)
    if frozen["cohort"] != cohort or not branches._sufficient(frozen):
        raise ValueError("Cohort differs from the planned first parents or lacks a group")
    searches = []
    for item in cohort["searches"]:
        job, first = item["job"], item["first"]
        row = dict(item)
        row["order"] = [t["phase"] for t in frozen["order"] if t["job"] == job]
        if first:
            block = cohort["evidence"][first["evidence"]]
            row["placement_failures"] = block["review"]["first_failures"]["place"]
            row["prompt_sha256"] = _prompt_hashes(block["prompts"])
        searches.append(row)
    return {
        "schema": 1,
        "created": frozen["created"],
        "collection_revision": manifest["git"]["commit"],
        "branch_revision": frozen["revision"],
        "design_sha256": logs.digest(frozen),
        "sample_sha256": logs.digest(manifest),
        "scenes": design["scenes"],
        "budget": frozen["budget"],
        "searches": searches,
    }


def predict(sample, root, design, output):
    if (
        (root / "panels").exists()
        or (root / "results.json").exists()
        or logs.read(root / "inputs.json")["responses"]
    ):
        raise ValueError("Write predictions before collecting any replies or scores")
    receipt = _receipt(sample, root, design)
    with output.open("x") as stream:
        json.dump(receipt, stream, indent=2, allow_nan=False)
        stream.write("\n")
    return receipt["design_sha256"]


def _trials(root, result, scenes):
    """Emit an explicit row even when a rejected or repeated edit has no trajectory."""
    groups = {r["job"]: (i, r) for i, r in enumerate(result["parents"])}
    for entry in result["candidates"]:
        job, index = entry["job"], entry["index"]
        group, parent = groups[job]
        for scene in scenes:
            path = root / "panels" / str(group) / str(index) / f"{scene}.json"
            episode = logs.read(path)["episode"] if path.is_file() else None
            yield {
                "job": job,
                "flagged": int(parent["flagged"]),
                "inconclusive_only": int(parent["inconclusive_only"]),
                "index": index,
                "phase": entry["phase"],
                "status": entry["status"],
                "policy": entry["policy"],
                "scene": scene,
                "executed": int(episode is not None),
                "outcome": episode["outcome"] if episode else "",
                "success": int(scene in entry["solved"]),
                "steps": len(episode["actions"]) if episode else 0,
                "milestones": ",".join(sorted(episode["milestones"])) if episode else "",
            }


def _per_parent(receipt, result):
    scores = {p["job"]: p for p in result["parents"]}
    for item in receipt["searches"]:
        job, first = item["job"], item["first"]
        row = {
            "job": job,
            "fresh": item["fresh_mutations"],
            "eligible": item["eligible"],
            "parent": first["parent"] if first else None,
            "decision": first["slot"] if first else None,
            "votes": first["votes"] if first else None,
            "failures": item.get("placement_failures"),
        }
        score = scores.get(job)
        if bool(score) != bool(first):
            raise ValueError("Scored cohort differs from predictions")
        for key in ("flagged", "inconclusive_only", "parent_rate", "difference"):
            row[key] = score[key] if score else None
        for phase in ("grasp", "place"):
            for key in ("assigned", "successes", "recovered", "lost", "rate"):
                row[f"{phase}_{key}"] = score[phase][key] if score else None
        yield row


def verify(sample, root, design, prediction):
    receipt = _receipt(sample, root, design)
    if receipt != json.loads(prediction.read_text()):
        raise ValueError("The study differs from the committed predictions")
    results = branches._verified(root)
    scenes = design["scenes"]
    strata = list(_per_parent(receipt, results))
    trials = list(_trials(root, results, scenes))
    usage = results["usage"]
    if len(trials) != usage["charged"] or sum(t["executed"] for t in trials) != usage["episodes"]:
        raise ValueError("Incomplete accounting of assigned and executed trials")
    _, search = records.results(sample)
    s = search["usage"]
    combined = {
        "assigned": sum(s[f"charged_{name}"] for name in ("search", "validation", "research"))
        + len(trials),
        "executed": sum(s[f"{name}_calls"] for name in ("search", "validation", "research"))
        + usage["episodes"],
        "actions": s["steps"] + usage["actions"],
        "live_calls": s["live_calls"] + usage["live_calls"],
        "unknown_usage": s["unknown_usage"] + usage["unknown_usage"],
        "input_tokens": s["live_input_tokens"] + usage["input_tokens"],
        "output_tokens": s["live_output_tokens"] + usage["output_tokens"],
        "active_s": search["active_s"] + results["timing"]["active_s"],
    }
    summary = {
        "design_sha256": receipt["design_sha256"],
        "collection": results["collection"],
        "paired": usage,
        "paired_time": results["timing"],
        "combined": combined,
        "phase": _outcomes(trials),
        "by_prediction": {
            group: _outcomes([t for t in trials if bool(t["flagged"]) == flag])
            for group, flag in (("flagged", True), ("unflagged", False))
        },
        "estimates": results["estimates"],
    }
    return summary, strata, trials


def _outcomes(trials):
    """Keep evaluator-only milestones separate from the primary native estimates."""
    by_phase = {}
    for phase in ("parent", "grasp", "place"):
        subset = [t for t in trials if t["phase"] == phase]
        by_phase[phase] = {
            "assigned": len(subset),
            "executed": sum(t["executed"] for t in subset),
            "outcomes": dict(Counter(t["outcome"] or t["status"] for t in subset)),
            "milestones": dict(Counter(m for t in subset for m in t["milestones"].split(",") if m)),
            "successes": sum(t["success"] for t in subset),
        }
    return by_phase


def _export(folder, summary, searches, trials):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    for name, rows in (("parents", searches), ("trials", trials)):
        if not rows:
            continue
        with (folder / f"{name}.csv").open("x", newline="") as stream:
            out = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            out.writeheader()
            out.writerows(rows)


def replay(root, *, case=None, video=None):
    """Rerun each recorded program in isolation. Optionally replay one action stream to video."""
    frozen, state = branches._inputs(root)
    task = frozen["cohort"]["summary"]["task"]
    scenes = frozen["design"]["scenes"]
    if video and not case:
        raise ValueError("Choose one recorded case for video")
    base = root / "panels"
    env = None
    counts = Counter()
    try:
        for i, (item, candidates) in enumerate(branches._programs(frozen, state)):
            seed = int(item["job"].split("/")[1])
            for j, (_, _, source) in enumerate(candidates):
                if not source:
                    continue
                for scene in scenes:
                    if case and list(case) != [seed, j, scene]:
                        continue
                    path = base / str(i) / str(j) / f"{scene}.json"
                    if not path.is_file():
                        continue
                    if env is None:
                        env = MatchedStarts(sim.make_env(task, False), base, replay=True)
                    expected = logs.read(path)
                    actual = evaluation.evaluate(env, source, scene)
                    for record in (expected, actual):
                        del record["episode"]["elapsed_s"], record["episode"]["policy_s"]
                        del record["capture"]
                    if expected != actual:
                        raise ValueError(f"Child or parent diverged at {seed}/{j}/{scene}")
                    counts["episodes"] += 1
                    counts["actions"] += len(actual["episode"]["actions"])
                    counts["successes"] += int(actual["success"])
                    if video:
                        saved, meta = recording.read(path, expected_policy=actual["policy"])
                        recording.replay(env, saved, meta, video)
    finally:
        if env is not None:
            env.close()
    if case and counts["episodes"] != 1:
        raise ValueError("Choose an executed case by search seed, candidate index and scene")
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("predict", "verify", "replay"):
        sub = commands.add_parser(action)
        kind = "directory" if action == "predict" else "tar.xz archive"
        sub.add_argument("sample", type=Path, help=f"parent collection {kind}")
        sub.add_argument("paired", type=Path, help=f"paired edit {kind}")
        sub.add_argument("design", type=Path, help="prospective paired design")
        sub.add_argument("prediction", type=Path, help="prediction JSON")
        if action == "verify":
            sub.add_argument("--output", type=Path, help="write tables to a new directory")
        if action == "replay":
            sub.add_argument("--case", type=int, nargs=3, metavar=("SEED", "INDEX", "SCENE"))
            sub.add_argument("--video", type=Path)
    args = parser.parse_args()
    design = branches.read(args.design)
    if args.action == "predict":
        print(predict(args.sample, args.paired, design, args.prediction))
        return
    with tempfile.TemporaryDirectory() as work:
        sample, root = Path(work) / "sample", Path(work) / "paired"
        evidence.unpack(args.sample, sample)
        evidence.unpack(args.paired, root)
        summary, searches, trials = verify(sample, root, design, args.prediction)
        if args.action == "replay":
            checked = replay(root, case=args.case, video=args.video)
            if args.case is None and checked.get("episodes", 0) != summary["paired"]["episodes"]:
                raise ValueError("Replayed episode count disagrees with journals")
            print(json.dumps(checked, indent=2))
        else:
            if args.output:
                _export(args.output, summary, searches, trials)
            print(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
