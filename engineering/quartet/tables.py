"""Translate a sealed three-stage journal into one row per charged position."""

import json
from dataclasses import replace

from evaluator import sandbox
from search import engine, logs, population
from search.repair import rules
from study import design, workflow
from study.rollouts import LOST
from wrist import analysis as pilot
from wrist import capture, tabulate


def program(folder, row):
    """Recover the exact assembled source, including unsaved syntax duplicates."""
    if not row.get("policy"):
        return None
    source = (
        tabulate.duplicate(folder)
        if row["status"] == "duplicate"
        else sandbox.load_source(folder / "program.py")
    )
    if sandbox.identifier(source) != row["policy"]:
        raise ValueError("Source identifier differs from proposal")
    return source


def trial(path, scene, policy):
    if not path.exists():
        return None
    data = logs.read(path)
    if data != LOST and (data["policy"] != policy or data["episode"]["seed"] != scene):
        raise ValueError("Episode identity")
    return data


def assignment(job, stage, checkpoint, slot, policy, scene, record, *, search_trial=None):
    """Absent and interrupted assignments remain visible alongside executed trials."""
    if record == LOST:
        outcome = "interrupted"
    elif record is None:
        outcome = "unattempted" if stage == "search" else "empty"
    else:
        outcome = record["episode"]["outcome"]
    ep = (record or {}).get("episode")
    events = ep["milestones"] if ep else {}
    if (search_trial is not None) != (stage == "search" and ep is not None):
        raise ValueError("Unpaired search observation")
    evidence = entry = delta = None
    if search_trial:
        evidence = search_trial["feedback"]["diagnosis"]
        entry = capture.decode(search_trial[capture.FIELD])
        delta = entry.change()
        if search_trial["seed"] != scene or search_trial["feedback"]["outcome"] != outcome:
            raise ValueError("Search observation does not match the episode")
    return {
        **job,
        "stage": stage,
        "checkpoint": checkpoint,
        "slot": slot,
        "policy": policy,
        "scene": scene,
        "outcome": outcome,
        "steps": len(ep["actions"]) if ep else 0,
        **{k: events.get(k) for k in ("near", "grasped", "lifted", "entered")},
        "arrival": int("place" in evidence["reached"]) if evidence else None,
        "previous_arrival": int("place" in (evidence.get("previous") or {}).get("reached", []))
        if evidence
        else None,
        "progress": search_trial["progress"] if search_trial else None,
        "entry_tick": entry.tick if entry else None,
        "measurement": entry.reason if entry else None,
        "delta_y_mm": delta[0] if delta else None,
        "delta_z_mm": delta[1] if delta else None,
        "layout": ep["layout_hash"] if ep else None,
        "reset": logs.digest([ep["layout_hash"], ep["state_hashes"][0], ep["reset_sensor_hash"]])
        if ep
        else None,
        "commands": logs.digest(ep["actions"]) if ep else None,
        "states": logs.digest(ep["state_hashes"]) if ep else None,
        "record": logs.digest(record) if record is not None else None,
    }


def proposals(root, job, details, selected, episodes):
    base = root / "search" / job.key
    slots = []
    history = []
    control = replace(job, condition="phase") if job.condition == capture.ARM else job
    for index in range(1, job.slots + 1):
        folder = logs.folder(base, index)
        row = logs.read(folder / "decision.json")
        request = logs.read(folder / "request.json")
        generation = logs.read(folder / "response.json")["generation"]
        original = pilot._strip(job, history, request)
        if json.dumps(original) != json.dumps(engine._request(base, control, history)):
            raise ValueError("Prompt has another modification")
        edit = request.get("edit", {})
        source = program(folder, row)
        patch = capture.placement(request)
        samples = capture.panel(job, history, request) if patch else []
        policy = row.get("policy")
        position = []
        for i, scene in enumerate(job.scenes):
            record = trial(folder / f"{scene}.json", scene, policy)
            observed = row["trials"][i] if i < len(row["trials"]) else None
            if (record is not None) != (i < row["simulator_calls"]):
                raise ValueError("Missing or unexpected search record")
            position.append(
                assignment(
                    details, "search", None, index, policy, scene, record, search_trial=observed
                )
            )
        episodes.extend(position)
        history.append(row)
        archive = population.archive(history, job.elite_size, rank_arrivals=True)
        leader = archive[0] if archive else None
        eligible = row["status"] == "evaluated"
        slots.append(
            {
                **details,
                "slot": index,
                "operation": row["operation"],
                "parent": row["parent"],
                "anchor": edit.get("anchor"),
                "allowed": edit.get("allowed"),
                "changed": " ".join(row.get("changed", [])),
                "placement_note": int(patch),
                "measurements": sum(x.reason == "measured" for x in samples),
                "extra_bytes": row["request_bytes"] - len(json.dumps(original["body"]).encode()),
                "origin": row["origin"],
                "shared_from": row["shared_from"],
                "model": row["model"],
                "finish": generation["finish_reason"] if generation else None,
                "request_bytes": row["request_bytes"],
                "request": row["request_sha256"],
                "generation": logs.digest(generation),
                "seconds": row.get("generation_s"),
                "input": row["usage"]["input"] if row["usage"] else None,
                "output": row["usage"]["output"] if row["usage"] else None,
                "status": row["status"],
                "policy": policy,
                "syntax": row.get("identity"),
                "behavior": row.get("behavior"),
                "tracker_calls": pilot.direct(source) if source else None,
                "attempts": row["simulator_calls"],
                "observed": len(row["trials"]),
                "wins": row["successes"],
                "arrivals": rules.review(row["trials"])["reached"]["place"] if eligible else None,
                "rank_arrivals": sum(r["arrival"] or 0 for r in position) if eligible else None,
                "progress": row["progress"],
                "retained": int(index in archive),
                "leader": leader,
                "best_wins": history[leader - 1]["successes"] if leader else 0,
                "selected": int(index == selected),
            }
        )
    return slots


def panel(root, details, stage, scored, episodes):
    checkpoint = scored["checkpoint"]
    base = root / stage / details["job"]
    if stage == "validation":
        base /= str(checkpoint)
    for row in scored["trials"]:
        scene = row["scene"]
        record = trial(base / f"{scene}.json", scene, scored["policy"])
        result = assignment(
            details, stage, checkpoint, scored["slot"], scored["policy"], scene, record
        )
        if result["outcome"] != row["outcome"] or result["steps"] != row["steps"]:
            raise ValueError("Inconsistent scoring panel")
        episodes.append(result)


def flatten(root, data):
    plan = data["manifest"]["identity"]["plan"]
    choices = {r["rep"]: r for r in data["allocation"]["choices"]}
    episodes, slots, points, runs = [], [], [], []
    for job in design.jobs(plan):
        key = job.key
        route = choices[job.repetition]
        details = {"group": route["group"], "rep": job.repetition, "job": key, "arm": job.condition}
        curve = data["validation"][key]["curve"]
        test = data["test"][key]
        chosen = workflow.choose(curve)
        if any(test[k] != v for k, v in chosen.items()):
            raise ValueError("Invalid selection")
        rows = proposals(root, job, details, chosen["slot"], episodes)
        slots.extend(rows)
        score = -1
        for leader, val in zip(data["search"][key]["curve"], curve, strict=True):
            selected = chosen["checkpoint"] == val["checkpoint"]
            panel(root, details, "validation", val, episodes)
            if selected:
                score = val["wins"]
            points.append(
                {
                    **details,
                    **{
                        k: leader[k]
                        for k in (
                            "checkpoint",
                            "slot",
                            "policy",
                            "assigned",
                            "attempts",
                            "executed",
                            "tokens",
                            "unknown",
                        )
                    },
                    "search_wins": leader["wins"],
                    "validation_wins": val["wins"],
                    "selected": int(selected),
                }
            )
        panel(root, details, "test", test, episodes)
        runs.append(
            {
                **details,
                "seed": job.seed,
                "first": int(job.condition == route["first"]),
                "route": int(job.condition == route["choice"]),
                "input": sum(r["input"] or 0 for r in rows),
                "output": sum(r["output"] or 0 for r in rows),
                "unknown": sum(r["input"] is None for r in rows),
                "available": sum(r["status"] == "evaluated" for r in rows),
                "attempts": sum(r["attempts"] for r in rows),
                "search_best": rows[-1]["best_wins"],
                **chosen,
                "selected_search_wins": rows[chosen["slot"] - 1]["wins"] if chosen["slot"] else -1,
                "score": score,
                "wins": test["wins"],
                "interrupted": sum(t["outcome"] == "interrupted" for t in test["trials"]),
            }
        )
    return {"runs": runs, "slots": slots, "episodes": episodes, "checkpoints": points}
