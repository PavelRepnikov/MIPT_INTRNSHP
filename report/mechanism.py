"""Tie a prospective Step 8 prediction to both journals and reproduce the assigned trials."""

import argparse
import csv
import difflib
import hashlib
import json
import tempfile
from collections import Counter
from copy import deepcopy
from itertools import zip_longest
from pathlib import Path

from evaluator import recording, sandbox
from evaluator import simulator as sim
from experiments import branches, parents, records
from search import evaluation, logs, population, program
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


def _action_change(parent, child):
    """Compare recorded, executed commands only for complete, error-free pairs."""
    if not parent or not child or any(t["outcome"] in evaluation.ERRORS for t in (parent, child)):
        return None, None
    for step, (a, b) in enumerate(zip_longest(parent["actions"], child["actions"]), 1):
        if a != b:
            return 0, step
    return 1, None


def _trials(root, result, scenes):
    """Emit an explicit row even when a rejected or repeated edit has no trajectory."""
    groups = {r["job"]: (i, r) for i, r in enumerate(result["parents"])}
    anchors = {}
    for entry in result["candidates"]:
        job, index = entry["job"], entry["index"]
        group, parent = groups[job]
        for scene in scenes:
            path = root / "panels" / str(group) / str(index) / f"{scene}.json"
            episode = logs.read(path)["episode"] if path.is_file() else None
            complete = episode if entry["status"] == "evaluated" else None
            same, change = _action_change(anchors.get((job, scene)), complete)
            if index == 0:
                anchors[job, scene] = complete
            elif (job, scene) not in anchors:
                raise ValueError("Missing unchanged parent in the paired schedule")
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
                "identical_actions": same,
                "first_change_step": change,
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
        if phase != "parent":
            by_phase[phase].update(
                comparable=sum(t["identical_actions"] is not None for t in subset),
                identical_actions=sum(t["identical_actions"] == 1 for t in subset),
            )
    return by_phase


def request_rows(root, trials):
    """One row per billed call, including unchanged functions and lost replies."""
    frozen, state = branches._inputs(root)
    (task,) = frozen["design"]["collection"]["tasks"].values()
    single = task.get("prompt_profile") in population.PATCH_PROFILES
    index = Counter()
    seen = {}
    scheduled = {(t["job"], t["index"]): t for t in trials if t["index"]}
    replies = zip(frozen["order"], state["responses"], strict=True)
    for position, (turn, reply) in enumerate(replies, 1):
        job, phase = turn["job"], turn["phase"]
        index[job] += 1
        trial = scheduled.pop((job, index[job]))
        if trial["phase"] != phase:
            raise ValueError("Mismatched paired request and candidate")
        block = frozen["cohort"]["evidence"][turn["evidence"]]
        response = hashlib.sha256(reply["source"].encode()).hexdigest() if reply else None
        reason = None
        if trial["status"] == "invalid":
            if reply["finish_reason"] != "stop":
                reason = "truncated"
            else:
                try:
                    program.validate(
                        reply["source"],
                        anchor=block["source"].encode(),
                        allowed=phase,
                        single=single,
                    )
                except ValueError as exc:
                    unchanged = str(exc) == f"Change only {phase}. Changed phases: none."
                    reason = "unchanged" if unchanged else "rejected"
                else:
                    raise ValueError("Unable to reproduce rejected edit")
        yield {
            "request": position,
            "job": job,
            "index": index[job],
            "phase": phase,
            "flagged": trial["flagged"],
            "status": trial["status"],
            "rejection": reason,
            "prompt_sha256": logs.digest(block["prompts"][phase]),
            "reply_sha256": response,
            "repeat_of": seen.get(response),
            "input_tokens": reply["input_tokens"] if reply else None,
            "output_tokens": reply["output_tokens"] if reply else None,
        }
        if response:
            seen.setdefault(response, position)
    if scheduled:
        raise ValueError("A paired candidate has no matching request")


def _export(folder, summary, searches, trials, *, root):
    edits = list(request_rows(root, trials))
    if len(edits) != summary["paired"]["live_calls"]:
        raise ValueError("Request count differs from the paired search")
    for metric in ("input_tokens", "output_tokens"):
        if sum(r[metric] or 0 for r in edits) != summary["paired"][metric]:
            raise ValueError(f"{metric} differs from paired request ledger")
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    for name, rows in (("parents", searches), ("trials", trials), ("requests", edits)):
        if not rows:
            continue
        with (folder / f"{name}.csv").open("x", newline="") as stream:
            out = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            out.writeheader()
            out.writerows(rows)


def _sources(root):
    """Reconstruct inert source text and changes from a verified paired journal."""
    frozen, state = branches._inputs(root)
    decisions = {(r["job"], r["index"]): r for r in branches._verified(root)["candidates"]}
    for selected, candidates in branches._programs(frozen, state):
        job = selected["job"]
        seed = int(job.split("/")[1])
        parent = candidates[0][2]
        for index, (phase, _, source) in enumerate(candidates):
            decision = decisions[job, index]
            row = {k: decision[k] for k in ("job", "index", "phase", "policy", "status")}
            change = ""
            if source is not None:
                if sandbox.identifier(source) != row["policy"]:
                    raise ValueError(f"{job}/{index} source differs from the scored program")
                if index:
                    diff = difflib.unified_diff(
                        parent.decode().splitlines(keepends=True),
                        source.decode().splitlines(keepends=True),
                        fromfile=f"{seed}-0-parent.py.txt",
                        tofile=f"{seed}-{index}-{phase}.py.txt",
                    )
                    change = "".join(diff)
            yield row, f"{seed}-{index}-{phase}", source, change


def review(root):
    """Include just the parent and each scored change in the offline case viewer."""
    return {
        (row["job"], row["index"]): {"policy": row["policy"], "text": change or source.decode()}
        for row, _, source, change in _sources(root)
        if source is not None
    }


def export_programs(root, folder):
    """Write verified program text and child diffs to separate files."""
    items = list(_sources(root))
    folder.mkdir(parents=True, exist_ok=False)
    rows = []
    for row, stem, source, change in items:
        row.update(source="", change="")
        if source is not None:
            row["source"] = f"{stem}.py.txt"
            (folder / row["source"]).write_bytes(source)
            if change:
                row["change"] = f"{stem}.diff"
                (folder / row["change"]).write_text(change)
        rows.append(row)
    with (folder / "programs.csv").open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


def replay(root, *, case=None, video=None, measurements=None, lifts=None):
    """Rerun each recorded program in isolation. Optionally replay one action stream to video."""
    frozen, state = branches._inputs(root)
    task = frozen["cohort"]["summary"]["task"]
    scenes = frozen["design"]["scenes"]
    if video and not case:
        raise ValueError("Choose one recorded case for video")
    if video:
        if video.exists():
            raise FileExistsError(video)
        video.parent.mkdir(parents=True, exist_ok=True)
    wrapper = MatchedStarts
    if measurements is not None:
        if case or task != sim.PEG:
            raise ValueError("Approach diagnostics require a complete peg replay")
        from .approach import PegReplay

        wrapper = PegReplay
    if lifts is not None:
        if measurements is None:
            raise ValueError("Lift positions require a full measured replay")
        from .grips import LiftReplay

        wrapper = LiftReplay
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
                        env = wrapper(sim.make_env(task, False), base, replay=True)
                    expected = logs.read(path)
                    if lifts is not None:
                        env.lift_step = expected["episode"]["milestones"].get("lifted")
                    actual = evaluation.evaluate(env, source, scene)
                    for record in (expected, actual):
                        del record["episode"]["elapsed_s"], record["episode"]["policy_s"]
                        del record["capture"]
                    if expected != actual:
                        raise ValueError(f"Child or parent diverged at {seed}/{j}/{scene}")
                    if measurements is not None:
                        measurements.append(env.measurement(item["job"], j, actual["episode"]))
                    if lifts is not None:
                        lifts.append(env.lift(item["job"], j, actual["episode"]))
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
            sub.add_argument(
                "--programs", type=Path, help="extract sources and diffs as plain text"
            )
            sub.add_argument("--diagnostics", type=Path, help="check prior peg replay measurements")
            sub.add_argument("--lift-data", type=Path, help="also check a first-lift export")
            sub.add_argument("--view", type=Path, help="write interactive HTML with diagnostics")
        if action == "replay":
            sub.add_argument("--case", type=int, nargs=3, metavar=("SEED", "INDEX", "SCENE"))
            sub.add_argument("--video", type=Path)
            diagnostics = sub.add_mutually_exclusive_group()
            diagnostics.add_argument(
                "--measure", type=Path, help="write peg diagnostics to new JSON"
            )
            diagnostics.add_argument("--reference", type=Path, help="match a prior peg replay")
            lift = sub.add_mutually_exclusive_group()
            lift.add_argument(
                "--grips", type=Path, help="record first-lift positions in a new directory"
            )
            lift.add_argument(
                "--check-grips", type=Path, help="compare first-lift positions to a prior export"
            )
    args = parser.parse_args()
    if args.action == "replay":
        if (args.grips or args.check_grips) and not args.reference:
            parser.error("First-lift measurements require --reference")
        if args.case and (args.measure or args.reference):
            parser.error("Peg diagnostics require a complete replay without --case")
        for path in (args.measure, args.grips):
            if path and path.exists():
                raise FileExistsError(path)
    if args.action == "verify" and (args.view or args.lift_data) and not args.diagnostics:
        parser.error("--view and --lift-data require --diagnostics from the peg replay")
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
            from . import approach

            reference = approach.verify(args.reference, summary, trials) if args.reference else None
            if args.check_grips:
                from . import grips

                grips.verify(args.check_grips, root, trials, reference)
            measurements = [] if args.measure or args.reference else None
            lifts = [] if args.grips or args.check_grips else None
            checked = replay(
                root, case=args.case, video=args.video, measurements=measurements, lifts=lifts
            )
            if args.case is None and checked.get("episodes", 0) != summary["paired"]["episodes"]:
                raise ValueError("Replayed episode count disagrees with journals")
            if measurements is not None:
                data = approach.record(summary, trials, measurements)
                if reference is not None and data != reference:
                    raise ValueError("Peg diagnostics changed during replay")
                if args.measure:
                    approach.save(args.measure, data)
                checked["groups"] = data["groups"]
                if lifts is not None:
                    from . import grips

                    if args.grips:
                        checked["grips"] = grips.export(args.grips, root, trials, data, lifts)
                    else:
                        checked["grips"] = grips.verify(args.check_grips, root, trials, data, lifts)
            print(json.dumps(checked, indent=2))
        else:
            if args.diagnostics:
                from . import approach, paired_view

                metrics = approach.verify(args.diagnostics, summary, trials)
                points = None
                if args.lift_data:
                    from . import grips

                    points = logs.read(args.lift_data / "positions.json")["points"]
                    grips.verify(args.lift_data, root, trials, metrics, points)
                if args.view:
                    paired_view.render(
                        args.view, summary, searches, trials, metrics, review(root), lifts=points
                    )
            if args.output:
                _export(args.output, summary, searches, trials, root=root)
            if args.programs:
                export_programs(root, args.programs)
            print(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
